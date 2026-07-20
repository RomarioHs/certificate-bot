from aiogram.filters import Filter
from aiogram.types import TelegramObject

from db.models import Admin, AdminRole


class IsSuperAdmin(Filter):
    """Проверка через data['admin'], который кладёт AuthMiddleware."""

    async def __call__(self, event: TelegramObject, admin: Admin | None = None) -> bool:
        return admin is not None and admin.role == AdminRole.SUPERADMIN


class IsAdmin(Filter):
    async def __call__(self, event: TelegramObject, admin: Admin | None = None) -> bool:
        return admin is not None