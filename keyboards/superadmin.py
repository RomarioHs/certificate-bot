from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from db.models import Admin, Club, User
from keyboards.callbacks import (
    AdminAction,
    AdminClubsSave,
    AdminClubToggle,
    ClubAction,
    PickUser,
    SearchMode,
    SuperMenu,
)


def _back(builder: InlineKeyboardBuilder, section: str = "root") -> None:
    builder.button(text="⬅️ Назад", callback_data=SuperMenu(section=section))


def root_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🏢 Клубы", callback_data=SuperMenu(section="clubs"))
    builder.button(text="👤 Администраторы", callback_data=SuperMenu(section="admins"))
    builder.button(text="🔍 Поиск", callback_data=SuperMenu(section="search"))
    builder.button(text="📊 Статистика", callback_data=SuperMenu(section="stats"))
    builder.button(text="📋 Журнал", callback_data=SuperMenu(section="log"))
    builder.adjust(2, 2, 1)
    return builder.as_markup()


def clubs_list_kb(clubs: list[Club]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for club in clubs:
        mark = "" if club.is_active else "🚫 "
        builder.button(
            text=f"{mark}{club.name}",
            callback_data=ClubAction(action="view", club_id=club.id),
        )
    builder.button(text="➕ Добавить клуб", callback_data=ClubAction(action="add"))
    _back(builder)
    builder.adjust(1)
    return builder.as_markup()


def club_card_kb(club: Club) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="✏️ Переименовать",
        callback_data=ClubAction(action="rename", club_id=club.id),
    )
    builder.button(
        text="🚫 Деактивировать" if club.is_active else "✅ Активировать",
        callback_data=ClubAction(action="toggle", club_id=club.id),
    )
    _back(builder, "clubs")
    builder.adjust(1)
    return builder.as_markup()


def admins_list_kb(admins: list[Admin]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for admin in admins:
        mark = "👑 " if admin.role == "superadmin" else ("" if admin.is_active else "🚫 ")
        builder.button(
            text=f"{mark}{admin.full_name}",
            callback_data=AdminAction(action="view", admin_id=admin.id),
        )
    builder.button(
        text="➕ Из недавних", callback_data=AdminAction(action="add_recent")
    )
    builder.button(
        text="➕ По Telegram ID", callback_data=AdminAction(action="add_manual")
    )
    _back(builder)
    builder.adjust(1)
    return builder.as_markup()


def admin_card_kb(admin: Admin) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="🏢 Клубы", callback_data=AdminAction(action="clubs", admin_id=admin.id)
    )
    builder.button(
        text="🚫 Деактивировать" if admin.is_active else "✅ Активировать",
        callback_data=AdminAction(action="toggle", admin_id=admin.id),
    )
    _back(builder, "admins")
    builder.adjust(1)
    return builder.as_markup()


def admin_clubs_kb(
    admin_id: int, clubs: list[Club], selected: set[int]
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for club in clubs:
        mark = "☑️" if club.id in selected else "⬜"
        builder.button(
            text=f"{mark} {club.name}",
            callback_data=AdminClubToggle(admin_id=admin_id, club_id=club.id),
        )
    builder.button(
        text="💾 Сохранить", callback_data=AdminClubsSave(admin_id=admin_id)
    )
    builder.adjust(1)
    return builder.as_markup()


def recent_users_kb(users: list[User]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for user in users:
        username = f" (@{user.username})" if user.username else ""
        builder.button(
            text=f"{user.full_name}{username}",
            callback_data=PickUser(user_id=user.id),
        )
    _back(builder, "admins")
    builder.adjust(1)
    return builder.as_markup()


def search_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🎫 Сертификат", callback_data=SearchMode(mode="cert"))
    builder.button(text="👤 Пользователь", callback_data=SearchMode(mode="user"))
    _back(builder)
    builder.adjust(2, 1)
    return builder.as_markup()


def back_only_kb(section: str = "root") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    _back(builder, section)
    return builder.as_markup()