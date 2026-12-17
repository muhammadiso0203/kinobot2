"""Buyruqlar va admin panel tugmasi (har qanday holatda ishlaydi)."""
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import ui
from db import db
from handlers.user import start_movie
from premium import strip_icon
from services import gate
from ui import PANEL_TEXT, Perm, S, ack, admin_menu, esc, ikb, main_menu, show

router = Router()


async def welcome(bot: Bot, user) -> None:
    text = db.get("start_text").replace("{name}", esc(user.full_name))
    url = db.get("codes_url")
    if not url:
        await bot.send_message(user.id, text, reply_markup=main_menu(user.id))
        return
    await bot.send_message(user.id, text, reply_markup=ikb([("🎬 Kino kodlari", url)]))
    if db.is_admin(user.id):     # bitta xabarga ikki xil klaviatura sig'maydi
        await bot.send_message(user.id, "🛠 Admin panel tugmasi pastda.", reply_markup=main_menu(user.id))


async def count_ad(uid: int, sid: int) -> None:
    """Reklama havolasini sanaydi. Faqat botga birinchi marta kirgan odam yangi hisoblanadi."""
    if db.is_admin(uid) or not (await db.run("UPDATE sources SET clicks=clicks+1 WHERE id=?", sid)).rowcount:
        return
    await db.run("UPDATE users SET source_id=? WHERE user_id=? AND source_id IS NULL AND joined_at=last_active", sid, uid)


@router.message(CommandStart())
async def start(m: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    code = (command.args or "").strip().lower()
    if ad := ui.AD_RE.fullmatch(code):
        await count_ad(m.from_user.id, int(ad[1]))
        code = ad[2] or ""
    if code and ui.CODE_RE.fullmatch(code):
        await start_movie(m.bot, m.from_user, code)
        return
    if await gate(m.bot, m.from_user.id):
        await welcome(m.bot, m.from_user)


@router.message(Command("help"))
async def help_(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("ℹ️ <b>Qanday foydalaniladi?</b>\n\n• Kino <b>kodini</b> yuboring, masalan: <code>125</code>\n"
                   "• Serial bo'lsa, qismlar ro'yxati chiqadi, keraklisini tanlang",
                   reply_markup=main_menu(m.from_user.id))


@router.message(Command("id"))
async def my_id(m: Message):
    await m.answer(f"🆔 Sizning ID: <code>{m.from_user.id}</code>")


@router.message(Command("cancel"))
@router.message(F.text.in_({ui.B_CANCEL, strip_icon(ui.B_CANCEL)}))
async def cancel_msg(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("Bekor qilindi.", reply_markup=main_menu(m.from_user.id))


@router.callback_query(F.data == "cancel")
async def cancel_cb(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    if db.is_admin(cb.from_user.id):
        await show(cb, PANEL_TEXT, admin_menu(cb.from_user.id))
    else:
        await show(cb, "Bekor qilindi.")


@router.callback_query(F.data == "noop")
async def noop(cb: CallbackQuery):
    await ack(cb)


@router.message(Command("admin", "panel"), Perm())
@router.message(F.text.in_({ui.B_ADMIN, strip_icon(ui.B_ADMIN)}), Perm())
async def panel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(PANEL_TEXT, reply_markup=admin_menu(m.from_user.id))


@router.callback_query(F.data == "panel", Perm())
async def panel_cb(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, PANEL_TEXT, admin_menu(cb.from_user.id))


# ---------- adminga yozish ----------
async def ask_contact(bot: Bot, uid: int, state: FSMContext) -> None:
    await state.set_state(S.contact)
    await bot.send_message(uid, "✍️ Xabaringizni yozing.\n"
                           "Matn, rasm yoki video yuborishingiz mumkin.", reply_markup=ui.CANCEL)


@router.callback_query(F.data == "contact")
async def cb_contact(cb: CallbackQuery, state: FSMContext):
    await ack(cb)
    await ask_contact(cb.bot, cb.from_user.id, state)
