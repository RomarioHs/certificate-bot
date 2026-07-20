from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from db.models import Admin, AdminClub, ScheduleOverride


async def get_recipients(session: AsyncSession, club_id: int) -> list[int]:
    """
    Кому отправить заявку. Возвращает telegram_id.
    Цепочка: override на сегодня → Sheets → админы клуба → суперадмины.
    """
    today = date.today()

    override = await session.scalar(
        select(Admin)
        .join(ScheduleOverride, ScheduleOverride.admin_id == Admin.id)
        .where(
            ScheduleOverride.club_id == club_id,
            ScheduleOverride.work_date == today,
            Admin.is_active.is_(True),
        )
    )
    if override:
        return [override.telegram_id]

    # TODO: ступень Google Sheets — когда будет заполнена таблица

    club_admins = (
        await session.scalars(
            select(Admin.telegram_id)
            .join(AdminClub, AdminClub.admin_id == Admin.id)
            .where(AdminClub.club_id == club_id, Admin.is_active.is_(True))
        )
    ).all()

    if club_admins:
        return list(dict.fromkeys(club_admins))

    return list(settings.superadmin_ids)