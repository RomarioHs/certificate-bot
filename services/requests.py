from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from db.models import Admin, Request, RequestStatus, User
from services import audit
from services.exceptions import (
    ClubNotSelected,
    DailyLimitReached,
    RequestAlreadyProcessed,
    TooManyPending,
)


async def create(session: AsyncSession, user: User) -> Request:
    if user.club_id is None:
        raise ClubNotSelected

    pending = await session.scalar(
        select(func.count())
        .select_from(Request)
        .where(Request.user_id == user.id, Request.status == RequestStatus.PENDING)
    )
    if pending >= settings.max_pending_requests:
        raise TooManyPending

    since = datetime.now() - timedelta(days=1)
    today_count = await session.scalar(
        select(func.count())
        .select_from(Request)
        .where(Request.user_id == user.id, Request.created_at >= since)
    )
    if today_count >= settings.max_requests_per_day:
        raise DailyLimitReached

    request = Request(user_id=user.id, club_id=user.club_id)
    session.add(request)
    await session.flush()

    await audit.log(
        session, "request_created",
        actor_type="user", actor_id=user.telegram_id,
        entity_type="request", entity_id=request.id,
        club_id=user.club_id,
    )
    await session.commit()
    await session.refresh(request)
    return request


async def _claim(
    session: AsyncSession, request_id: int, new_status: RequestStatus, **fields
) -> Request:
    """
    Атомарный переход pending → approved/rejected.
    rowcount == 0 означает, что заявку уже обработал кто-то другой.
    """
    result = await session.execute(
        update(Request)
        .where(Request.id == request_id, Request.status == RequestStatus.PENDING)
        .values(status=new_status, processed_at=datetime.now(), **fields)
    )
    if result.rowcount == 0:
        await session.rollback()
        raise RequestAlreadyProcessed

    request = await session.get(Request, request_id)
    return request


async def approve(
    session: AsyncSession, request_id: int, admin: Admin, place: int, type_id: int
) -> Request:
    request = await _claim(
        session, request_id, RequestStatus.APPROVED,
        admin_id=admin.id, place=place, type_id=type_id,
    )
    await audit.log(
        session, "request_approved",
        actor_type="admin", actor_id=admin.telegram_id,
        entity_type="request", entity_id=request_id,
        place=place, type_id=type_id,
    )
    await session.commit()
    return request


async def reject(
    session: AsyncSession, request_id: int, admin: Admin, reason: str | None = None
) -> Request:
    request = await _claim(
        session, request_id, RequestStatus.REJECTED,
        admin_id=admin.id, reject_reason=reason,
    )
    await audit.log(
        session, "request_rejected",
        actor_type="admin", actor_id=admin.telegram_id,
        entity_type="request", entity_id=request_id,
        reason=reason,
    )
    await session.commit()
    return request