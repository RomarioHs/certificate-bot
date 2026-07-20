from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from db.models import CertificateType
from keyboards.callbacks import PlaceChoice, RequestAction, TypeChoice
from config import settings
from keyboards.callbacks import CertAction, MinutesChoice

PLACE_LABELS = {1: "🥇 1 место", 2: "🥈 2 место", 3: "🥉 3 место"}

MINUTE_PRESETS = (20, 30, 40, 60, 90, 120)

def request_kb(request_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(
                text="✅ Подтвердить",
                callback_data=RequestAction(action="approve", request_id=request_id).pack(),
            ),
            InlineKeyboardButton(
                text="❌ Отклонить",
                callback_data=RequestAction(action="reject", request_id=request_id).pack(),
            ),
        ]]
    )


def places_kb(request_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for place, label in PLACE_LABELS.items():
        builder.button(
            text=label, callback_data=PlaceChoice(request_id=request_id, place=place)
        )
    builder.adjust(3)
    return builder.as_markup()


def types_kb(request_id: int, place: int, types: list[CertificateType]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for t in types:
        builder.button(
            text=t.title,
            callback_data=TypeChoice(request_id=request_id, place=place, type_id=t.id),
        )
    builder.adjust(1)
    return builder.as_markup()


def minutes_kb(request_id: int, place: int) -> InlineKeyboardMarkup:
    """Пресеты минут. Рекомендованное для места — первым, с отметкой."""
    default = settings.default_minutes.get(place, 30)
    values = [default] + [m for m in MINUTE_PRESETS if m != default]

    builder = InlineKeyboardBuilder()
    for m in values:
        mark = " ⭐" if m == default else ""
        builder.button(
            text=f"{m} мин{mark}",
            callback_data=MinutesChoice(request_id=request_id, minutes=m),
        )
    builder.button(
        text="✏️ Другое количество",
        callback_data=MinutesChoice(request_id=request_id, minutes=0),
    )
    builder.adjust(3, 3, 1)
    return builder.as_markup()


def certificate_kb(certificate_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="✅ Списать всё",
        callback_data=CertAction(action="spend_all", certificate_id=certificate_id),
    )
    builder.button(
        text="➖ Списать часть",
        callback_data=CertAction(action="spend_part", certificate_id=certificate_id),
    )
    builder.adjust(1)
    return builder.as_markup()