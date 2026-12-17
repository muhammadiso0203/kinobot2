import asyncio
import time
from collections import defaultdict

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message

from db import db
from ui import ack


class Guard(BaseMiddleware):
    """Ro'yxatga olish, ban, texnik ishlar rejimi va spamdan himoya."""

    def __init__(self) -> None:
        self.hits: dict[int, list[float]] = {}
        self.queue: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

    def _flood(self, uid: int) -> int:
        """Soniyada 2 tadan ko'p so'rovni cheklaydi (qisqa portlashga ruxsat bor)."""
        t = time.monotonic()
        if len(self.hits) > 20000:
            self.hits.clear()
        h = [x for x in self.hits.get(uid, []) if t - x < 5]
        h.append(t)
        self.hits[uid] = h[-20:]
        return len(h)

    async def __call__(self, handler, event, data):
        user = event.from_user
        msg = event if isinstance(event, Message) else event.message
        if not user or user.is_bot or not msg or msg.chat.type != "private":
            return None
        if db.is_admin(user.id) and isinstance(event, Message):
            # Admin birdan ko'p video tashlasa, yuborilgan tartibida ishlanadi
            async with self.queue[user.id]:
                await db.touch(user.id, user.full_name, user.username)
                return await handler(event, data)
        row = await db.touch(user.id, user.full_name, user.username)
        if not db.is_admin(user.id):
            if row["banned"]:
                if isinstance(event, CallbackQuery):
                    await ack(event, "🚫 Siz bloklangansiz", True)
                return None
            n = self._flood(user.id)
            if n > 10:
                if isinstance(event, CallbackQuery):
                    await ack(event, "Sekinroq 🙂")
                elif n == 11:
                    await event.answer("🙂 Juda tez yozyapsiz, bir necha soniya kuting.")
                return None
            if db.on("maintenance"):
                text = "🛠 Botda texnik ishlar ketmoqda. Birozdan so'ng qayting."
                if isinstance(event, CallbackQuery):
                    await ack(event, text, True)
                else:
                    await event.answer(text)
                return None
        return await handler(event, data)
