"""Admin: statistika, ommaviy xabar, sozlamalar."""
import re

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import ui
from config import OWNER_IDS
from db import DEFAULTS, day_start, db, now
from handlers.admin_channels import resolve_chat
from services import AUDIENCE, KIND_ICON, broadcaster, send_backup
from ui import BACK_PANEL, CANCEL, Perm, S, ack, esc, fdate, ikb, main_menu, num, show

stats_router, cast_router, router = Router(), Router(), Router()
for _r, _p in ((stats_router, "stats"), (cast_router, "broadcast"), (router, "settings")):
    _r.message.filter(Perm(_p))
    _r.callback_query.filter(Perm(_p))


# ======================= STATISTIKA =======================
STAT_TABS = [[("👥 Umumiy", "sx:main"), ("🎬 Top kinolar", "sx:top")], [("📢 Kanallar", "sx:ch"), ("📈 14 kun", "sx:days")], BACK_PANEL]


@stats_router.callback_query(F.data == "sx:main")
async def st_main(cb: CallbackQuery):
    async def c(sql, *a):
        return num(await db.val(sql, *a))
    today, week, month = day_start(), day_start(6), day_start(29)
    U, V = "SELECT COUNT(*) FROM users WHERE ", "SELECT COUNT(*) FROM views WHERE ts>=?"
    text = (
        f"📊 <b>Statistika</b> · {fdate(now(), True)}\n\n"
        f"👥 <b>Foydalanuvchilar:</b> {await c(U + '1')}\n├ ✅ Faol: {await c(U + 'blocked=0')}\n├ 📵 Bloklagan: {await c(U + 'blocked=1')}\n"
        f"└ 🚫 Ban: {await c(U + 'banned=1')}\n\n"
        f"🆕 <b>Yangi qo'shilgan</b>\n├ Bugun: {await c(U + 'joined_at>=?', today)}\n├ 7 kun: {await c(U + 'joined_at>=?', week)}\n"
        f"└ 30 kun: {await c(U + 'joined_at>=?', month)}\n\n"
        f"⚡️ <b>Botdan foydalangan</b>\n├ Bugun: {await c(U + 'last_active>=?', today)}\n└ 7 kun: {await c(U + 'last_active>=?', week)}\n\n"
        f"🎬 <b>Kinolar:</b> {await c('SELECT COUNT(*) FROM movies')} (videolar: {await c('SELECT COUNT(*) FROM parts')})\n"
        f"👁 <b>Ko'rishlar:</b> {await c('SELECT SUM(views) FROM movies')}\n├ Bugun: {await c(V, today)}\n└ 7 kun: {await c(V, week)}")
    await show(cb, text, ikb(*STAT_TABS))


@stats_router.callback_query(F.data == "sx:top")
async def st_top(cb: CallbackQuery):
    week = await db.all("SELECT m.code, m.title, COUNT(*) n FROM views v JOIN movies m ON m.id=v.movie_id WHERE v.ts>=? "
                        "GROUP BY m.id ORDER BY n DESC LIMIT 10", day_start(6))
    top = await db.all("SELECT code, title, views n FROM movies WHERE views>0 ORDER BY views DESC LIMIT 10")

    def fmt(rows):
        return "\n".join(f"{i}. {esc(r['title'][:60])} (<code>{r['code']}</code>) — {num(r['n'])}" for i, r in enumerate(rows, 1)) or "—"
    await show(cb, f"🔥 <b>Hafta topi</b>\n{fmt(week)}\n\n🏆 <b>Umumiy top</b>\n{fmt(top)}", ikb(*STAT_TABS))


@stats_router.callback_query(F.data == "sx:ch")
async def st_channels(cb: CallbackQuery):
    rows = await db.all(
        "SELECT c.*, COALESCE(SUM(u.joined),0) n, COALESCE(SUM(u.joined=1 AND u.ts>=?),0) t, COUNT(u.user_id) s "
        "FROM channels c LEFT JOIN channel_users u ON u.channel_id=c.id GROUP BY c.id ORDER BY c.id", day_start())
    body = "\n\n".join(f"{'🟢' if r['active'] else '⚪️'} {KIND_ICON[r['kind']]} <b>{esc(r['title'])}</b>\n"
                       f"Ko'rsatildi: {num(r['s'])} · Qo'shildi: {num(r['n'])} · Bugun: {num(r['t'])}" for r in rows) or "Kanal yo'q."
    await show(cb, f"📢 <b>Majburiy obuna statistikasi</b>\n\n{body}", ikb(*STAT_TABS))


@stats_router.callback_query(F.data == "sx:days")
async def st_days(cb: CallbackQuery):
    lines = []
    for i in range(13, -1, -1):
        a, b = day_start(i), day_start(i) + 86400
        new = await db.val("SELECT COUNT(*) FROM users WHERE joined_at>=? AND joined_at<?", a, b)
        seen = await db.val("SELECT COUNT(*) FROM views WHERE ts>=? AND ts<?", a, b)
        lines.append(f"{fdate(a)[:5]}  {new:>7}  {seen:>9}")
    await show(cb, "📈 <b>Oxirgi 14 kun</b>\n\n<pre>Sana     Yangi   Ko'rish\n" + "\n".join(lines) + "</pre>", ikb(*STAT_TABS))


# ======================= OMMAVIY XABAR =======================
@cast_router.callback_query(F.data == "bc:new")
async def bc_new(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    if broadcaster.busy:
        return await ack(cb, "Hozir boshqa xabar yuborilmoqda. Tugashini kuting.", True)
    await state.set_state(S.b_message)
    await show(cb, "✉️ Foydalanuvchilarga yuboriladigan xabarni tashlang (matn, rasm, video, ovozli...):", CANCEL)


@cast_router.message(S.b_message)
async def bc_message(m: Message, state: FSMContext):
    if m.media_group_id:
        return await m.answer("❗️ Albom qo'llanmaydi, bitta rasm yoki video yuboring.", reply_markup=CANCEL)
    await state.update_data(mid=m.message_id, markup=None)
    await state.set_state(S.b_buttons)
    await m.answer("🔘 Xabar ostiga tugma qo'shasizmi? Har qatorda bittadan yozing:\n\n<code>Kanalimiz | https://t.me/kanal</code>",
                   reply_markup=ikb([("⏭ Tugmasiz", "bc:nobtn")], [(ui.B_CANCEL, "cancel")]))


async def _bc_preview(bot, uid: int, state: FSMContext, markup) -> str | None:
    d = await state.get_data()
    try:
        await bot.copy_message(uid, uid, d["mid"], reply_markup=markup)
    except TelegramAPIError as e:
        return str(e)
    await state.update_data(markup=markup.model_dump_json(exclude_none=True) if markup else None)
    await state.set_state(S.b_confirm)
    n = {k: await db.val(f"SELECT COUNT(*) FROM users WHERE {w}") for k, (_, w) in AUDIENCE.items()}
    await bot.send_message(uid, "👆 Xabar shunday ko'rinadi. Kimga yuboramiz?", reply_markup=ikb(
        [(f"📤 Hammaga ({num(n['all'])})", "bc:go:all:copy")], [(f"🟢 30 kunda faollarga ({num(n['active'])})", "bc:go:active:copy")],
        [(f"↪️ Forward qilib hammaga ({num(n['all'])})", "bc:go:all:forward")] if not markup else [], [(ui.B_CANCEL, "cancel")]))
    return None


@cast_router.callback_query(F.data == "bc:nobtn", S.b_buttons)
async def bc_nobtn(cb: CallbackQuery, state: FSMContext):
    await ack(cb)
    if err := await _bc_preview(cb.bot, cb.from_user.id, state, None):
        await cb.bot.send_message(cb.from_user.id, f"❌ Bu xabarni yuborib bo'lmaydi: {esc(err)}", reply_markup=CANCEL)


@cast_router.message(S.b_buttons)
async def bc_buttons(m: Message, state: FSMContext):
    rows = []
    for line in (m.text or "").strip().splitlines():
        x = re.fullmatch(r"\s*(.+?)\s*\|\s*(https?://\S+|tg://\S+)\s*", line)
        if not x:
            return await m.answer("❗️ Format: <code>Tugma nomi | https://havola</code>", reply_markup=CANCEL)
        rows.append([(x[1], x[2])])
    if not rows:
        return await m.answer("❗️ Format: <code>Tugma nomi | https://havola</code>", reply_markup=CANCEL)
    if err := await _bc_preview(m.bot, m.from_user.id, state, ikb(*rows)):
        await m.answer(f"❌ Xato: {esc(err)}\nTugmalarni qaytadan yuboring.", reply_markup=CANCEL)


@cast_router.callback_query(F.data.startswith("bc:go:"), S.b_confirm)
async def bc_go(cb: CallbackQuery, state: FSMContext):
    _, _, audience, mode = cb.data.split(":")
    if broadcaster.busy:
        return await ack(cb, "Hozir boshqa xabar yuborilmoqda.", True)
    d = await state.get_data()
    await state.clear()
    if "mid" not in d:
        return await ack(cb)
    total = await db.val(f"SELECT COUNT(*) FROM users WHERE {AUDIENCE[audience][1]}")
    await ack(cb, "Boshlandi")
    msg = await cb.bot.send_message(cb.from_user.id, "📤 <b>Xabar yuborilmoqda...</b>")
    cur = await db.run("INSERT INTO broadcasts(admin_id,from_chat,message_id,markup,mode,audience,status,total,progress_msg,created_at) "
                       "VALUES(?,?,?,?,?,?,'running',?,?,?)", cb.from_user.id, cb.from_user.id, d["mid"], d["markup"], mode,
                       audience, total, msg.message_id, now())
    broadcaster.start(cb.bot, cur.lastrowid)


@cast_router.callback_query(F.data.startswith("bc:stop:"))
async def bc_stop(cb: CallbackQuery):
    await db.run("UPDATE broadcasts SET status='stopped' WHERE id=? AND status='running'", int(cb.data.split(":")[2]))
    await ack(cb, "To'xtatilmoqda...")


# ======================= SOZLAMALAR =======================
TOGGLES = {"protect": "🔒 Saqlash/uzatishni taqiqlash", "maintenance": "🛠 Texnik ishlar rejimi",
           "autopost": "📣 Yangi kinoni kanalga avto-joylash", "autobackup": "💾 Har kuni zaxira nusxa"}
TEXTS = {"start_text": ("👋 Salomlashuv matni", "\n\n<code>{name}</code> o'rniga foydalanuvchi ismi qo'yiladi."),
         "sub_text": ("🔔 Obuna so'rash matni", ""),
         "footer": ("📎 Kino tagidagi reklama", "\n\nMasalan kanalingiz havolasi, 200 belgigacha.")}


async def settings_panel():
    al = db.num("autodelete")
    return ("⚙️ <b>Sozlamalar</b>\n\n"
            f"⏳ Kinoni avto-o'chirish: <b>{f'{al} daqiqa' if al else 'yo‘q'}</b>\n"
            f"🗄 Baza kanal: <b>{esc(db.get('base_title')) or 'ulanmagan'}</b>\n"
            f"📣 E'lon kanali: <b>{esc(db.get('post_title')) or 'ulanmagan'}</b>\n"
            f"🎬 «Kino kodlari» tugmasi: <b>{esc(db.get('codes_url')) or 'yo‘q'}</b>",
            ikb(*[[(("✅ " if db.on(k) else "❌ ") + v, f"st:t:{k}")] for k, v in TOGGLES.items()],
                [("⏳ Avto-o'chirish", "st:v:autodelete")],
                [("🗄 Baza kanal", "st:c:base"), ("📣 E'lon kanali", "st:c:post")],
                [("🎬 «Kino kodlari» tugmasi", "st:v:codes_url")], [("💎 Premium emoji", "pe:main")],
                [("👋 Salomlashuv", "st:v:start_text"), ("🔔 Obuna matni", "st:v:sub_text")],
                [("📎 Kino reklamasi", "st:v:footer")],
                [("💾 Bazani yuklab olish", "st:backup")], BACK_PANEL))


@router.callback_query(F.data == "st:main")
async def st_panel(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, *await settings_panel())


@router.callback_query(F.data.startswith("st:t:"))
async def st_toggle(cb: CallbackQuery):
    key = cb.data.split(":")[2]
    if key == "autopost" and not db.on(key) and not db.get("post_channel"):
        return await ack(cb, "Avval «📣 E'lon kanali» ni ulang.", True)
    if key in TOGGLES:
        await db.set(key, 0 if db.on(key) else 1)
    await show(cb, *await settings_panel())


@router.callback_query(F.data == "st:backup")
async def st_backup(cb: CallbackQuery):
    if cb.from_user.id not in OWNER_IDS:
        return await ack(cb, "Bazani faqat bosh admin yuklab oladi.", True)
    await ack(cb, "Tayyorlanmoqda...")
    await send_backup(cb.bot, [cb.from_user.id])


@router.callback_query(F.data.startswith("st:v:"))
async def st_value(cb: CallbackQuery, state: FSMContext):
    key = cb.data.split(":")[2]
    if key not in TEXTS and key not in ("autodelete", "codes_url"):
        return await show(cb, *await settings_panel())     # eski xabardagi tugma
    await state.clear()
    await state.set_state(S.s_value)
    await state.update_data(key=key)
    if key == "autodelete":
        return await show(cb, "⏳ Kino yuborilgandan necha <b>daqiqa</b> keyin chatdan o'chirilsin?\n\n0 = o'chirilmaydi, eng ko'pi 2800.", CANCEL)
    if key == "codes_url":
        return await show(cb, "🎬 <b>«Kino kodlari» tugmasi</b>\n\nBu tugma /start matni tagida chiqadi va bosilganda kanalingizni ochadi.\n\n"
                          f"Hozir: {esc(db.get(key)) or 'ulanmagan'}\n\nKanal havolasini yoki @username'ini yuboring:\n"
                          "<code>https://t.me/kanalingiz</code>\n\nTugmani olib tashlash uchun <code>-</code> yuboring.", CANCEL)
    name, hint = TEXTS[key]
    await show(cb, f"<b>{name}</b>\n\nHozirgi matn:\n{db.get(key) or '—'}\n\n➖➖➖\nYangi matnni yuboring. Qalin, havola kabi bezaklar saqlanadi. "
               f"Asl holiga qaytarish uchun <code>-</code> yuboring.{hint}", CANCEL)


@router.message(S.s_value)
async def st_value_save(m: Message, state: FSMContext):
    key = (await state.get_data())["key"]
    t = (m.text or "").strip()
    if not t:
        return await m.answer("Matn yuboring.", reply_markup=CANCEL)
    if key == "autodelete":
        if not re.fullmatch(r"\d{1,4}", t) or int(t) > 2800:
            return await m.answer("0 dan 2800 gacha son yozing.", reply_markup=CANCEL)
        await db.set(key, int(t))
    elif t == "-":
        await db.set(key, DEFAULTS[key])
    elif key == "codes_url":
        x = re.fullmatch(r"(?:(?:https?://)?(?:t|telegram)\.me/|@)(\+[\w-]+|joinchat/[\w-]+|[A-Za-z]\w{3,31})/?", t)
        if not x:
            return await m.answer("❗️ Havola noto'g'ri. Masalan: <code>https://t.me/kanalingiz</code> yoki <code>@kanalingiz</code>",
                                  reply_markup=CANCEL)
        await db.set(key, f"https://t.me/{x[1]}")
    elif len(t) > (200 if key == "footer" else 2000):
        return await m.answer(f"Matn juda uzun ({len(t)} belgi). Qisqartiring.", reply_markup=CANCEL)
    else:
        await db.set(key, m.html_text.strip())
    await state.clear()
    text, kb = await settings_panel()
    await m.answer("✅ Saqlandi.\n\n" + text, reply_markup=kb)


CHANNEL_INFO = {
    "base": "🗄 <b>Baza kanal</b>\n\nHar bir kino shu kanalga nusxalanadi. Bot tokeni almashsa ham kinolar yo'qolmaydi.\n"
            "Alohida <b>maxfiy</b> kanal oching va unda «kontentni saqlashni cheklash» ni <b>yoqmang</b>.",
    "post": "📣 <b>E'lon kanali</b>\n\nYangi kinolar haqida «▶️ Tomosha qilish» tugmali postlar shu kanalga joylanadi."}


@router.callback_query(F.data.startswith("st:c:"))
async def st_channel(cb: CallbackQuery, state: FSMContext):
    key = cb.data.split(":")[2]
    await state.clear()
    await state.set_state(S.s_channel)
    await state.update_data(key=key)
    await ack(cb)
    await cb.message.answer(CHANNEL_INFO[key] + "\n\nPastdagi tugma orqali tanlang. Uzish uchun <code>-</code> yuboring.",
                            reply_markup=ui.chat_picker(groups=False, posting=True))


@router.message(S.s_channel)
async def st_channel_save(m: Message, state: FSMContext):
    key = (await state.get_data())["key"]
    if m.text == "-":
        cid, title = "", ""
        if key == "post":
            await db.set("autopost", 0)
    else:
        chat, err = await resolve_chat(m, need_post=True)
        if err:
            return await m.answer("❗️ " + err, reply_markup=ui.chat_picker(groups=False, posting=True))
        cid, title = chat.id, chat.title or ""
    await db.set(f"{key}_channel", cid)
    await db.set(f"{key}_title", title)
    await state.clear()
    await m.answer("✅ Saqlandi.", reply_markup=main_menu(m.from_user.id))
    text, kb = await settings_panel()
    await m.answer(text, reply_markup=kb)
