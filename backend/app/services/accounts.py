"""Account credentials, revocable sessions and workspace membership."""

import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.db.audit import audit
from app.db.models import Account, LoginSession, Workspace, WorkspaceMembership
from app.utils.datetime import utc_now
from shared.contracts.enums import ErrorCode

WorkspaceRole = Literal["owner", "admin", "analyst", "viewer"]
GrantedRole = Literal["admin", "analyst", "viewer"]


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254)
    password: str = Field(min_length=12, max_length=256, repr=False)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return normalize_email(value)


class WorkspaceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=120)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str) -> str:
        if any(ord(char) < 32 for char in value):
            raise ValueError("Workspace names cannot contain control characters.")
        return value


class AccountRegistration(Credentials):
    workspace: WorkspaceCreate


class WorkspaceSummary(BaseModel):
    id: UUID
    name: str
    role: WorkspaceRole


class AccountSession(BaseModel):
    account_id: UUID | None = None
    email: str | None = None
    workspaces: list[WorkspaceSummary] = Field(default_factory=list)
    require_auth: bool
    registration_enabled: bool


class MemberChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: UUID
    role: GrantedRole


class WorkspaceMember(BaseModel):
    account_id: UUID
    email: str
    role: WorkspaceRole


def normalize_email(value: str) -> str:
    value = value.strip().casefold()
    local, at, domain = value.rpartition("@")
    if (
        not at
        or not local
        or "@" in local
        or "." not in domain
        or not all(
            label and label.isascii() and label.replace("-", "").isalnum()
            for label in domain.split(".")
        )
        or len(value) > 254
        or any(char.isspace() or ord(char) < 32 for char in value)
    ):
        raise ValueError("Enter a valid email address.")
    return value


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _derive_password(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024 * 1024, dklen=32
    )


def auth_error() -> AppError:
    return AppError(
        error_code=ErrorCode.AUTHENTICATION_REQUIRED,
        status_code=401,
        message="Sign in with valid credentials to continue.",
    )


def access_denied() -> AppError:
    return AppError(
        error_code=ErrorCode.ACCESS_DENIED,
        status_code=403,
        message="This action requires additional workspace permissions.",
    )


def workspace_not_found() -> AppError:
    return AppError(
        error_code=ErrorCode.ANALYSIS_NOT_FOUND, status_code=404, message="Workspace not found."
    )


def create_account(db: Session, credentials: Credentials) -> Account:
    salt = secrets.token_bytes(16)
    digest = _derive_password(credentials.password, salt)
    account = Account(email=credentials.email, password_hash=f"scrypt1:{salt.hex()}:{digest.hex()}")
    db.add(account)
    try:
        db.flush()
    except IntegrityError as exc:
        raise AppError(
            error_code=ErrorCode.CONFLICT,
            status_code=409,
            message="Account registration could not be completed.",
        ) from exc
    audit(db, "account.created", actor_id=account.id)
    return account


def authenticate(db: Session, credentials: Credentials) -> Account:
    account = db.scalar(select(Account).where(Account.email == credentials.email))
    salt, expected = bytes(16), bytes(32)
    if account is not None:
        method, salt_hex, digest_hex = account.password_hash.split(":")
        if method != "scrypt1":
            raise auth_error()
        salt, expected = bytes.fromhex(salt_hex), bytes.fromhex(digest_hex)
    matched = hmac.compare_digest(_derive_password(credentials.password, salt), expected)
    if not matched or account is None:
        raise auth_error()
    return account


def issue_session(db: Session, account_id: UUID, hours: int, old_token: str | None = None) -> str:
    if old_token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_digest(old_token)))
    db.execute(
        delete(LoginSession).where(
            LoginSession.account_id == account_id, LoginSession.expires_at <= utc_now()
        )
    )
    token = secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            token_hash=token_digest(token),
            account_id=account_id,
            expires_at=utc_now() + timedelta(hours=hours),
        )
    )
    audit(db, "session.created", actor_id=account_id)
    return token


def get_session_account(db: Session, token: str | None) -> Account | None:
    if not token:
        return None
    return db.scalar(
        select(Account)
        .join(LoginSession, LoginSession.account_id == Account.id)
        .where(LoginSession.token_hash == token_digest(token), LoginSession.expires_at > utc_now())
    )


def end_session(db: Session, token: str) -> None:
    session = db.get(LoginSession, token_digest(token))
    if session is not None:
        audit(db, "session.revoked", actor_id=session.account_id)
        db.delete(session)


def create_workspace(db: Session, account_id: UUID, name: str) -> WorkspaceSummary:
    workspace = Workspace(name=name)
    db.add(workspace)
    db.flush()
    db.add(WorkspaceMembership(workspace_id=workspace.id, account_id=account_id, role="owner"))
    audit(db, "workspace.created", actor_id=account_id, workspace_id=workspace.id)
    return WorkspaceSummary(id=workspace.id, name=workspace.name, role="owner")


def list_workspaces(db: Session, account_id: UUID) -> list[WorkspaceSummary]:
    entries = db.execute(
        select(Workspace.id, Workspace.name, WorkspaceMembership.role)
        .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
        .where(WorkspaceMembership.account_id == account_id)
        .order_by(Workspace.name, Workspace.id)
    )
    return [
        WorkspaceSummary(id=workspace, name=name, role=role) for workspace, name, role in entries
    ]


def require_manager(db: Session, workspace_id: UUID, account_id: UUID) -> WorkspaceMembership:
    member = db.scalar(
        select(WorkspaceMembership)
        .where(
            WorkspaceMembership.workspace_id == workspace_id,
            WorkspaceMembership.account_id == account_id,
        )
        .with_for_update()
    )
    if member is None:
        raise workspace_not_found()
    if member.role not in {"owner", "admin"}:
        raise access_denied()
    return member
