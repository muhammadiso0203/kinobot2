"""Admin: majburiy obuna kanallari — oddiy, maxfiy, zayafka va tashqi havola."""
import re

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, MessageOriginChannel, MessageOriginChat

import ui
from db import db, now
from services import KIND_ICON
from ui import BACK_PANEL, CANCEL, Perm, S, ack, esc, fdate, ikb, main_menu, num, show

router = Router()
router.message.filter(Perm("channels"))
router.callback_query.filter(Perm("channels"))

KIND = {"public": "Oddiy (ochiq) kanal", "private": "Maxfiy kanal", "request": "Zayafka kanal", "link": "Tashqi havola"}


# ---------- kanalni xabardan aniqlash (sozlamalar bo'limi ham ishlatadi) ----------
async def resolve_chat(m: Message, need_post: bool = False):
    """(chat, xato) qaytaradi. Kanal tanlash tugmasi, forward, @username, havola va ID ni tushunadi."""
    ref = None
    if m.chat_shared:
        ref = m.chat_shared.chat_id
    elif isinstance(m.forward_origin, MessageOriginChannel):
        ref = m.forward_origin.chat.id
    elif isinstance(m.forward_origin, MessageOriginChat):
        ref = m.forward_origin.sender_chat.id
    elif m.text:
        t = m.text.strip()
        if re.fullmatch(r"-?\d{6,}", t):
            ref = int(t)
        elif re.search(r"t\.me/(\+|joinchat/)", t):
            return None, ("Maxfiy havoladan kanalni aniqlab bo'lmaydi. «📢 Kanal tanlash» tugmasini bosing "
                          "yoki kanaldan istalgan postni forward qiling.")
        elif x := re.fullmatch(r"(?:https?://)?(?:t\.me/|@)?([A-Za-z]\w{3,31})/?", t):
            ref = "@" + x.group(1)
    if ref is None:
        return None, "Kanalni tugma orqali tanlang, postini forward qiling yoki @username yuboring."
    try:
        chat = await m.bot.get_chat(ref)
        me = await m.bot.get_chat_member(chat.id, m.bot.id)
    except TelegramAPIError:
        return None, "Bot bu kanalni ko'ra olmayapti. Botni kanalga <b>admin</b> qilib qo'shing va qaytadan yuboring."
    if chat.type not in ("channel", "supergroup", "group"):
        return None, "Bu kanal yoki guruh emas."
    if me.status != "administrator":
        return None, f"Bot «{esc(chat.title or '')}» da <b>admin emas</b>. Admin qiling va qaytadan yuboring."
    if need_post and chat.type == "channel" and not me.can_post_messages:
        return None, "Botga kanalda <b>xabar joylash</b> huquqini bering va qaytadan yuboring."
    return chat, ""


async def make_link(bot: Bot, chat, kind: str) -> tuple[str, str]:
    """(havola, xato)"""
    if kind == "public":
        if not chat.username:
            return "", "Bu kanalning @username'i yo'q, ya'ni u maxfiy. «🔒 Maxfiy» turini tanlab qo'shing."
        return f"https://t.me/{chat.username}", ""
    try:
        link = await bot.create_chat_invite_link(chat.id, name="Kino bot", creates_join_request=kind == "request")
        return link.invite_link, ""
    except TelegramAPIError:
        return "", "Botga kanalda <b>havola orqali odam qo'shish</b> (Invite users) huquqini bering va qaytadan yuboring."


# ---------- ro'yxat ----------
async def panel():
    rows = await db.all("SELECT c.*, (SELECT COUNT(*) FROM channel_users WHERE channel_id=c.id AND joined=1) n "
                        "FROM channels c ORDER BY id")
    text = "📢 <b>Majburiy obuna</b>\n\n" + (
        "\n".join(f"{'🟢' if r['active'] else '⚪️'} {KIND_ICON[r['kind']]} {esc(r['title'])} — +{num(r['n'])}"
                  + (f" / {num(r['join_limit'])}" if r["join_limit"] else "")
                  + (f" · ⏰ {fdate(r['expires_at'], True)}" if r["expires_at"] else "") for r in rows)
        if rows else "Hali kanal qo'shilmagan, botdan obunasiz foydalaniladi.")
    text += "\n\n<i>Adminlardan obuna so'ralmaydi.</i>"
    return text, ikb(*[[(f"{KIND_ICON[r['kind']]} {r['title'][:40]}", f"ch:v:{r['id']}")] for r in rows],
                     [("➕ Oddiy kanal", "ch:add:public"), ("➕ Maxfiy kanal", "ch:add:private")],
                     [("➕ Zayafka kanal", "ch:add:request"), ("➕ Tashqi havola", "ch:add:link")], BACK_PANEL)


@router.callback_query(F.data == "ch:list")
async def ch_list(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, *await panel())


async def card(cid: int):
    c = await db.one("SELECT * FROM channels WHERE id=?", cid)
    if not c:
        return "Kanal o'chirilgan.", ikb([("⬅️ Orqaga", "ch:list")])
    joined = await db.val("SELECT COUNT(*) FROM channel_users WHERE channel_id=? AND joined=1", cid)
    text = (f"{KIND_ICON[c['kind']]} <b>{esc(c['title'])}</b>\n\nTuri: {KIND[c['kind']]}\nHolati: "
            f"{'🟢 yoqilgan' if c['active'] else '⚪️ o‘chirilgan'}\nHavola: {esc(c['url'])}\n"
            f"👥 Bot orqali qo'shilgan: <b>{num(joined)}</b>\n🏁 Limit: {num(c['join_limit']) if c['join_limit'] else 'yo‘q'}\n⏰ Muddat: "
            + ("yo'q" if not c["expires_at"] else fdate(c["expires_at"], True) + (" gacha" if c["expires_at"] > now() else " da tugagan")))
    if c["kind"] == "request":
        wait = await db.val("SELECT COUNT(*) FROM join_requests WHERE chat_id=?", c["chat_id"])
        text += f"\n📨 Kelgan zayafkalar: {num(wait)}\n🤖 Avto-tasdiqlash: {'ha' if c['auto_approve'] else 'yo‘q'}"
    if c["warned"]:
        text += "\n\n⚠️ Bot bu kanalni tekshira olmayapti. Uni kanalga admin qiling."
    kb = ikb([("⚪️ O'chirib turish" if c["active"] else "🟢 Yoqish", f"ch:t:{cid}"), ("🏁 Limit", f"ch:lim:{cid}"),
              ("⏰ Muddat", f"ch:exp:{cid}")],
             [("🤖 Avto-tasdiq: " + ("ha" if c["auto_approve"] else "yo'q"), f"ch:auto:{cid}")] if c["kind"] == "request" else [],
             [("🗑 Ro'yxatdan olish", f"ch:rm:{cid}")], [("⬅️ Orqaga", "ch:list")])
    return text, kb


@router.callback_query(F.data.startswith("ch:v:"))
async def ch_view(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, *await card(int(cb.data.split(":")[2])))


@router.callback_query(F.data.startswith("ch:t:"))
async def ch_toggle(cb: CallbackQuery):
    cid = int(cb.data.split(":")[2])
    c = await db.one("SELECT * FROM channels WHERE id=?", cid)
    if c and not c["active"] and c["join_limit"]:
        n = await db.val("SELECT COUNT(*) FROM channel_users WHERE channel_id=? AND joined=1", cid)
        if n >= c["join_limit"]:
            return await ack(cb, "Limit to'lgan. Avval limitni oshiring yoki 0 qiling.", True)
    if c and not c["active"] and 0 < c["expires_at"] <= now():
        return await ack(cb, "Muddati tugagan. «⏰ Muddat» dan yangi muddat belgilang, kanal o'zi yoqiladi.", True)
    await db.run("UPDATE channels SET active=1-active, warned=0 WHERE id=?", cid)
    await show(cb, *await card(cid))


@router.callback_query(F.data.startswith("ch:auto:"))
async def ch_auto(cb: CallbackQuery):
    cid = int(cb.data.split(":")[2])
    await db.run("UPDATE channels SET auto_approve=1-auto_approve WHERE id=?", cid)
    await show(cb, *await card(cid))


@router.callback_query(F.data.startswith("ch:rm:"))
async def ch_rm(cb: CallbackQuery):
    cid = int(cb.data.split(":")[2])
    await show(cb, "🗑 Kanal majburiy obunadan olib tashlansinmi?\n<i>Kanalning o'ziga hech narsa bo'lmaydi.</i>",
               ikb([("🗑 Ha", f"ch:rmok:{cid}"), ("⬅️ Yo'q", f"ch:v:{cid}")]))


@router.callback_query(F.data.startswith("ch:rmok:"))
async def ch_rmok(cb: CallbackQuery):
    await db.run("DELETE FROM channels WHERE id=?", int(cb.data.split(":")[2]))
    await show(cb, *await panel())


@router.callback_query(F.data.startswith("ch:lim:"))
async def ch_limit(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.c_limit)
    await state.update_data(cid=int(cb.data.split(":")[2]))
    await show(cb, "🏁 Bot orqali nechta odam qo'shilgach kanal avtomatik olib tashlansin?\n\nSonini yozing (0 = limitsiz):", CANCEL)


@router.message(S.c_limit)
async def ch_limit_save(m: Message, state: FSMContext):
    if not re.fullmatch(r"\d{1,9}", (m.text or "").strip()):
        return await m.answer("Faqat son yozing, masalan 1000.", reply_markup=CANCEL)
    cid = (await state.get_data())["cid"]
    await state.clear()
    await db.run("UPDATE channels SET join_limit=? WHERE id=?", int(m.text), cid)
    text, kb = await card(cid)
    await m.answer("✅ Saqlandi.\n\n" + text, reply_markup=kb)


# ---------- muddat ----------
@router.callback_query(F.data.regexp(r"^ch:exp:\d+$"))
async def ch_expire(cb: CallbackQuery, state: FSMContext):
    cid = int(cb.data.split(":")[2])
    await state.clear()
    await state.set_state(S.c_expire)
    await state.update_data(cid=cid)
    await show(cb, "⏰ Kanal qancha vaqt majburiy obunada tursin?\n\nTanlang yoki o'zingiz yozing: <code>12 soat</code>, <code>10 kun</code>.\n"
               "<i>Vaqt hozirdan boshlab hisoblanadi.</i>",
               ikb([("24 soat", f"ch:exp:{cid}:24"), ("3 kun", f"ch:exp:{cid}:72")],
                   [("7 kun", f"ch:exp:{cid}:168"), ("30 kun", f"ch:exp:{cid}:720")],
                   [("♾ Muddatsiz", f"ch:exp:{cid}:0")], [("⬅️ Orqaga", f"ch:v:{cid}")]))


async def set_expire(cid: int, hours: int) -> None:
    c = await db.one("SELECT * FROM channels WHERE id=?", cid)
    if not c:
        return
    joined = await db.val("SELECT COUNT(*) FROM channel_users WHERE channel_id=? AND joined=1", cid)
    # Muddati tugab o'chgan kanal yangi muddat bilan qayta yoqiladi (limiti to'lmagan bo'lsa)
    revive = 0 < c["expires_at"] <= now() and not (c["join_limit"] and joined >= c["join_limit"])
    await db.run("UPDATE channels SET expires_at=?, active=? WHERE id=?",
                 now() + hours * 3600 if hours else 0, 1 if revive else c["active"], cid)


@router.callback_query(F.data.startswith("ch:exp:"))
async def ch_expire_pick(cb: CallbackQuery, state: FSMContext):
    _, _, cid, hours = cb.data.split(":")
    await state.clear()
    await set_expire(int(cid), int(hours))
    await show(cb, *await card(int(cid)))


@router.message(S.c_expire)
async def ch_expire_save(m: Message, state: FSMContext):
    x = re.fullmatch(r"(\d{1,4})\s*(soat|kun)", (m.text or "").strip().lower())
    hours = int(x[1]) * (24 if x[2] == "kun" else 1) if x else 0
    if not 1 <= hours <= 24 * 365:
        return await m.answer("❗️ Masalan <code>12 soat</code> yoki <code>10 kun</code> deb yozing (1 yilgacha).", reply_markup=CANCEL)
    cid = (await state.get_data())["cid"]
    await state.clear()
    await set_expire(cid, hours)
    text, kb = await card(cid)
    await m.answer("✅ Saqlandi.\n\n" + text, reply_markup=kb)


# ---------- qo'shish ----------
@router.callback_query(F.data.startswith("ch:add:"))
async def ch_add(cb: CallbackQuery, state: FSMContext):
    kind = cb.data.split(":")[2]
    await state.clear()
    if kind == "link":
        await state.set_state(S.c_link)
        return await show(cb, "🔗 <b>Tashqi havola</b> (Instagram, YouTube, boshqa bot...)\n\nBunday yuboring:\n"
                          "<code>Instagram sahifamiz | https://instagram.com/nomi</code>\n\n"
                          "<i>Telegram bunday havolada obunani tekshira olmaydi: foydalanuvchiga bir marta ko'rsatiladi.</i>", CANCEL)
    await state.set_state(S.c_pick)
    await state.update_data(kind=kind)
    await ack(cb)
    note = {"public": "", "private": "\n\nMaxfiy havolani bot o'zi yaratadi.",
            "request": "\n\nZayafka havolasini bot o'zi yaratadi. Foydalanuvchi zayafka yuborishi bilan "
                       "kino ochiladi, tasdiqlashingiz shart emas."}[kind]
    await cb.message.answer(f"{KIND_ICON[kind]} <b>{KIND[kind]} qo'shish</b>\n\nPastdagi «📢 Kanal tanlash» tugmasini bosing — "
                            "bot kanalga avtomatik admin qilinadi.\n\nYoki botni o'zingiz admin qilib, kanal postini forward qiling / "
                            f"@username yuboring.{note}", reply_markup=ui.chat_picker())


@router.message(S.c_pick)
async def ch_pick(m: Message, state: FSMContext):
    kind = (await state.get_data())["kind"]
    chat, err = await resolve_chat(m)
    url = ""
    if not err:
        if await db.val("SELECT 1 FROM channels WHERE chat_id=?", chat.id):
            err = "Bu kanal allaqachon ro'yxatda bor."
        else:
            url, err = await make_link(m.bot, chat, kind)
    if err:
        return await m.answer("❗️ " + err, reply_markup=ui.chat_picker())
    cur = await db.run("INSERT INTO channels(chat_id,kind,title,url,created_at) VALUES(?,?,?,?,?)",
                       chat.id, kind, (chat.title or "Kanal")[:60], url, now())
    await state.clear()
    await m.answer("✅ Kanal qo'shildi!", reply_markup=main_menu(m.from_user.id))
    text, kb = await card(cur.lastrowid)
    await m.answer(text, reply_markup=kb)


@router.message(S.c_link)
async def ch_link(m: Message, state: FSMContext):
    x = re.fullmatch(r"(.+?)\s*\|\s*(https?://[^\s|]+\.[^\s|]+)", (m.text or "").strip())
    if not x:
        return await m.answer("❗️ Format: <code>Nomi | https://havola.com</code>", reply_markup=CANCEL)
    cur = await db.run("INSERT INTO channels(kind,title,url,created_at) VALUES('link',?,?,?)", x[1][:60], x[2], now())
    await state.clear()
    text, kb = await card(cur.lastrowid)
    await m.answer("✅ Qo'shildi!\n\n" + text, reply_markup=kb)
