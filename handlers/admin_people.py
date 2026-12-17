"""Admin: foydalanuvchilar (ban, xabar) va adminlar."""
import re

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, MessageOriginUser

import ui
from config import OWNER_IDS
from db import PERMS, db, now
from services import users_csv
from ui import BACK_PANEL, CANCEL, Perm, S, ack, esc, fdate, ikb, main_menu, num, show

router = Router()
router.message.filter(Perm("users"))
router.callback_query.filter(Perm("users"))
admins_router = Router()
admins_router.message.filter(Perm("admins"))
admins_router.callback_query.filter(Perm("admins"))


async def find_user(m: Message) -> int | None:
    """Tanlash tugmasi, forward, ID yoki @username orqali foydalanuvchi ID si."""
    if m.users_shared:
        return m.users_shared.users[0].user_id
    if isinstance(m.forward_origin, MessageOriginUser):
        return m.forward_origin.sender_user.id
    t = (m.text or "").strip()
    if re.fullmatch(r"\d{4,15}", t):
        return int(t)
    if x := re.fullmatch(r"(?:https?://)?(?:t\.me/|@)?([A-Za-z]\w{3,31})", t):
        return await db.val("SELECT user_id FROM users WHERE username=? COLLATE NOCASE", x.group(1))
    return None


# ======================= FOYDALANUVCHILAR =======================
@router.callback_query(F.data == "us:main")
async def us_main(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    total = await db.val("SELECT COUNT(*) FROM users")
    banned = await db.val("SELECT COUNT(*) FROM users WHERE banned=1")
    await show(cb, f"👥 <b>Foydalanuvchilar:</b> {num(total)}\n🚫 Ban: {num(banned)}",
               ikb([("🔎 Topish", "us:find"), ("📥 Ro'yxat (CSV)", "us:csv")], BACK_PANEL))


@router.callback_query(F.data == "us:csv")
async def us_csv(cb: CallbackQuery):
    await ack(cb, "Tayyorlanmoqda...")
    await cb.bot.send_document(cb.from_user.id, await users_csv(), caption="👥 Foydalanuvchilar (Excelda ochiladi)")


@router.callback_query(F.data == "us:find")
async def us_find(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.u_find)
    await show(cb, "🔎 Foydalanuvchi ID raqami yoki @username'ini yuboring, yoki xabarini forward qiling:", CANCEL)


async def card(uid: int):
    u = await db.one("SELECT * FROM users WHERE user_id=?", uid)
    if not u:
        return "Foydalanuvchi topilmadi.", ikb(BACK_PANEL)
    seen = await db.val("SELECT COUNT(*) FROM views WHERE user_id=?", uid)
    text = (f"👤 <b>{esc(u['full_name'] or '')}</b>" + (f" @{u['username']}" if u["username"] else "") +
            f"\n🆔 <code>{uid}</code>\n📅 Qo'shilgan: {fdate(u['joined_at'], True)}\n🕘 Oxirgi faollik: {fdate(u['last_active'], True)}\n"
            f"🎬 Ko'rgan: {num(seen)}"
            + ("\n🚫 <b>Ban qilingan</b>" if u["banned"] else "") + ("\n📵 Botni bloklagan" if u["blocked"] else "")
            + ("\n👮 Admin" if db.is_admin(uid) else ""))
    return text, ikb([("✅ Bandan olish" if u["banned"] else "🚫 Ban qilish", f"us:ban:{uid}"), ("✉️ Xabar yozish", f"us:w:{uid}")],
                     [("👥 Foydalanuvchilar", "us:main"), *BACK_PANEL])


@router.message(S.u_find)
async def us_found(m: Message, state: FSMContext):
    uid = await find_user(m)
    if not uid or not await db.val("SELECT 1 FROM users WHERE user_id=?", uid):
        return await m.answer("😕 Bunday foydalanuvchi bazada yo'q. Qaytadan yuboring:", reply_markup=CANCEL)
    await state.clear()
    text, kb = await card(uid)
    await m.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("us:v:"))
async def us_view(cb: CallbackQuery):
    await show(cb, *await card(int(cb.data.split(":")[2])))


@router.callback_query(F.data.startswith("us:ban:"))
async def us_ban(cb: CallbackQuery):
    uid = int(cb.data.split(":")[2])
    if db.is_admin(uid):
        return await ack(cb, "Adminni ban qilib bo'lmaydi.", True)
    await db.run("UPDATE users SET banned=1-banned WHERE user_id=?", uid)
    await show(cb, *await card(uid))


@router.callback_query(F.data.startswith("us:w:"))
async def us_write(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.u_write)
    await state.update_data(uid=int(cb.data.split(":")[2]))
    await ack(cb)      # murojaat matni ekranda qolsin, shuning uchun yangi xabar
    await cb.bot.send_message(cb.from_user.id, "✉️ Xabaringizni yuboring (matn, rasm, video...):", reply_markup=CANCEL)


@router.message(S.u_write)
async def us_write_send(m: Message, state: FSMContext):
    uid = (await state.get_data())["uid"]
    await state.clear()
    try:
        await m.bot.send_message(uid, "📬 <b>Admindan xabar:</b>")
        await m.copy_to(uid, reply_markup=ikb([("↩️ Javob yozish", "contact")]))
        await m.answer("✅ Yuborildi.", reply_markup=ikb(BACK_PANEL))
    except TelegramAPIError:
        await m.answer("❌ Yuborib bo'lmadi, foydalanuvchi botni bloklagan bo'lishi mumkin.", reply_markup=ikb(BACK_PANEL))


# ======================= ADMINLAR =======================
async def admin_list():
    rows = await db.all("SELECT * FROM admins ORDER BY added_at")
    text = "👮 <b>Adminlar</b>\n\n👑 Bosh admin: " + ", ".join(f"<code>{i}</code>" for i in sorted(OWNER_IDS))
    text += "\n\nO'zgartirish uchun adminni tanlang:" if rows else "\n\nBoshqa admin yo'q."
    return text, ikb(*[[(f"👤 {(r['name'] or str(r['user_id']))[:40]}", f"ad:v:{r['user_id']}")] for r in rows],
                     [("➕ Admin qo'shish", "ad:add")], BACK_PANEL)


@admins_router.callback_query(F.data == "ad:list")
async def ad_list(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, *await admin_list())


def can_manage(actor: int, target: int) -> bool:
    """Bosh admin hammani, boshqa admin esa faqat o'zidan kuchsiz adminlarni boshqaradi."""
    if target in OWNER_IDS or actor == target:
        return False
    return actor in OWNER_IDS or "admins" not in db.perms(target)


async def admin_card(uid: int):
    a = await db.one("SELECT * FROM admins WHERE user_id=?", uid)
    if not a:
        return await admin_list()
    p = db.perms(uid)
    return (f"👤 <b>{esc(a['name'] or '')}</b>\n🆔 <code>{uid}</code>\n📅 {fdate(a['added_at'])}\n\nRuxsatlarni yoqing yoki o'chiring:",
            ikb(*[[(("✅ " if k in p else "❌ ") + v, f"ad:p:{uid}:{k}")] for k, v in PERMS.items()],
                [("🗑 Adminlikdan olish", f"ad:rm:{uid}")], [("⬅️ Orqaga", "ad:list")]))


@admins_router.callback_query(F.data.startswith("ad:v:"))
async def ad_view(cb: CallbackQuery):
    await show(cb, *await admin_card(int(cb.data.split(":")[2])))


@admins_router.callback_query(F.data.startswith("ad:p:"))
async def ad_perm(cb: CallbackQuery):
    _, _, uid, perm = cb.data.split(":")
    uid, me = int(uid), cb.from_user.id
    if uid not in db.admins:
        return await show(cb, *await admin_list())
    if not can_manage(me, uid):
        return await ack(cb, "Bu adminni o'zgartira olmaysiz.", True)
    if me not in OWNER_IDS and (perm == "admins" or perm not in db.perms(me)):
        return await ack(cb, "Bu ruxsatni faqat bosh admin beradi.", True)
    if perm in PERMS:
        new = db.perms(uid) ^ {perm}
        await db.run("UPDATE admins SET perms=? WHERE user_id=?", ",".join(sorted(new)), uid)
        await db.load_admins()
    await show(cb, *await admin_card(uid))


@admins_router.callback_query(F.data.startswith("ad:rm:"))
async def ad_remove(cb: CallbackQuery):
    uid = int(cb.data.split(":")[2])
    if not can_manage(cb.from_user.id, uid):
        return await ack(cb, "Bu adminni o'chira olmaysiz.", True)
    await show(cb, "Adminlikdan olinsinmi?", ikb([("🗑 Ha", f"ad:rmok:{uid}"), ("⬅️ Yo'q", f"ad:v:{uid}")]))


@admins_router.callback_query(F.data.startswith("ad:rmok:"))
async def ad_remove_ok(cb: CallbackQuery):
    uid = int(cb.data.split(":")[2])
    if not can_manage(cb.from_user.id, uid):
        return await ack(cb, "Bu adminni o'chira olmaysiz.", True)
    await db.run("DELETE FROM admins WHERE user_id=?", uid)
    await db.load_admins()
    await show(cb, *await admin_list())
    try:
        await cb.bot.send_message(uid, "Siz endi admin emassiz.", reply_markup=main_menu(uid))
    except TelegramAPIError:
        pass


@admins_router.callback_query(F.data == "ad:add")
async def ad_add(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.a_pick)
    await ack(cb)
    await cb.message.answer("👮 Yangi adminni pastdagi tugma orqali tanlang, yoki ID raqamini yuboring / xabarini forward qiling.\n\n"
                            "<i>U avval botga /start bosgan bo'lsa yaxshi.</i>", reply_markup=ui.user_picker())


@admins_router.message(S.a_pick)
async def ad_pick(m: Message, state: FSMContext):
    uid = await find_user(m)
    err = None
    if not uid:
        err = "Odam topilmadi. Tugma orqali tanlang yoki ID raqamini yuboring."
    elif db.is_admin(uid):
        err = "U allaqachon admin."
    elif uid == m.bot.id:
        err = "Botning o'zini admin qilib bo'lmaydi."
    if err:
        return await m.answer("❗️ " + err, reply_markup=ui.user_picker())
    name = await db.val("SELECT full_name FROM users WHERE user_id=?", uid)
    if not name and m.users_shared:
        u = m.users_shared.users[0]
        name = " ".join(x for x in (u.first_name, u.last_name) if x)
    # Boshida faqat kino va statistika; qolganini bosh admin o'zi yoqadi
    start = {"movies", "stats"} & db.perms(m.from_user.id)
    await db.run("INSERT INTO admins VALUES(?,?,?,?,?)", uid, name or str(uid), ",".join(sorted(start)), m.from_user.id, now())
    await db.load_admins()
    await state.clear()
    await m.answer("✅ Admin qo'shildi! Endi ruxsatlarini belgilang:", reply_markup=main_menu(m.from_user.id))
    text, kb = await admin_card(uid)
    await m.answer(text, reply_markup=kb)
    try:
        await m.bot.send_message(uid, "🎉 Siz botga <b>admin</b> qilib tayinlandingiz. /admin buyrug'ini bosing.", reply_markup=main_menu(uid))
    except TelegramAPIError:
        pass
