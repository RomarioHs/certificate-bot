from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (
    Admin,
    AdminClub,
    AdminRole,
    AuditLog,
    Certificate,
    Club,
    User,
)
from filters.roles import IsSuperAdmin
from handlers.common import STATUS_LABELS
from keyboards.callbacks import (
    AdminAction,
    AdminClubsSave,
    AdminClubToggle,
    ClubAction,
    PickUser,
    SearchMode,
    SuperMenu,
)
from keyboards.superadmin import (
    admin_card_kb,
    admin_clubs_kb,
    admins_list_kb,
    back_only_kb,
    club_card_kb,
    clubs_list_kb,
    recent_users_kb,
    root_kb,
    search_kb,
)
from services import audit, stats
from states.forms import AdminForm, ClubForm, SearchForm

router = Router()
router.message.filter(IsSuperAdmin())
router.callback_query.filter(IsSuperAdmin())

ROOT_TEXT = "👑 <b>Панель управления</b>\n\nВыберите раздел:"


# ──────────────── вход ────────────────

@router.message(Command("admin"))
async def open_panel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(ROOT_TEXT, reply_markup=root_kb())


@router.callback_query(SuperMenu.filter(F.section == "root"))
async def back_to_root(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(ROOT_TEXT, reply_markup=root_kb())
    await callback.answer()


# ──────────────── клубы ────────────────

async def _show_clubs(callback: CallbackQuery, session: AsyncSession):
    clubs = (await session.scalars(select(Club).order_by(Club.name))).all()
    text = "🏢 <b>Клубы</b>\n\n" + (
        "Список пуст" if not clubs else f"Всего: {len(clubs)}"
    )
    await callback.message.edit_text(text, reply_markup=clubs_list_kb(list(clubs)))


@router.callback_query(SuperMenu.filter(F.section == "clubs"))
async def show_clubs(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    await _show_clubs(callback, session)
    await callback.answer()


@router.callback_query(ClubAction.filter(F.action == "view"))
async def club_card(
    callback: CallbackQuery, callback_data: ClubAction, session: AsyncSession
):
    club = await session.get(Club, callback_data.club_id)
    if club is None:
        await callback.answer("Клуб не найден", show_alert=True)
        return

    users_count = await session.scalar(
        select(User).where(User.club_id == club.id).with_only_columns(User.id).limit(1)
    )
    certs = await session.scalar(
        select(Certificate).where(Certificate.club_id == club.id)
        .with_only_columns(Certificate.id).limit(1)
    )

    await callback.message.edit_text(
        f"🏢 <b>{club.name}</b>\n\n"
        f"Статус: {'активен' if club.is_active else 'неактивен'}\n"
        f"Создан: {club.created_at:%d.%m.%Y}\n"
        f"Игроки: {'есть' if users_count else 'нет'}\n"
        f"Сертификаты: {'есть' if certs else 'нет'}",
        reply_markup=club_card_kb(club),
    )
    await callback.answer()


@router.callback_query(ClubAction.filter(F.action == "add"))
async def club_add_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ClubForm.waiting_name)
    await callback.message.edit_text(
        "Введите название нового клуба:", reply_markup=back_only_kb("clubs")
    )
    await callback.answer()


@router.message(ClubForm.waiting_name)
async def club_add_finish(
    message: Message, state: FSMContext, session: AsyncSession, admin: Admin
):
    name = message.text.strip()
    if not 2 <= len(name) <= 128:
        await message.answer("Название должно быть от 2 до 128 символов")
        return

    exists = await session.scalar(select(Club).where(Club.name == name))
    if exists:
        await message.answer("Клуб с таким названием уже есть")
        return

    club = Club(name=name)
    session.add(club)
    await session.flush()
    await audit.log(
        session, "club_created",
        actor_type="admin", actor_id=admin.telegram_id,
        entity_type="club", entity_id=club.id, name=name,
    )
    await session.commit()
    await state.clear()

    await message.answer(f"✅ Клуб «{name}» добавлен", reply_markup=root_kb())


@router.callback_query(ClubAction.filter(F.action == "rename"))
async def club_rename_start(
    callback: CallbackQuery, callback_data: ClubAction, state: FSMContext
):
    await state.set_state(ClubForm.waiting_new_name)
    await state.update_data(club_id=callback_data.club_id)
    await callback.message.edit_text(
        "Введите новое название:", reply_markup=back_only_kb("clubs")
    )
    await callback.answer()


@router.message(ClubForm.waiting_new_name)
async def club_rename_finish(
    message: Message, state: FSMContext, session: AsyncSession, admin: Admin
):
    name = message.text.strip()
    if not 2 <= len(name) <= 128:
        await message.answer("Название должно быть от 2 до 128 символов")
        return

    data = await state.get_data()
    club = await session.get(Club, data["club_id"])
    old_name = club.name
    club.name = name

    await audit.log(
        session, "club_renamed",
        actor_type="admin", actor_id=admin.telegram_id,
        entity_type="club", entity_id=club.id, old=old_name, new=name,
    )
    await session.commit()
    await state.clear()

    await message.answer(f"✅ «{old_name}» → «{name}»", reply_markup=root_kb())


@router.callback_query(ClubAction.filter(F.action == "toggle"))
async def club_toggle(
    callback: CallbackQuery,
    callback_data: ClubAction,
    session: AsyncSession,
    admin: Admin,
):
    club = await session.get(Club, callback_data.club_id)
    club.is_active = not club.is_active

    await audit.log(
        session, "club_toggled",
        actor_type="admin", actor_id=admin.telegram_id,
        entity_type="club", entity_id=club.id, is_active=club.is_active,
    )
    await session.commit()

    await callback.answer("Активирован" if club.is_active else "Деактивирован")
    await _show_clubs(callback, session)


# ──────────────── администраторы ────────────────

async def _show_admins(callback: CallbackQuery, session: AsyncSession):
    admins = (await session.scalars(select(Admin).order_by(Admin.full_name))).all()
    await callback.message.edit_text(
        f"👤 <b>Администраторы</b>\n\nВсего: {len(admins)}",
        reply_markup=admins_list_kb(list(admins)),
    )


@router.callback_query(SuperMenu.filter(F.section == "admins"))
async def show_admins(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    await _show_admins(callback, session)
    await callback.answer()


@router.callback_query(AdminAction.filter(F.action == "view"))
async def admin_card(
    callback: CallbackQuery, callback_data: AdminAction, session: AsyncSession
):
    target = await session.get(Admin, callback_data.admin_id)
    if target is None:
        await callback.answer("Не найден", show_alert=True)
        return

    clubs = ", ".join(c.name for c in target.clubs) or "не назначены"
    username = f"@{target.username}" if target.username else "—"

    await callback.message.edit_text(
        f"👤 <b>{target.full_name}</b>\n\n"
        f"Username: {username}\n"
        f"Telegram ID: <code>{target.telegram_id}</code>\n"
        f"Роль: {'главный администратор' if target.role == AdminRole.SUPERADMIN else 'администратор'}\n"
        f"Статус: {'активен' if target.is_active else 'неактивен'}\n"
        f"Клубы: {clubs}",
        reply_markup=admin_card_kb(target),
    )
    await callback.answer()


@router.callback_query(AdminAction.filter(F.action == "toggle"))
async def admin_toggle(
    callback: CallbackQuery,
    callback_data: AdminAction,
    session: AsyncSession,
    admin: Admin,
):
    target = await session.get(Admin, callback_data.admin_id)

    if target.id == admin.id:
        await callback.answer("Нельзя деактивировать себя", show_alert=True)
        return
    if target.role == AdminRole.SUPERADMIN:
        await callback.answer(
            "Главный администратор задаётся в .env", show_alert=True
        )
        return

    target.is_active = not target.is_active
    await audit.log(
        session, "admin_toggled",
        actor_type="admin", actor_id=admin.telegram_id,
        entity_type="admin", entity_id=target.id, is_active=target.is_active,
    )
    await session.commit()

    await callback.answer("Активирован" if target.is_active else "Деактивирован")
    await _show_admins(callback, session)


@router.callback_query(AdminAction.filter(F.action == "clubs"))
async def admin_clubs_start(
    callback: CallbackQuery,
    callback_data: AdminAction,
    session: AsyncSession,
    state: FSMContext,
):
    target = await session.get(Admin, callback_data.admin_id)
    clubs = (
        await session.scalars(
            select(Club).where(Club.is_active.is_(True)).order_by(Club.name)
        )
    ).all()

    selected = {c.id for c in target.clubs}
    await state.update_data(selected=list(selected))

    await callback.message.edit_text(
        f"🏢 Клубы для <b>{target.full_name}</b>\n\nОтметьте нужные:",
        reply_markup=admin_clubs_kb(target.id, list(clubs), selected),
    )
    await callback.answer()


@router.callback_query(AdminClubToggle.filter())
async def admin_club_toggle(
    callback: CallbackQuery,
    callback_data: AdminClubToggle,
    session: AsyncSession,
    state: FSMContext,
):
    data = await state.get_data()
    selected = set(data.get("selected", []))

    selected.symmetric_difference_update({callback_data.club_id})
    await state.update_data(selected=list(selected))

    clubs = (
        await session.scalars(
            select(Club).where(Club.is_active.is_(True)).order_by(Club.name)
        )
    ).all()
    await callback.message.edit_reply_markup(
        reply_markup=admin_clubs_kb(callback_data.admin_id, list(clubs), selected)
    )
    await callback.answer()


@router.callback_query(AdminClubsSave.filter())
async def admin_clubs_save(
    callback: CallbackQuery,
    callback_data: AdminClubsSave,
    session: AsyncSession,
    state: FSMContext,
    admin: Admin,
):
    data = await state.get_data()
    selected = set(data.get("selected", []))

    await session.execute(
        delete(AdminClub).where(AdminClub.admin_id == callback_data.admin_id)
    )
    for club_id in selected:
        session.add(AdminClub(admin_id=callback_data.admin_id, club_id=club_id))

    await audit.log(
        session, "admin_clubs_changed",
        actor_type="admin", actor_id=admin.telegram_id,
        entity_type="admin", entity_id=callback_data.admin_id,
        clubs=list(selected),
    )
    await session.commit()
    await state.clear()

    await callback.answer(f"Сохранено: {len(selected)} клуб(ов)")
    await _show_admins(callback, session)


@router.callback_query(AdminAction.filter(F.action == "add_recent"))
async def admin_add_recent(callback: CallbackQuery, session: AsyncSession):
    """Показывает последних пользователей, которые ещё не админы."""
    admin_ids = select(Admin.telegram_id)
    users = (
        await session.scalars(
            select(User)
            .where(User.telegram_id.not_in(admin_ids))
            .order_by(User.created_at.desc())
            .limit(15)
        )
    ).all()

    if not users:
        await callback.answer("Нет подходящих пользователей", show_alert=True)
        return

    await callback.message.edit_text(
        "Выберите пользователя.\n"
        "<i>Показаны последние 15 из тех, кто писал боту.</i>",
        reply_markup=recent_users_kb(list(users)),
    )
    await callback.answer()


@router.callback_query(PickUser.filter())
async def admin_add_from_user(
    callback: CallbackQuery,
    callback_data: PickUser,
    session: AsyncSession,
    admin: Admin,
):
    user = await session.get(User, callback_data.user_id)
    if user is None:
        await callback.answer("Пользователь не найден", show_alert=True)
        return

    new_admin = Admin(
        telegram_id=user.telegram_id,
        username=user.username,
        full_name=user.full_name,
    )
    session.add(new_admin)
    await session.flush()
    await audit.log(
        session, "admin_created",
        actor_type="admin", actor_id=admin.telegram_id,
        entity_type="admin", entity_id=new_admin.id,
        telegram_id=user.telegram_id,
    )
    await session.commit()

    await callback.answer(f"{user.full_name} назначен администратором")
    await _show_admins(callback, session)


@router.callback_query(AdminAction.filter(F.action == "add_manual"))
async def admin_add_manual_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminForm.waiting_telegram_id)
    await callback.message.edit_text(
        "Введите Telegram ID нового администратора.\n\n"
        "<i>Узнать ID можно через @userinfobot</i>",
        reply_markup=back_only_kb("admins"),
    )
    await callback.answer()


@router.message(AdminForm.waiting_telegram_id)
async def admin_add_manual_finish(
    message: Message, state: FSMContext, session: AsyncSession, admin: Admin
):
    raw = message.text.strip()
    if not raw.isdigit():
        await message.answer("Нужно число. Попробуйте ещё раз:")
        return

    telegram_id = int(raw)
    exists = await session.scalar(
        select(Admin).where(Admin.telegram_id == telegram_id)
    )
    if exists:
        await message.answer("Такой администратор уже есть")
        return

    user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    full_name = user.full_name if user else f"ID {telegram_id}"

    new_admin = Admin(
        telegram_id=telegram_id,
        username=user.username if user else None,
        full_name=full_name,
    )
    session.add(new_admin)
    await session.flush()
    await audit.log(
        session, "admin_created",
        actor_type="admin", actor_id=admin.telegram_id,
        entity_type="admin", entity_id=new_admin.id, telegram_id=telegram_id,
    )
    await session.commit()
    await state.clear()

    note = "" if user else "\n\n<i>Имя обновится, когда он напишет боту.</i>"
    await message.answer(
        f"✅ {full_name} назначен администратором.{note}", reply_markup=root_kb()
    )


# ──────────────── поиск ────────────────

@router.callback_query(SuperMenu.filter(F.section == "search"))
async def show_search(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "🔍 <b>Поиск</b>\n\nЧто ищем?", reply_markup=search_kb()
    )
    await callback.answer()


@router.callback_query(SearchMode.filter())
async def search_start(
    callback: CallbackQuery, callback_data: SearchMode, state: FSMContext
):
    await state.set_state(SearchForm.waiting_query)
    await state.update_data(mode=callback_data.mode)

    hint = (
        "Введите ID сертификата:"
        if callback_data.mode == "cert"
        else "Введите username, Telegram ID или часть имени:"
    )
    await callback.message.edit_text(hint, reply_markup=back_only_kb("search"))
    await callback.answer()


@router.message(SearchForm.waiting_query)
async def search_execute(message: Message, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    query = message.text.strip()
    await state.clear()

    if data["mode"] == "cert":
        await _search_certificate(message, session, query)
    else:
        await _search_user(message, session, query)


async def _search_certificate(message: Message, session: AsyncSession, query: str):
    cert = await session.scalar(
        select(Certificate).where(Certificate.public_id == query.lstrip("cert_"))
    )
    if cert is None:
        await message.answer("Сертификат не найден", reply_markup=root_kb())
        return

    await message.answer(
        f"🎫 <code>{cert.public_id}</code>\n\n"
        f"Владелец: {cert.user.full_name}\n"
        f"Telegram ID: <code>{cert.user.telegram_id}</code>\n"
        f"Клуб: {cert.club.name}\n"
        f"Место: {cert.place}\n"
        f"Минут: {cert.minutes_left} из {cert.minutes_total}\n"
        f"Статус: {STATUS_LABELS[cert.status]}\n"
        f"Выдан: {cert.issued_at:%d.%m.%Y %H:%M}",
        reply_markup=root_kb(),
    )


async def _search_user(message: Message, session: AsyncSession, query: str):
    clean = query.lstrip("@")
    conditions = [
        User.username.ilike(f"%{clean}%"),
        User.full_name.ilike(f"%{clean}%"),
    ]
    if clean.isdigit():
        conditions.append(User.telegram_id == int(clean))

    users = (
        await session.scalars(select(User).where(or_(*conditions)).limit(10))
    ).all()

    if not users:
        await message.answer("Не найдено", reply_markup=root_kb())
        return

    lines = []
    for user in users:
        certs = await session.scalar(
            select(Certificate).where(Certificate.user_id == user.id)
            .with_only_columns(Certificate.id).limit(1)
        )
        username = f"@{user.username}" if user.username else "—"
        club = user.club.name if user.club else "не выбран"
        lines.append(
            f"👤 <b>{user.full_name}</b>\n"
            f"   {username} | <code>{user.telegram_id}</code>\n"
            f"   Клуб: {club} | Сертификаты: {'есть' if certs else 'нет'}"
        )

    await message.answer("\n\n".join(lines), reply_markup=root_kb())


# ──────────────── статистика ────────────────

@router.callback_query(SuperMenu.filter(F.section == "stats"))
async def show_stats(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    data = await stats.overview(session)
    clubs = await stats.by_clubs(session)

    club_lines = "\n".join(
        f"  {name}: {count} серт. / {spent} мин." for name, count, spent in clubs
    ) or "  нет данных"

    await callback.message.edit_text(
        f"📊 <b>Статистика</b>\n\n"
        f"<b>Пользователи:</b> {data['users']}\n\n"
        f"<b>Заявки:</b> {data['requests']}\n"
        f"  ожидают: {data['pending']}\n"
        f"  одобрено: {data['approved']}\n"
        f"  отклонено: {data['rejected']}\n\n"
        f"<b>Сертификаты:</b> {data['certificates']}\n"
        f"  активны: {data['active']}\n"
        f"  частично: {data['partial']}\n"
        f"  использованы: {data['used']}\n\n"
        f"<b>Минуты:</b>\n"
        f"  выдано: {data['minutes_issued']}\n"
        f"  потрачено: {data['minutes_spent']}\n"
        f"  остаток: {data['minutes_left']}\n\n"
        f"<b>По клубам:</b>\n{club_lines}",
        reply_markup=back_only_kb(),
    )
    await callback.answer()


# ──────────────── журнал ────────────────

ACTION_LABELS = {
    "request_created": "📝 заявка",
    "request_approved": "✅ одобрено",
    "request_rejected": "❌ отклонено",
    "certificate_issued": "🎫 выдан",
    "certificate_spent": "➖ списано",
    "club_created": "🏢 клуб создан",
    "club_renamed": "✏️ клуб переименован",
    "club_toggled": "🔁 клуб переключён",
    "admin_created": "👤 админ добавлен",
    "admin_toggled": "🔁 админ переключён",
    "admin_clubs_changed": "🏢 клубы админа",
}


@router.callback_query(SuperMenu.filter(F.section == "log"))
async def show_log(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    entries = (
        await session.scalars(
            select(AuditLog).order_by(AuditLog.created_at.desc()).limit(20)
        )
    ).all()

    if not entries:
        text = "📋 <b>Журнал</b>\n\nПусто"
    else:
        lines = [
            f"{e.created_at:%d.%m %H:%M} | "
            f"{ACTION_LABELS.get(e.action, e.action)} | "
            f"<code>{e.actor_id or '—'}</code>"
            for e in entries
        ]
        text = "📋 <b>Журнал</b>\n\n" + "\n".join(lines)

    await callback.message.edit_text(text, reply_markup=back_only_kb())
    await callback.answer()