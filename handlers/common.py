from aiogram import F, Router
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Club, User
from keyboards.user import clubs_kb, main_menu_kb
from aiogram.filters import CommandObject, CommandStart
from db.models import CertificateStatus
from keyboards.admin import PLACE_LABELS, certificate_kb
from services import certificates as cert_service

router = Router()

STATUS_LABELS = {
    CertificateStatus.ACTIVE: "🟢 Активен",
    CertificateStatus.PARTIALLY_USED: "🟡 Частично использован",
    CertificateStatus.USED: "🔴 Использован",
    CertificateStatus.CANCELLED: "⚫ Отменён",
}


async def get_or_create_user(session: AsyncSession, tg_user) -> User:
    user = await session.scalar(
        select(User).where(User.telegram_id == tg_user.id)
    )
    if user is None:
        user = User(
            telegram_id=tg_user.id,
            username=tg_user.username,
            full_name=tg_user.full_name,
        )
        session.add(user)
        await session.commit()
    elif user.username != tg_user.username or user.full_name != tg_user.full_name:
        user.username = tg_user.username
        user.full_name = tg_user.full_name
        await session.commit()
    return user

@router.message(CommandStart(deep_link=True))
async def cmd_start_deeplink(
    message: Message, command: CommandObject, session: AsyncSession, admin=None
):
    payload = command.args or ""
    if not payload.startswith("cert_"):
        await cmd_start(message, session)
        return

    certificate = await cert_service.get_by_public_id(session, payload[5:])
    if certificate is None:
        await message.answer("Сертификат не найден")
        return

    text = (
        f"🎫 <b>Сертификат</b> <code>{certificate.public_id}</code>\n\n"
        f"Владелец: {certificate.user.full_name}\n"
        f"Клуб: {certificate.club.name}\n"
        f"Место: {PLACE_LABELS.get(certificate.place, certificate.place)}\n"
        f"Тип: {certificate.cert_type.title}\n"
        f"Выдан: {certificate.issued_at:%d.%m.%Y}\n\n"
        f"Осталось: <b>{certificate.minutes_left}</b> из "
        f"{certificate.minutes_total} мин.\n"
        f"Статус: {STATUS_LABELS[certificate.status]}"
    )
    if admin is not None:
        usages = await cert_service.get_usages(session, certificate.id)
        if usages:
            lines = "\n".join(
                f"  {u.created_at:%d.%m %H:%M} · −{u.minutes} мин · {name}"
                for u, name in usages
            )
            text += f"\n\n<b>История списаний:</b>\n{lines}"
        if certificate.club_id not in {c.id for c in admin.clubs}:
            text += "\n\n⚠️ <i>Сертификат выдан в другом клубе</i>"

    can_spend = admin is not None and certificate.minutes_left > 0
    await message.answer(
        text,
        reply_markup=certificate_kb(certificate.id) if can_spend else None,
    )

@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user)

    if user.club_id is None:
        clubs = (await session.scalars(
            select(Club).where(Club.is_active.is_(True)).order_by(Club.name)
        )).all()
        if not clubs:
            await message.answer(
                "Клубы пока не добавлены. Обратитесь к администратору."
            )
            return
        await message.answer("Выберите ваш клуб:", reply_markup=clubs_kb(clubs))
        return

    await message.answer(
        f"С возвращением, {user.full_name}!\nВаш клуб: {user.club.name}",
        reply_markup=main_menu_kb(),
    )


@router.callback_query(F.data.startswith("club:"))
async def select_club(callback: CallbackQuery, session: AsyncSession):
    club_id = int(callback.data.split(":")[1])
    club = await session.get(Club, club_id)
    if club is None or not club.is_active:
        await callback.answer("Клуб недоступен", show_alert=True)
        return

    user = await get_or_create_user(session, callback.from_user)
    user.club_id = club.id
    await session.commit()

    await callback.message.edit_text(f"Клуб выбран: {club.name}")
    await callback.message.answer("Главное меню:", reply_markup=main_menu_kb())
    await callback.answer()


@router.message(F.text == "🔄 Сменить клуб")
async def change_club(message: Message, session: AsyncSession):
    clubs = (await session.scalars(
        select(Club).where(Club.is_active.is_(True)).order_by(Club.name)
    )).all()
    await message.answer("Выберите клуб:", reply_markup=clubs_kb(clubs))