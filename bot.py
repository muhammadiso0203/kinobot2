"""Kino bot: ishga tushirish fayli.  python bot.py"""
import asyncio
import logging
import sys
from logging.handlers import RotatingFileHandler

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramAPIError, TelegramNetworkError, TelegramUnauthorizedError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat

import config
from db import db
from handlers import routers
from middlewares import Guard
from premium import PremiumEmoji
from services import backup_worker, broadcaster, deletion_worker

log = logging.getLogger("kinobot")


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    guard = Guard()
    dp.message.outer_middleware(guard)
    dp.callback_query.outer_middleware(guard)
    dp.include_routers(*routers)
    return dp


async def set_commands(bot: Bot) -> None:
    base = [BotCommand(command="start", description="Botni boshlash"), BotCommand(command="help", description="Yordam")]
    await bot.set_my_commands(base)
    for uid in {*config.OWNER_IDS, *db.admins}:
        try:
            await bot.set_my_commands([*base, BotCommand(command="admin", description="Admin panel")],
                                      scope=BotCommandScopeChat(chat_id=uid))
        except TelegramAPIError:
            pass    # admin hali botga /start bosmagan


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=[
        logging.StreamHandler(),
        RotatingFileHandler(config.DATA_DIR / "bot.log", maxBytes=2_000_000, backupCount=2, encoding="utf-8")])
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML", link_preview_is_disabled=True))
    bot.session.middleware(PremiumEmoji())
    try:
        me = await bot.me()
    except TelegramUnauthorizedError:
        await bot.session.close()
        sys.exit("XATO: bot tokeni noto'g'ri. .env faylidagi BOT_TOKEN ni tekshiring.")
    except TelegramNetworkError:
        await bot.session.close()
        sys.exit("XATO: Telegramga ulanib bo'lmadi. Internetni tekshiring.")
    await db.open()
    dp = build_dispatcher()
    tasks: list[asyncio.Task] = []
    try:
        await set_commands(bot)
        await bot.delete_webhook()
        await broadcaster.resume(bot)
        tasks = [asyncio.create_task(deletion_worker(bot)), asyncio.create_task(backup_worker(bot))]
        log.info("Bot ishga tushdi: @%s", me.username)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        for t in [*tasks, broadcaster.task]:
            if t:
                t.cancel()
        await bot.session.close()
        await db.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
