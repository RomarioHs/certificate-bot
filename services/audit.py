from sqlalchemy.ext.asyncio import AsyncSession

from db.models import AuditLog


async def log(
    session: AsyncSession,
    action: str,
    actor_type: str = "system",
    actor_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    **payload,
) -> None:
    """Пишет в журнал. Коммит — на вызывающей стороне."""
    session.add(
        AuditLog(
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            payload=payload or None,
        )
    )