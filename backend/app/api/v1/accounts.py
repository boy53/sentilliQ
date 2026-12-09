"""First-party account sessions and workspace administration endpoints."""

from uuid import UUID

from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import AppError
from app.db.audit import audit
from app.db.models import Account, WorkspaceMembership
from app.db.session import session_scope
from app.dependencies.access import (
    AccountIDDep,
    check_request_origin,
    clear_session,
    get_token,
    set_token,
)
from app.dependencies.settings import SettingsDep
from app.services.accounts import (
    AccountRegistration,
    AccountSession,
    Credentials,
    MemberChange,
    WorkspaceCreate,
    WorkspaceMember,
    WorkspaceSummary,
    access_denied,
    authenticate,
    create_account,
    create_workspace,
    end_session,
    get_session_account,
    issue_session,
    list_workspaces,
    require_manager,
    workspace_not_found,
)
from shared.contracts.enums import ErrorCode

router = APIRouter()


@router.get("/auth/session", response_model=AccountSession)
def account_session(request: Request, response: Response, settings: SettingsDep) -> AccountSession:
    response.headers["Cache-Control"] = "no-store"
    state = AccountSession(
        require_auth=settings.analysis_login_required,
        registration_enabled=settings.self_registration_allowed,
    )
    token = get_token(request, settings)
    if not token:
        return state
    with session_scope(settings) as db:
        account = get_session_account(db, token)
        if account is not None:
            state.account_id = account.id
            state.email = account.email
            state.workspaces = list_workspaces(db, account.id)
    return state


@router.post("/auth/register", response_model=AccountSession, status_code=201)
def register_account(
    payload: AccountRegistration, request: Request, response: Response, settings: SettingsDep
) -> AccountSession:
    check_request_origin(request, settings)
    if not settings.self_registration_allowed:
        raise access_denied()
    with session_scope(settings) as db:
        account = create_account(db, payload)
        workspace = create_workspace(db, account.id, payload.workspace.name)
        token = issue_session(
            db, account.id, settings.auth_session_hours, get_token(request, settings)
        )
        state = AccountSession(
            account_id=account.id,
            email=account.email,
            workspaces=[workspace],
            require_auth=settings.analysis_login_required,
            registration_enabled=settings.self_registration_allowed,
        )
    response.headers["Cache-Control"] = "no-store"
    set_token(response, settings, token)
    return state


@router.post("/auth/login", response_model=AccountSession)
def sign_in(
    payload: Credentials, request: Request, response: Response, settings: SettingsDep
) -> AccountSession:
    check_request_origin(request, settings)
    with session_scope(settings) as db:
        account = authenticate(db, payload)
        token = issue_session(
            db, account.id, settings.auth_session_hours, get_token(request, settings)
        )
        state = AccountSession(
            account_id=account.id,
            email=account.email,
            workspaces=list_workspaces(db, account.id),
            require_auth=settings.analysis_login_required,
            registration_enabled=settings.self_registration_allowed,
        )
    response.headers["Cache-Control"] = "no-store"
    set_token(response, settings, token)
    return state


@router.post("/auth/logout", status_code=204, response_class=Response)
def sign_out(request: Request, settings: SettingsDep) -> Response:
    check_request_origin(request, settings)
    token = get_token(request, settings)
    if token:
        with session_scope(settings) as db:
            end_session(db, token)
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    clear_session(response, settings)
    return response


@router.post("/workspaces", response_model=WorkspaceSummary, status_code=201)
def add_workspace(
    payload: WorkspaceCreate, response: Response, account_id: AccountIDDep, settings: SettingsDep
) -> WorkspaceSummary:
    response.headers["Cache-Control"] = "no-store"
    with session_scope(settings) as db:
        return create_workspace(db, account_id, payload.name)


@router.get("/workspaces/{workspace_id}/members", response_model=list[WorkspaceMember])
def workspace_members(
    workspace_id: UUID, response: Response, account_id: AccountIDDep, settings: SettingsDep
) -> list[WorkspaceMember]:
    response.headers["Cache-Control"] = "no-store"
    with session_scope(settings) as db:
        require_manager(db, workspace_id, account_id)
        entries = db.execute(
            select(Account.id, Account.email, WorkspaceMembership.role)
            .join(WorkspaceMembership, WorkspaceMembership.account_id == Account.id)
            .where(WorkspaceMembership.workspace_id == workspace_id)
            .order_by(Account.email)
        )
        return [
            WorkspaceMember(account_id=member, email=email, role=role)
            for member, email, role in entries
        ]


@router.put("/workspaces/{workspace_id}/members", response_model=WorkspaceMember)
def change_workspace_membership(
    workspace_id: UUID,
    payload: MemberChange,
    response: Response,
    account_id: AccountIDDep,
    settings: SettingsDep,
) -> WorkspaceMember:
    response.headers["Cache-Control"] = "no-store"
    with session_scope(settings) as db:
        manager = require_manager(db, workspace_id, account_id)
        member = db.get(
            WorkspaceMembership, (workspace_id, payload.account_id), with_for_update=True
        )
        if (member and member.role == "owner") or (
            manager.role == "admin"
            and (payload.role == "admin" or (member and member.role == "admin"))
        ):
            raise access_denied()
        target = db.get(Account, payload.account_id)
        if target is None:
            raise workspace_not_found()
        if member is None:
            member = WorkspaceMembership(workspace_id=workspace_id, account_id=target.id)
            db.add(member)
        member.role = payload.role
        try:
            db.flush()
        except IntegrityError as exc:
            raise AppError(
                error_code=ErrorCode.CONFLICT,
                status_code=409,
                message="The membership changed. Refresh the member list and retry.",
            ) from exc
        audit(
            db,
            f"membership.{payload.role}",
            actor_id=account_id,
            workspace_id=workspace_id,
            target_id=target.id,
        )
        return WorkspaceMember(account_id=target.id, email=target.email, role=payload.role)


@router.delete("/workspaces/{workspace_id}/members/{member_id}", status_code=204)
def remove_workspace_member(
    workspace_id: UUID, member_id: UUID, account_id: AccountIDDep, settings: SettingsDep
) -> Response:
    with session_scope(settings) as db:
        manager = require_manager(db, workspace_id, account_id)
        member = db.get(WorkspaceMembership, (workspace_id, member_id), with_for_update=True)
        if member is None:
            raise workspace_not_found()
        if member.role == "owner" or (manager.role == "admin" and member.role == "admin"):
            raise access_denied()
        db.delete(member)
        audit(
            db,
            "membership.removed",
            actor_id=account_id,
            workspace_id=workspace_id,
            target_id=member_id,
        )
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
