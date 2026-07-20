from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, ReplyKeyboardMarkup,
)

from db.models import Club
from db.models import Certificate, CertificateStatus
from keyboards.callbacks import MyCerts, MyCertQr, MyCertView
from aiogram.utils.keyboard import InlineKeyboardBuilder

PAGE_SIZE = 8

STATUS_ICON = {
    CertificateStatus.ACTIVE: "🟢",
    CertificateStatus.PARTIALLY_USED: "🟡",
    CertificateStatus.USED: "🔴",
    CertificateStatus.CANCELLED: "⚫",
}

def my_certs_kb(
    certificates: list[Certificate],
    section: str,
    page: int,
    has_next: bool,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    for cert in certificates:
        icon = STATUS_ICON[cert.status]
        label = (
            f"{icon} {cert.minutes_left} мин · {cert.issued_at:%d.%m.%Y}"
            if section == "active"
            else f"{icon} {cert.minutes_total} мин · {cert.issued_at:%d.%m.%Y}"
        )
        builder.button(
            text=label,
            callback_data=MyCertView(certificate_id=cert.id, back=section),
        )
    builder.adjust(1)

    nav = []
    if page > 0:
        nav.append(("⬅️", MyCerts(section=section, page=page - 1)))
    if has_next:
        nav.append(("➡️", MyCerts(section=section, page=page + 1)))
    for text, cb in nav:
        builder.button(text=text, callback_data=cb)
    if nav:
        builder.adjust(*([1] * len(certificates)), len(nav))

    other = "history" if section == "active" else "active"
    builder.button(
        text="📜 История" if section == "active" else "🎫 Активные",
        callback_data=MyCerts(section=other, page=0),
    )
    return builder.as_markup()


def my_cert_card_kb(certificate: Certificate, back: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if certificate.minutes_left > 0:
        builder.button(
            text="📱 Показать QR-код",
            callback_data=MyCertQr(certificate_id=certificate.id),
        )
    builder.button(
        text="⬅️ К списку", callback_data=MyCerts(section=back, page=0)
    )
    builder.adjust(1)
    return builder.as_markup()

def clubs_kb(clubs: list[Club]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=c.name, callback_data=f"club:{c.id}")]
            for c in clubs
        ]
    )


def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🏆 Я занял призовое место")],
            [KeyboardButton(text="🎫 Мои сертификаты")],
            [KeyboardButton(text="🔄 Сменить клуб")],
        ],
        resize_keyboard=True,
    )