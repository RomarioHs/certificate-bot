import logging

from aiogram import Bot, F, Router
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Request
from handlers.common import get_or_create_user
from keyboards.admin import request_kb
from services import requests as requests_service
from services import schedule
from services.exceptions import ServiceError
from aiogram.types import CallbackQuery
from sqlalchemy import func, select

from db.models import Certificate, CertificateStatus
from handlers.common import STATUS_LABELS
from keyboards.admin import PLACE_LABELS
from keyboards.callbacks import MyCerts, MyCertQr, MyCertView
from keyboards.user import PAGE_SIZE, my_cert_card_kb, my_certs_kb
from services.certificates import send_to_user

router = Router()
log = logging.getLogger(__name__)

ACTIVE_STATUSES = (CertificateStatus.ACTIVE, CertificateStatus.PARTIALLY_USED)
HISTORY_STATUSES = (CertificateStatus.USED, CertificateStatus.CANCELLED)

async def notify_admins(bot: Bot, session: AsyncSession, request: Request) -> int:
    """Рассылает заявку админам клуба. Возвращает число доставленных."""
    recipients = await schedule.get_recipients(session, request.club_id)
    user = request.user
    username = f"@{user.username}" if user.username else "—"

    text = (
        f"🏆 <b>Новая заявка #{request.id}</b>\n\n"
        f"Клуб: {request.club.name}\n"
        f"Игрок: {user.full_name}\n"
        f"Username: {username}\n"
        f"Telegram ID: <code>{user.telegram_id}</code>"
    )

    delivered = 0
    for telegram_id in recipients:
        try:
            await bot.send_message(telegram_id, text, reply_markup=request_kb(request.id))
            delivered += 1
        except Exception as e:
            log.warning("Не доставлено админу %s: %s", telegram_id, e)
    return delivered


@router.message(F.text == "🏆 Я занял призовое место")
async def create_request(message: Message, session: AsyncSession, bot: Bot):
    user = await get_or_create_user(session, message.from_user)

    try:
        request = await requests_service.create(session, user)
    except ServiceError as e:
        await message.answer(e.message)
        return

    delivered = await notify_admins(bot, session, request)
    if delivered:
        await message.answer(
            f"✅ Заявка #{request.id} отправлена администратору.\n"
            "Ожидайте подтверждения."
        )
    else:
        await message.answer(
            f"Заявка #{request.id} создана, но администратор сейчас недоступен. "
            "Она будет обработана позже."
        )




async def _fetch_page(
    session: AsyncSession, user_id: int, section: str, page: int
) -> tuple[list[Certificate], bool]:
    statuses = ACTIVE_STATUSES if section == "active" else HISTORY_STATUSES

    stmt = (
        select(Certificate)
        .where(Certificate.user_id == user_id, Certificate.status.in_(statuses))
        .order_by(Certificate.issued_at.desc())
        .offset(page * PAGE_SIZE)
        .limit(PAGE_SIZE + 1)
    )
    rows = list(await session.scalars(stmt))
    return rows[:PAGE_SIZE], len(rows) > PAGE_SIZE


def _list_text(section: str, total_minutes: int, empty: bool) -> str:
    if section == "active":
        if empty:
            return (
                "🎫 <b>Мои сертификаты</b>\n\n"
                "У вас пока нет активных сертификатов."
            )
        return (
            f"🎫 <b>Мои сертификаты</b>\n\n"
            f"Доступно: <b>{total_minutes}</b> мин."
        )
    return "📜 <b>История</b>\n\n" + ("Пусто" if empty else "Использованные сертификаты:")


@router.message(F.text == "🎫 Мои сертификаты")
async def my_certificates(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user)
    certs, has_next = await _fetch_page(session, user.id, "active", 0)

    total = await session.scalar(
        select(func.coalesce(func.sum(Certificate.minutes_left), 0)).where(
            Certificate.user_id == user.id,
            Certificate.status.in_(ACTIVE_STATUSES),
        )
    )

    await message.answer(
        _list_text("active", total, not certs),
        reply_markup=my_certs_kb(certs, "active", 0, has_next),
    )


@router.callback_query(MyCerts.filter())
async def switch_certs_page(
    callback: CallbackQuery, callback_data: MyCerts, session: AsyncSession
):
    user = await get_or_create_user(session, callback.from_user)
    certs, has_next = await _fetch_page(
        session, user.id, callback_data.section, callback_data.page
    )

    total = 0
    if callback_data.section == "active":
        total = await session.scalar(
            select(func.coalesce(func.sum(Certificate.minutes_left), 0)).where(
                Certificate.user_id == user.id,
                Certificate.status.in_(ACTIVE_STATUSES),
            )
        )

    await callback.message.edit_text(
        _list_text(callback_data.section, total, not certs),
        reply_markup=my_certs_kb(
            certs, callback_data.section, callback_data.page, has_next
        ),
    )
    await callback.answer()


@router.callback_query(MyCertView.filter())
async def view_certificate(
    callback: CallbackQuery, callback_data: MyCertView, session: AsyncSession
):
    cert = await session.get(Certificate, callback_data.certificate_id)

    user = await get_or_create_user(session, callback.from_user)
    if cert is None or cert.user_id != user.id:
        await callback.answer("Сертификат не найден", show_alert=True)
        return

    expires = (
        f"\nДействует до: {cert.expires_at:%d.%m.%Y}" if cert.expires_at else ""
    )
    used = f"\nИспользован: {cert.used_at:%d.%m.%Y}" if cert.used_at else ""

    await callback.message.edit_text(
        f"🎫 <b>Сертификат</b>\n\n"
        f"Клуб: {cert.club.name}\n"
        f"Место: {PLACE_LABELS.get(cert.place, cert.place)}\n"
        f"Тип: {cert.cert_type.title}\n"
        f"Выдан: {cert.issued_at:%d.%m.%Y}{expires}{used}\n\n"
        f"Осталось: <b>{cert.minutes_left}</b> из {cert.minutes_total} мин.\n"
        f"Статус: {STATUS_LABELS[cert.status]}\n\n"
        f"ID: <code>{cert.public_id}</code>",
        reply_markup=my_cert_card_kb(cert, callback_data.back),
    )
    await callback.answer()


@router.callback_query(MyCertQr.filter())
async def show_qr(
    callback: CallbackQuery,
    callback_data: MyCertQr,
    session: AsyncSession,
    bot: Bot,
):
    cert = await session.get(Certificate, callback_data.certificate_id)
    user = await get_or_create_user(session, callback.from_user)

    if cert is None or cert.user_id != user.id:
        await callback.answer("Сертификат не найден", show_alert=True)
        return

    await callback.answer("Отправляю…")
    try:
        await send_to_user(
            bot,
            session,
            cert,
            caption=(
                f"Осталось: <b>{cert.minutes_left}</b> мин.\n"
                f"Покажите QR-код администратору."
            ),
        )
    except FileNotFoundError:
        await callback.message.answer(
            "Не удалось сформировать изображение. Обратитесь к администратору."
        )