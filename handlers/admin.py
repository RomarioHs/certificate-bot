from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Admin, Certificate, CertificateType, Request, RequestStatus
from keyboards.admin import PLACE_LABELS, places_kb, types_kb
from keyboards.callbacks import PlaceChoice, RequestAction, TypeChoice
from services import requests as requests_service
from services.exceptions import ServiceError
from states.forms import RejectRequest
from aiogram.fsm.context import FSMContext
from services.certificates import send_to_user
from config import settings
from keyboards.admin import minutes_kb, certificate_kb
from keyboards.callbacks import CertAction, MinutesChoice
from services import certificates as cert_service
from services.exceptions import InvalidMinutes
from states.forms import IssueCertificate, SpendCertificate

router = Router()


@router.callback_query(RequestAction.filter(F.action == "approve"))
async def start_approve(
    callback: CallbackQuery, callback_data: RequestAction, admin: Admin | None
):
    if admin is None:
        await callback.answer("Недостаточно прав", show_alert=True)
        return
    await callback.message.edit_text(
        f"{callback.message.html_text}\n\n<b>Выберите место:</b>",
        reply_markup=places_kb(callback_data.request_id),
    )
    await callback.answer()


@router.callback_query(PlaceChoice.filter())
async def choose_type(
    callback: CallbackQuery,
    callback_data: PlaceChoice,
    session: AsyncSession,
    admin: Admin | None,
):
    if admin is None:
        await callback.answer("Недостаточно прав", show_alert=True)
        return

    types = (
        await session.scalars(
            select(CertificateType).where(CertificateType.is_active.is_(True))
        )
    ).all()
    if not types:
        await callback.answer("Нет доступных типов сертификатов", show_alert=True)
        return

    await callback.message.edit_reply_markup(
        reply_markup=types_kb(callback_data.request_id, callback_data.place, types)
    )
    await callback.answer()


@router.callback_query(TypeChoice.filter())
async def choose_minutes(
    callback: CallbackQuery,
    callback_data: TypeChoice,
    session: AsyncSession,
    admin: Admin | None,
):
    """Тип выбран — сохраняем в заявку и спрашиваем минуты."""
    if admin is None:
        await callback.answer("Недостаточно прав", show_alert=True)
        return

    request = await session.get(Request, callback_data.request_id)
    if request is None or request.status != RequestStatus.PENDING:
        await callback.answer("Заявка уже обработана", show_alert=True)
        await callback.message.edit_reply_markup(reply_markup=None)
        return

    request.place = callback_data.place
    request.type_id = callback_data.type_id
    await session.commit()

    await callback.message.edit_text(
        f"{callback.message.html_text}\n\n"
        f"Место: {PLACE_LABELS[callback_data.place]}\n"
        f"<b>Сколько минут выдать?</b>",
        reply_markup=minutes_kb(callback_data.request_id, callback_data.place),
    )
    await callback.answer()


@router.callback_query(MinutesChoice.filter(F.minutes == 0))
async def ask_custom_minutes(
    callback: CallbackQuery, callback_data: MinutesChoice, state: FSMContext
):
    await state.set_state(IssueCertificate.waiting_minutes)
    await state.update_data(request_id=callback_data.request_id)
    await callback.message.answer("Введите количество минут числом:")
    await callback.answer()


@router.message(IssueCertificate.waiting_minutes)
async def receive_custom_minutes(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    admin: Admin | None,
    bot: Bot,
):
    if not message.text.strip().isdigit():
        await message.answer("Нужно число. Попробуйте ещё раз:")
        return

    minutes = int(message.text)
    if not 1 <= minutes <= settings.max_certificate_minutes:
        await message.answer(InvalidMinutes.message)
        return

    data = await state.get_data()
    await state.clear()
    await _finalize(message, session, admin, bot, data["request_id"], minutes)


@router.callback_query(MinutesChoice.filter(F.minutes > 0))
async def receive_preset_minutes(
    callback: CallbackQuery,
    callback_data: MinutesChoice,
    session: AsyncSession,
    admin: Admin | None,
    bot: Bot,
):
    if admin is None:
        await callback.answer("Недостаточно прав", show_alert=True)
        return
    await callback.message.edit_reply_markup(reply_markup=None)
    await _finalize(
        callback.message, session, admin, bot,
        callback_data.request_id, callback_data.minutes,
    )
    await callback.answer("Сертификат выдан")


async def _finalize(
    message: Message,
    session: AsyncSession,
    admin: Admin,
    bot: Bot,
    request_id: int,
    minutes: int,
):
    """Подтверждает заявку и выдаёт сертификат."""
    request = await session.get(Request, request_id)

    try:
        request = await requests_service.approve(
            session, request_id, admin, request.place, request.type_id
        )
    except ServiceError as e:
        await message.answer(e.message)
        return

    certificate = await cert_service.issue(session, request, admin, minutes)
    cert_type = await session.get(CertificateType, request.type_id)

    # сообщение админу — остаётся как было
    await message.answer(
        f"✅ <b>Сертификат выдан</b>\n\n"
        f"Заявка: #{request.id}\n"
        f"Игрок: {request.user.full_name}\n"
        f"Место: {PLACE_LABELS[request.place]}\n"
        f"Тип: {cert_type.title}\n"
        f"Минут: <b>{minutes}</b>\n"
        f"ID: <code>{certificate.public_id}</code>"
    )

    # ↓ вот сюда, вместо старого bot.send_message
    caption = (
        f"🎉 <b>Поздравляем!</b>\n\n"
        f"Место: {PLACE_LABELS[request.place]}\n"
        f"Начислено: <b>{minutes}</b> мин.\n"
        f"ID: <code>{certificate.public_id}</code>\n\n"
        f"Покажите QR-код администратору клуба."
    )
    try:
        await send_to_user(bot, session, certificate, caption)
    except FileNotFoundError as e:
        await message.answer(f"⚠️ Сертификат создан, но файл не сгенерирован: {e}")


@router.callback_query(RequestAction.filter(F.action == "reject"))
async def start_reject(
    callback: CallbackQuery,
    callback_data: RequestAction,
    state: FSMContext,
    admin: Admin | None,
):
    if admin is None:
        await callback.answer("Недостаточно прав", show_alert=True)
        return

    await state.set_state(RejectRequest.waiting_reason)
    await state.update_data(
        request_id=callback_data.request_id, message_id=callback.message.message_id
    )
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        "Укажите причину отказа одним сообщением.\n"
        "Отправьте <code>-</code>, чтобы отклонить без причины."
    )
    await callback.answer()


@router.message(RejectRequest.waiting_reason)
async def finish_reject(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    admin: Admin | None,
    bot: Bot,
):
    data = await state.get_data()
    await state.clear()

    reason = None if message.text.strip() == "-" else message.text.strip()

    try:
        request = await requests_service.reject(
            session, data["request_id"], admin, reason
        )
    except ServiceError as e:
        await message.answer(e.message)
        return

    await message.answer(f"❌ Заявка #{request.id} отклонена")

    tail = f"\n\nПричина: {reason}" if reason else ""
    await bot.send_message(
        request.user.telegram_id,
        f"К сожалению, ваша заявка #{request.id} отклонена.{tail}",
    )

@router.callback_query(CertAction.filter(F.action == "spend_all"))
async def spend_all(
    callback: CallbackQuery,
    callback_data: CertAction,
    session: AsyncSession,
    admin: Admin | None,
    bot: Bot,
):
    if admin is None:
        await callback.answer("Недостаточно прав", show_alert=True)
        return

    certificate = await session.get(Certificate, callback_data.certificate_id)
    try:
        certificate = await cert_service.spend(
            session, certificate, admin, certificate.minutes_left
        )
    except ServiceError as e:
        await callback.answer(e.message, show_alert=True)
        return

    await callback.message.edit_text(
        f"✅ Сертификат <code>{certificate.public_id}</code> полностью использован"
    )
    await bot.send_message(
        certificate.user.telegram_id,
        f"Ваш сертификат <code>{certificate.public_id}</code> использован полностью.",
    )
    await callback.answer()


@router.callback_query(CertAction.filter(F.action == "spend_part"))
async def ask_spend_minutes(
    callback: CallbackQuery, callback_data: CertAction, state: FSMContext
):
    await state.set_state(SpendCertificate.waiting_minutes)
    await state.update_data(certificate_id=callback_data.certificate_id)
    await callback.message.answer("Сколько минут списать? Введите число:")
    await callback.answer()


@router.message(SpendCertificate.waiting_minutes)
async def do_spend_part(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    admin: Admin | None,
    bot: Bot,
):
    if not message.text.strip().isdigit():
        await message.answer("Нужно число. Попробуйте ещё раз:")
        return

    minutes = int(message.text)
    data = await state.get_data()
    certificate = await session.get(Certificate, data["certificate_id"])

    try:
        certificate = await cert_service.spend(session, certificate, admin, minutes)
    except ServiceError as e:
        await message.answer(e.message)
        return

    await state.clear()
    usages = await cert_service.get_usages(session, certificate.id)
    history = ""
    if len(usages) > 1:
        lines = "\n".join(
            f"  {u.created_at:%d.%m %H:%M} · −{u.minutes} мин · {name}"
            for u, name in usages[1:]
        )
        history = f"\n\n<b>Ранее списывали:</b>\n{lines}"

    await message.answer(
        f"➖ Списано {minutes} мин.\n"
        f"Остаток: <b>{certificate.minutes_left}</b> мин.{history}"
    )
    await bot.send_message(
        certificate.user.telegram_id,
        f"С вашего сертификата <code>{certificate.public_id}</code> "
        f"списано {minutes} мин.\nОстаток: <b>{certificate.minutes_left}</b> мин.",
    )