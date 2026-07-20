import secrets
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from db.models import (
    Admin, Certificate, CertificateStatus, CertificateUsage, Request,
)
from services import audit
from services.exceptions import (
    CertificateNotActive, NotEnoughMinutes,
)
from sqlalchemy.orm import selectinload

from db.models import CertificateUsage
from aiogram import Bot
from aiogram.types import BufferedInputFile
from generator.renderer import render


def _generate_public_id() -> str:
    return secrets.token_urlsafe(9)[:12]

async def get_usages(
    session: AsyncSession, certificate_id: int, limit: int = 5
) -> list[tuple[CertificateUsage, str]]:
    """История списаний: запись + имя админа."""
    rows = await session.execute(
        select(CertificateUsage, Admin.full_name)
        .join(Admin, Admin.id == CertificateUsage.admin_id, isouter=True)
        .where(CertificateUsage.certificate_id == certificate_id)
        .order_by(CertificateUsage.created_at.desc())
        .limit(limit)
    )
    return [(usage, name or "—") for usage, name in rows.all()]

async def issue(
    session: AsyncSession, request: Request, admin: Admin, minutes: int
) -> Certificate:
    expires_at = None
    if settings.certificate_lifetime_days:
        expires_at = datetime.now() + timedelta(days=settings.certificate_lifetime_days)

    certificate = Certificate(
        public_id=_generate_public_id(),
        request_id=request.id,
        user_id=request.user_id,
        club_id=request.club_id,
        issued_by=admin.id,
        place=request.place,
        type_id=request.type_id,
        minutes_total=minutes,
        minutes_left=minutes,
        expires_at=expires_at,
    )
    session.add(certificate)
    await session.flush()

    await audit.log(
        session, "certificate_issued",
        actor_type="admin", actor_id=admin.telegram_id,
        entity_type="certificate", entity_id=certificate.id,
        public_id=certificate.public_id, minutes=minutes, place=request.place,
    )
    await session.commit()
    await session.refresh(certificate)
    return certificate


async def get_by_public_id(session: AsyncSession, public_id: str) -> Certificate | None:
    return await session.scalar(
        select(Certificate).where(Certificate.public_id == public_id)
    )


async def spend(
    session: AsyncSession, certificate: Certificate, admin: Admin, minutes: int
) -> Certificate:
    """
    Списывает минуты. Атомарно: UPDATE с проверкой остатка в WHERE,
    поэтому два админа не спишут одни и те же минуты дважды.
    """
    if certificate.status not in (
        CertificateStatus.ACTIVE,
        CertificateStatus.PARTIALLY_USED,
    ):
        raise CertificateNotActive

    if minutes > certificate.minutes_left:
        raise NotEnoughMinutes

    remaining = certificate.minutes_left - minutes
    new_status = (
        CertificateStatus.USED if remaining == 0 else CertificateStatus.PARTIALLY_USED
    )

    values = {"minutes_left": remaining, "status": new_status}
    if remaining == 0:
        values |= {"used_at": datetime.now(), "used_by": admin.id}

    result = await session.execute(
        update(Certificate)
        .where(
            Certificate.id == certificate.id,
            Certificate.minutes_left >= minutes,
            Certificate.status.in_(
                [CertificateStatus.ACTIVE, CertificateStatus.PARTIALLY_USED]
            ),
        )
        .values(**values)
    )
    if result.rowcount == 0:
        await session.rollback()
        raise CertificateNotActive

    session.add(
        CertificateUsage(
            certificate_id=certificate.id,
            admin_id=admin.id,
            minutes=minutes,
            minutes_left_after=remaining,
        )
    )
    await audit.log(
        session, "certificate_spent",
        actor_type="admin", actor_id=admin.telegram_id,
        entity_type="certificate", entity_id=certificate.id,
        minutes=minutes, left=remaining,
    )
    await session.commit()
    await session.refresh(certificate)
    return certificate

async def send_to_user(
    bot: Bot, session: AsyncSession, certificate: Certificate, caption: str = ""
) -> None:
    """Отправляет PNG. Повторные отправки — по сохранённому file_id."""
    if certificate.file_id:
        await bot.send_photo(
            certificate.user.telegram_id, certificate.file_id, caption=caption
        )
        return

    png = await render(certificate)
    photo = BufferedInputFile(png, filename=f"certificate_{certificate.public_id}.png")

    message = await bot.send_photo(
        certificate.user.telegram_id, photo, caption=caption
    )
    certificate.file_id = message.photo[-1].file_id
    await session.commit()