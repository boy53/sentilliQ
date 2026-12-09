"""Append an access audit entry to the caller's transaction."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models import AccessAudit
from app.utils.context import get_request_id


def audit(
    db: Session,
    action: str,
    *,
    actor_id: UUID | None,
    workspace_id: UUID | None = None,
    target_id: UUID | None = None,
) -> None:
    db.add(
        AccessAudit(
            action=action,
            actor_id=actor_id,
            workspace_id=workspace_id,
            target_id=target_id,
            request_id=get_request_id(),
        )
    )
