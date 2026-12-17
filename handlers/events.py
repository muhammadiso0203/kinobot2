"""Telegramdan keladigan xizmat hodisalari: zayafka, kanaldan chiqish, botni bloklash."""
import logging

from aiogram import Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import ChatJoinRequest, ChatMemberUpdated, ErrorEvent

from db import db, now
from services import mark_joined

router = Router()
log = logging.getLogger("kinobot")


@router.chat_join_request()
async def join_request(r: ChatJoinRequest):
    uid = r.from_user.id
    await db.run("INSERT OR REPLACE INTO join_requests VALUES(?,?,?)", r.chat.id, uid, now())
    for ch in await db.all("SELECT * FROM channels WHERE chat_id=?", r.chat.id):
        await mark_joined(r.bot, ch, uid)
        if ch["auto_approve"]:
            try:
                await r.approve()
            except TelegramAPIError as e:
                log.warning("Zayafka tasdiqlanmadi: %s", e)


@router.chat_member()
async def member_changed(u: ChatMemberUpdated):
    if u.new_chat_member.status in ("left", "kicked"):
        await db.run("DELETE FROM join_requests WHERE chat_id=? AND user_id=?", u.chat.id, u.new_chat_member.user.id)


@router.my_chat_member()
async def me_changed(u: ChatMemberUpdated):
    if u.chat.type == "private":
        await db.run("UPDATE users SET blocked=? WHERE user_id=?",
                     int(u.new_chat_member.status == "kicked"), u.from_user.id)


@router.error()
async def on_error(e: ErrorEvent):
    log.error("Kutilmagan xato", exc_info=e.exception)
    return True
