from aiogram import BaseMiddleware
from typing import Any, Awaitable, Callable, Dict
from app.db import SessionLocal
from app.services.core import get_or_create_user

class DatabaseMiddleware(BaseMiddleware):
    async def __call__(self, handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]], event: Any, data: Dict[str, Any]):
        async with SessionLocal() as session:
            data["session"] = session
            try:
                from_user = getattr(event, "from_user", None)
                if from_user is not None:
                    data["db_user"] = await get_or_create_user(session, from_user)
                return await handler(event, data)
            except Exception:
                await session.rollback()
                raise
