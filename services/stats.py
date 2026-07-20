from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (
    Certificate,
    CertificateStatus,
    Club,
    Request,
    RequestStatus,
    User,
)


async def overview(session: AsyncSession) -> dict:
    async def count(model, *where):
        return await session.scalar(
            select(func.count()).select_from(model).where(*where)
        ) or 0

    minutes_issued = await session.scalar(
        select(func.coalesce(func.sum(Certificate.minutes_total), 0))
    )
    minutes_left = await session.scalar(
        select(func.coalesce(func.sum(Certificate.minutes_left), 0))
    )

    return {
        "users": await count(User),
        "requests": await count(Request),
        "pending": await count(Request, Request.status == RequestStatus.PENDING),
        "approved": await count(Request, Request.status == RequestStatus.APPROVED),
        "rejected": await count(Request, Request.status == RequestStatus.REJECTED),
        "certificates": await count(Certificate),
        "active": await count(Certificate, Certificate.status == CertificateStatus.ACTIVE),
        "partial": await count(
            Certificate, Certificate.status == CertificateStatus.PARTIALLY_USED
        ),
        "used": await count(Certificate, Certificate.status == CertificateStatus.USED),
        "minutes_issued": minutes_issued,
        "minutes_left": minutes_left,
        "minutes_spent": minutes_issued - minutes_left,
    }


async def by_clubs(session: AsyncSession) -> list[tuple[str, int, int]]:
    """Клуб, число сертификатов, потрачено минут."""
    rows = await session.execute(
        select(
            Club.name,
            func.count(Certificate.id),
            func.coalesce(
                func.sum(Certificate.minutes_total - Certificate.minutes_left), 0
            ),
        )
        .join(Certificate, Certificate.club_id == Club.id, isouter=True)
        .group_by(Club.id)
        .order_by(Club.name)
    )
    return [tuple(r) for r in rows.all()]