"""Foydalanuvchi: kod bo'yicha kino olish, serial qismlari, obuna tekshiruvi, aloqa."""
import time

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import ui
from db import db, now
from services import deliver, gate, missing_channels, parts_kb, sub_kb
from ui import S, ack, esc, ikb, main_menu

router = Router()
_last_contact: dict[int, float] = {}


async def start_movie(bot: Bot, user, code: str) -> None:
    """Kod bo'yicha kinoni topib, obunani tekshirib yuboradi."""
    m = await db.by_code(code)
    if not m:
        miss = code.strip().lstrip("#").lower()
        if ui.CODE_RE.fullmatch(miss) and not db.is_admin(user.id):
            await db.run("INSERT OR REPLACE INTO misses VALUES(?,?,?)", miss, user.id, now())
        await bot.send_message(user.id, f"😕 <code>{esc(code)}</code> kodli kino topilmadi.\n\nKodni tekshirib, qaytadan yuboring.",
                               reply_markup=main_menu(user.id))
        return
    if await gate(bot, user.id, m["code"]):
        await deliver(bot, user.id, m)


# ---------- kino ochish ----------
@router.callback_query(F.data.startswith("pt:"))
async def open_part(cb: CallbackQuery):
    _, mid, n = cb.data.split(":")
    m = await db.movie(int(mid))
    if not m:
        return await ack(cb, "Bu serial o'chirilgan.", True)
    await ack(cb)
    if await gate(cb.bot, cb.from_user.id, m["code"]):
        await deliver(cb.bot, cb.from_user.id, m, int(n))


@router.callback_query(F.data.startswith("pp:"))
async def parts_page(cb: CallbackQuery):
    _, mid, page = cb.data.split(":")
    m = await db.movie(int(mid))
    parts = await db.parts(int(mid)) if m else []
    if parts:
        await _markup(cb, parts_kb(m, parts, int(page)))
    await ack(cb)


async def _markup(cb: CallbackQuery, kb) -> None:
    if isinstance(cb.message, Message):
        try:
            await cb.message.edit_reply_markup(reply_markup=kb)
        except TelegramAPIError:
            pass


@router.callback_query(F.data.startswith("chk:"))
async def check_sub(cb: CallbackQuery):
    code = cb.data[4:]
    left = await missing_channels(cb.bot, cb.from_user.id, confirm_links=True)
    if left:
        await ack(cb, "❌ Siz hali hamma kanallarga a'zo bo'lmadingiz.", True)
        return await _markup(cb, sub_kb(left, code))
    await ack(cb, "✅ Rahmat!")
    if isinstance(cb.message, Message):
        try:
            await cb.message.delete()
        except TelegramAPIError:
            pass
    if code:
        await start_movie(cb.bot, cb.from_user, code)
    else:
        from handlers.common import welcome
        await welcome(cb.bot, cb.from_user)


# ---------- adminga xabar ----------
@router.message(S.contact)
async def contact(m: Message, state: FSMContext):
    uid = m.from_user.id
    await state.clear()
    if time.monotonic() - _last_contact.get(uid, -999) < 60:
        return await m.answer("⏳ Bir daqiqada bitta xabar yuborish mumkin. Biroz kuting.",
                              reply_markup=main_menu(uid))
    _last_contact[uid] = time.monotonic()
    who = f"@{m.from_user.username}" if m.from_user.username else "username yo'q"
    sent = 0
    for admin in db.admins_with("users"):
        try:
            await m.bot.send_message(
                admin, f"📩 <b>Yangi murojaat</b>\n👤 {esc(m.from_user.full_name)} ({who})\n🆔 <code>{uid}</code>",
                reply_markup=ikb([("↩️ Javob yozish", f"us:w:{uid}"), ("👤 Profil", f"us:v:{uid}")]))
            await m.copy_to(admin)
            sent += 1
        except TelegramAPIError:
            pass
    await m.answer("✅ Xabaringiz adminga yuborildi." if sent else "😔 Hozir yuborib bo'lmadi, keyinroq urinib ko'ring.",
                   reply_markup=main_menu(uid))


# ---------- kino kodi (eng oxirida) ----------
@router.message(StateFilter(None), F.text, ~F.text.startswith("/"))
async def by_code(m: Message):
    await start_movie(m.bot, m.from_user, m.text.strip()[:60])


@router.message()
async def unknown(m: Message, state: FSMContext):
    if await state.get_state() is None:
        await m.answer("Kino kodini yuboring 🙂", reply_markup=main_menu(m.from_user.id))
    else:
        await m.answer("Bu yerda boshqa turdagi xabar kutilyapti. Bekor qilish: /cancel")


@router.callback_query()
async def stale(cb: CallbackQuery):
    await ack(cb, "Tugma eskirgan yoki sizda ruxsat yo'q.", True)
