from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User as TgUser
from sqlalchemy import select

from config import settings
from db.models import Admin, AdminRole


class AuthMiddleware(BaseMiddleware):
    """Кладёт в data объект Admin, если пользователь — админ или суперадмин."""

    async def __call__(self, handler, event: TelegramObject, data: dict[str, Any]):
        tg_user: TgUser | None = data.get("event_from_user")
        session = data["session"]
        admin = None

        if tg_user:
            admin = await session.scalar(
                select(Admin).where(
                    Admin.telegram_id == tg_user.id, Admin.is_active.is_(True)
                )
            )
            if admin is None and tg_user.id in settings.superadmin_ids:
                admin = await self._ensure_superadmin(session, tg_user)

        data["admin"] = admin
        data["is_superadmin"] = bool(admin and admin.role == AdminRole.SUPERADMIN)
        return await handler(event, data)

    @staticmethod
    async def _ensure_superadmin(session, tg_user: TgUser) -> Admin:
        """Суперадмин из .env заводится в БД при первом обращении.

        Нужно, потому что заявки и сертификаты ссылаются на admins.id
        внешним ключом — без записи в таблице выдать сертификат нельзя.
        """
        admin = Admin(
            telegram_id=tg_user.id,
            username=tg_user.username,
            full_name=tg_user.full_name,
            role=AdminRole.SUPERADMIN,
        )
        session.add(admin)
        await session.commit()
        await session.refresh(admin)
        return admin