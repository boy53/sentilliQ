"""Resolve credentials and establish an isolated analysis scope for HTTP requests."""

import re
import secrets
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request, Response
from starlette.concurrency import run_in_threadpool

from app.core.analysis_access import AnalysisAccess, analysis_access
from app.core.config import Settings
from app.db.session import session_scope
from app.dependencies.settings import SettingsDep
from app.services.accounts import (
    access_denied,
    auth_error,
    get_session_account,
    list_workspaces,
    token_digest,
    workspace_not_found,
)

_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")


def _secure_cookie(settings: Settings) -> bool:
    return settings.app_env in {"production", "staging"}


def cookie_name(settings: Settings, kind: str) -> str:
    prefix = "__Host-" if _secure_cookie(settings) else ""
    return f"{prefix}sentilliq_{kind}"


def get_token(request: Request, settings: Settings, kind: str = "session") -> str | None:
    value = request.cookies.get(cookie_name(settings, kind))
    return value if value is not None and _TOKEN.fullmatch(value) else None


def set_token(response: Response, settings: Settings, token: str, *, kind: str = "session") -> None:
    response.set_cookie(
        cookie_name(settings, kind),
        token,
        max_age=settings.auth_session_hours * 3600 if kind == "session" else 30 * 86400,
        secure=_secure_cookie(settings),
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_session(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        cookie_name(settings, "session"),
        secure=_secure_cookie(settings),
        httponly=True,
        samesite="lax",
        path="/",
    )


def check_request_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    same_origin = f"{request.url.scheme}://{request.url.netloc}"
    if origin is not None and origin not in {same_origin, *settings.cors_origins}:
        raise access_denied()
    if origin is None and request.headers.get("sec-fetch-site") == "cross-site":
        raise access_denied()


def current_account_id(request: Request, settings: SettingsDep) -> UUID:
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        check_request_origin(request, settings)
    token = get_token(request, settings)
    if not token:
        raise auth_error()
    with session_scope(settings) as db:
        account = get_session_account(db, token)
        if account is None:
            raise auth_error()
        return account.id


AccountIDDep = Annotated[UUID, Depends(current_account_id)]


def _scoped_account(
    token: str, workspace_header: str | None, settings: Settings, *, writable: bool
) -> AnalysisAccess:
    with session_scope(settings) as db:
        account = get_session_account(db, token)
        if account is None:
            raise auth_error()
        workspaces = list_workspaces(db, account.id)
        if workspace_header is None:
            workspace = workspaces[0] if workspaces else None
        else:
            try:
                workspace_id = UUID(workspace_header)
            except ValueError as exc:
                raise workspace_not_found() from exc
            workspace = next((item for item in workspaces if item.id == workspace_id), None)
        if workspace is None:
            raise workspace_not_found()
        if writable and workspace.role == "viewer":
            raise access_denied()
        return AnalysisAccess(
            scope=f"w:{workspace.id}:{account.id}",
            account_id=account.id,
            workspace_id=workspace.id,
        )


async def bind_analysis_access(
    request: Request, response: Response, settings: SettingsDep
) -> AsyncIterator[None]:
    writable = request.method not in {"GET", "HEAD", "OPTIONS"}
    if writable:
        check_request_origin(request, settings)
    token = get_token(request, settings)
    if token:
        access = await run_in_threadpool(
            _scoped_account,
            token,
            request.headers.get("x-workspace-id")
            or (
                request.query_params.get("workspace")
                if request.url.path.startswith("/media/")
                else None
            ),
            settings,
            writable=writable,
        )
    else:
        if settings.analysis_login_required or "x-workspace-id" in request.headers:
            raise auth_error()
        anonymous = get_token(request, settings, "anonymous")
        if anonymous is None and request.method == "POST":
            anonymous = secrets.token_urlsafe(32)
            set_token(response, settings, anonymous, kind="anonymous")
            request.state.anonymous_analysis_cookie = response.headers["Set-Cookie"]
        access = AnalysisAccess(scope=f"a:{token_digest(anonymous)}" if anonymous else "empty")
    response.headers["Cache-Control"] = "no-store"
    context_token = analysis_access.set(access)
    try:
        yield
    finally:
        analysis_access.reset(context_token)


def require_verification_access(request: Request, settings: SettingsDep) -> None:
    if settings.public_verification_allowed:
        check_request_origin(request, settings)
    else:
        current_account_id(request, settings)
