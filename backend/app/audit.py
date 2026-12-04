from typing import Any

from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.models import AuditLog


def write_audit(
    db: Session,
    *,
    company_id: int | None,
    actor_user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | None,
    data: dict[str, Any] | None = None,
) -> None:
    db.execute(
        insert(AuditLog).values(
            company_id=company_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            data=data,
        )
    )
