"""Bot mantig'i: obuna tekshiruvi, kino yuborish, ommaviy xabar, fon vazifalari."""
import asyncio
import logging
import time
from datetime import datetime
from urllib.parse import quote

from aiogram import Bot
from aiogram.exceptions import (
    TelegramAPIError, TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter,
)
from aiogram.types import BufferedInputFile, FSInputFile, InlineKeyboardMarkup

from config import DATA_DIR, OWNER_IDS, TZ
from db import db, now
from ui import chunk, esc, ikb, num, visible_len

log = logging.getLogger("kinobot")
add_lock = asyncio.Lock()
KIND_ICON = {"public": "📢", "private": "🔒", "request": "📨", "link": "🔗"}


async def notify(bot: Bot, perm: str, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    for uid in db.admins_with(perm):
        try:
            await bot.send_message(uid, text, reply_markup=kb)
        except TelegramAPIError:
            pass


# ======================= MAJBURIY OBUNA =======================
async def mark_joined(bot: Bot, ch: dict, uid: int) -> None:
    """Bot orqali qo'shilganni hisoblaydi va limit to'lsa kanalni o'chiradi."""
    cur = await db.run("UPDATE channel_users SET joined=1, ts=? WHERE channel_id=? AND user_id=? AND joined=0",
                       now(), ch["id"], uid)
    if cur.rowcount and ch["join_limit"]:
        n = await db.val("SELECT COUNT(*) FROM channel_users WHERE channel_id=? AND joined=1", ch["id"])
        if n >= ch["join_limit"]:
            off = await db.run("UPDATE channels SET active=0 WHERE id=? AND active=1", ch["id"])
            if off.rowcount:
                await notify(bot, "channels", f"🏁 <b>{esc(ch['title'])}</b> limiti to'ldi "
                             f"({num(n)} ta odam). Kanal majburiy obunadan olindi.")


async def _is_member(bot: Bot, ch: dict, uid: int) -> bool:
    if ch["kind"] == "link":   # tashqi havolani tekshirib bo'lmaydi: bir marta ko'rsatiladi
        return bool(await db.val("SELECT joined FROM channel_users WHERE channel_id=? AND user_id=?", ch["id"], uid))
    if ch["kind"] == "request" and await db.val(
            "SELECT 1 FROM join_requests WHERE chat_id=? AND user_id=?", ch["chat_id"], uid):
        return True
    try:
        m = await bot.get_chat_member(ch["chat_id"], uid)
    except (TelegramBadRequest, TelegramForbiddenError) as e:
        err = str(e).lower()
        if "user not found" in err or "participant_id_invalid" in err or "user_id_invalid" in err:
            return False
        # Bot kanaldan chiqarilgan: odamlarni to'sib qo'ymaymiz, adminni ogohlantiramiz
        log.warning("Kanal tekshirilmadi %s: %s", ch["title"], e)
        upd = await db.run("UPDATE channels SET warned=1 WHERE id=? AND warned=0", ch["id"])
        if upd.rowcount:
            await notify(bot, "channels", f"⚠️ <b>{esc(ch['title'])}</b> kanalida obunani tekshira olmayapman.\n"
                         "Bot kanalda <b>admin</b> ekanini tekshiring. Hozircha bu kanal talab qilinmayapti.")
        return True
    except TelegramAPIError as e:
        log.warning("Obuna tekshiruvida xato: %s", e)
        return True
    if ch["warned"]:
        await db.run("UPDATE channels SET warned=0 WHERE id=?", ch["id"])
    return m.status in ("creator", "administrator", "member") or bool(getattr(m, "is_member", False))


async def missing_channels(bot: Bot, uid: int, confirm_links: bool = False) -> list[dict]:
    """Foydalanuvchi hali a'zo bo'lmagan kanallar."""
    if db.is_admin(uid):
        return []
    chans = await db.all("SELECT * FROM channels WHERE active=1 AND (expires_at=0 OR expires_at>?) ORDER BY id", now())
    if not chans:
        return []
    if confirm_links:
        for c in chans:
            if c["kind"] == "link":
                await mark_joined(bot, c, uid)
    ok = await asyncio.gather(*(_is_member(bot, c, uid) for c in chans))
    left = []
    for c, joined in zip(chans, ok):
        if joined:
            await mark_joined(bot, c, uid)
        else:
            await db.run("INSERT INTO channel_users(channel_id,user_id,joined,ts) VALUES(?,?,0,?) "
                         "ON CONFLICT DO UPDATE SET joined=0", c["id"], uid, now())
            left.append(c)
    return left


def sub_kb(left: list[dict], code: str = "") -> InlineKeyboardMarkup:
    return ikb(*[[(f"{KIND_ICON[c['kind']]} {c['title']}", c["url"])] for c in left],
               [("✅ Tekshirish", f"chk:{code}")])


async def gate(bot: Bot, uid: int, code: str = "") -> bool:
    """True = o'tishi mumkin. Aks holda obuna xabarini yuboradi."""
    left = await missing_channels(bot, uid)
    if left:
        await bot.send_message(uid, db.get("sub_text"), reply_markup=sub_kb(left, code))
    return not left


# ======================= KINO YUBORISH =======================
async def bot_link(bot: Bot, code: str) -> str:
    return f"https://t.me/{(await bot.me()).username}?start={code}"


async def movie_caption(m: dict, part: dict | None = None, limit: int = 1024, extra: str = "") -> str:
    genres = await db.genres_of(m["id"])
    head = f"🎬 <b>{esc(m['title'])}</b>" + (f" — {part['number']}-qism" if part else "")
    info = f"\n\n🔢 Kod: <code>{m['code']}</code>"
    if genres:
        info += "\n🎭 " + ", ".join(esc(g["name"]) for g in genres[:6])
    info += f"\n👁 {num(m['views'])}"
    tail = (f"\n\n{db.get('footer')}" if db.get("footer") else "") + extra
    desc = m["description"]
    room = limit - visible_len(head + info + tail) - 3
    if visible_len(desc) > room:
        while desc and visible_len(desc) >= room:
            desc = desc[:-10]
        desc = desc.rstrip() + "…" if desc else ""
    return head + info + (f"\n\n{esc(desc)}" if desc else "") + tail


async def movie_kb(bot: Bot, m: dict, n: int = 0, count: int = 1) -> InlineKeyboardMarkup:
    """n = qism raqami (0 = oddiy kino)."""
    nav = []
    if n:
        if n > 1:
            nav.append((f"⬅️ {n - 1}-qism", f"pt:{m['id']}:{n - 1}"))
        if n < count:
            nav.append((f"{n + 1}-qism ➡️", f"pt:{m['id']}:{n + 1}"))
    share = f"https://t.me/share/url?url={quote(await bot_link(bot, m['code']), safe='')}&text={quote('🎬 ' + m['title'])}"
    return ikb(nav, [("📤 Do'stlarga ulashish", share)])


async def _send_part(bot: Bot, uid: int, p: dict, caption: str, kb: InlineKeyboardMarkup) -> int:
    protect = db.on("protect")
    kw = dict(caption=caption, reply_markup=kb, protect_content=protect)
    try:
        if p["kind"] == "video":
            msg = await bot.send_video(uid, p["file_id"], supports_streaming=True, **kw)
        else:
            msg = await bot.send_document(uid, p["file_id"], **kw)
        return msg.message_id
    except TelegramBadRequest:
        # file_id ishlamadi (masalan, bot tokeni almashgan): baza kanaldagi nusxadan yuboramiz
        if not p["base_msg"]:
            raise
        return (await bot.copy_message(uid, p["base_chat"], p["base_msg"], **kw)).message_id


async def deliver(bot: Bot, uid: int, m: dict, part_no: int | None = None) -> None:
    """Kinoni (yoki serial qismini) foydalanuvchiga yuboradi. Obuna avval tekshirilgan bo'lishi kerak."""
    parts = await db.parts(m["id"])
    if not parts:
        await bot.send_message(uid, "⏳ Bu kino hali yuklanmagan. Keyinroq urinib ko'ring.")
        return
    if len(parts) > 1 and part_no is None:
        await series_menu(bot, uid, m, parts)
        return
    p = next((x for x in parts if x["number"] == part_no), parts[0])
    series = len(parts) > 1
    minutes = db.num("autodelete")
    extra = f"\n\n⏳ Bu xabar {minutes} daqiqadan so'ng o'chiriladi" if minutes else ""
    if not await db.val("SELECT 1 FROM views WHERE user_id=? AND movie_id=? AND ts>?", uid, m["id"], now() - 3600):
        m["views"] += 1
        viewed = True
    else:
        viewed = False
    caption = await movie_caption(m, p if series else None, extra=extra)
    kb = await movie_kb(bot, m, p["number"] if series else 0, len(parts))
    try:
        mid = await _send_part(bot, uid, p, caption, kb)
    except TelegramBadRequest as e:
        log.error("Kino yuborilmadi #%s: %s", m["code"], e)
        await bot.send_message(uid, "😔 Kinoni yuborib bo'lmadi. Adminlarga xabar berildi.")
        await notify(bot, "movies", f"⚠️ <b>#{m['code']} {esc(m['title'])}</b> yuborilmadi:\n<code>{esc(str(e))}</code>\n"
                     "Videoni qaytadan yuklang.", ikb([("🎬 Kinoni ochish", f"mv:v:{m['id']}")]))
        return
    if viewed:
        await db.run("INSERT INTO views VALUES(?,?,?)", uid, m["id"], now())
        await db.run("UPDATE movies SET views=views+1 WHERE id=?", m["id"])
    if minutes:
        await db.run("INSERT OR REPLACE INTO deletions VALUES(?,?,?)", uid, mid, now() + minutes * 60)


def parts_kb(m: dict, parts: list[dict], page: int = 0) -> InlineKeyboardMarkup:
    size = 40
    pages = (len(parts) + size - 1) // size
    page = min(page, pages - 1)
    btns = [(str(p["number"]), f"pt:{m['id']}:{p['number']}") for p in parts[page * size:(page + 1) * size]]
    nav = []
    if pages > 1:
        nav = [("⬅️", f"pp:{m['id']}:{(page - 1) % pages}"), (f"{page + 1}/{pages}", "noop"),
               ("➡️", f"pp:{m['id']}:{(page + 1) % pages}")]
    return ikb(*chunk(btns, 5), nav)


async def series_menu(bot: Bot, uid: int, m: dict, parts: list[dict]) -> None:
    text = await movie_caption(m, extra=f"\n\n📺 <b>{len(parts)} ta qism.</b> Qismni tanlang:")
    kb = parts_kb(m, parts)
    if m["poster"]:
        try:
            await bot.send_photo(uid, m["poster"], caption=text, reply_markup=kb, protect_content=db.on("protect"))
            return
        except TelegramBadRequest:
            pass
    await bot.send_message(uid, text, reply_markup=kb)


# ======================= KINO QO'SHISH =======================
async def patient(call):
    """Telegram «sekinroq» desa, kutib qayta yuboradi (kanalga daqiqasiga ~20 ta xabar mumkin)."""
    for _ in range(4):
        try:
            return await call()
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
    return await call()


async def add_part(bot: Bot, m: dict, media: dict, number: int) -> str:
    """Qismni bazaga yozadi va baza kanalga nusxalaydi. Ogohlantirish matnini qaytaradi."""
    base_chat = base_msg = None
    warn = ""
    if db.get("base_channel"):
        try:
            send = bot.send_video if media["kind"] == "video" else bot.send_document
            msg = await patient(lambda: send(int(db.get("base_channel")), media["file_id"],
                                             caption=f"#{m['code']} | {esc(m['title'])} | {number}-qism"))
            base_chat, base_msg = msg.chat.id, msg.message_id
        except TelegramAPIError as e:
            warn = f"\n\n⚠️ Baza kanalga nusxalanmadi: {esc(str(e))}"
    await db.run("INSERT INTO parts(movie_id,number,file_id,file_uid,kind,base_chat,base_msg,src_msg) "
                 "VALUES(?,?,?,?,?,?,?,?)", m["id"], number, media["file_id"], media["uid"], media["kind"],
                 base_chat, base_msg, media["src"])
    return warn


async def post_movie(bot: Bot, m: dict) -> str | None:
    """Kinoni e'lon kanaliga joylaydi. Xato bo'lsa matnini qaytaradi."""
    if not db.get("post_channel"):
        return "E'lon kanali ulanmagan. ⚙️ Sozlamalar → 📣 E'lon kanali."
    chat = int(db.get("post_channel"))
    count = await db.val("SELECT COUNT(*) FROM parts WHERE movie_id=?", m["id"])
    text = await movie_caption(m, extra=f"\n\n📺 {count} ta qism" if count > 1 else "")
    kb = ikb([("▶️ Tomosha qilish", await bot_link(bot, m["code"]))])
    try:
        if m["poster"]:
            await patient(lambda: bot.send_photo(chat, m["poster"], caption=text, reply_markup=kb))
        else:
            await patient(lambda: bot.send_message(chat, text, reply_markup=kb))
    except TelegramAPIError as e:
        return str(e)
    return None


# ======================= OMMAVIY XABAR =======================
AUDIENCE = {
    "all": ("Hammaga", "blocked=0 AND banned=0"),
    "active": ("Oxirgi 30 kunda faollarga", "blocked=0 AND banned=0 AND last_active>strftime('%s','now')-2592000"),
}


class Broadcaster:
    """Bitta ommaviy xabarni fonda yuboradi; bot qayta ishga tushsa davom ettiradi."""

    def __init__(self) -> None:
        self.task: asyncio.Task | None = None

    @property
    def busy(self) -> bool:
        return bool(self.task and not self.task.done())

    def start(self, bot: Bot, bid: int) -> None:
        self.task = asyncio.create_task(self._run(bot, bid))

    async def resume(self, bot: Bot) -> None:
        row = await db.one("SELECT id FROM broadcasts WHERE status='running' ORDER BY id DESC LIMIT 1")
        if row:
            self.start(bot, row["id"])

    async def _one(self, bot: Bot, b: dict, uid: int) -> str:
        markup = InlineKeyboardMarkup.model_validate_json(b["markup"]) if b["markup"] else None
        for _ in range(5):
            try:
                if b["mode"] == "forward":
                    await bot.forward_message(uid, b["from_chat"], b["message_id"])
                else:
                    await bot.copy_message(uid, b["from_chat"], b["message_id"], reply_markup=markup)
                return "sent"
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
            except TelegramForbiddenError:
                await db.run("UPDATE users SET blocked=1 WHERE user_id=?", uid)
                return "blocked"
            except TelegramBadRequest as e:
                err = str(e).lower()
                if "chat not found" in err or "deactivated" in err:
                    await db.run("UPDATE users SET blocked=1 WHERE user_id=?", uid)
                    return "blocked"
                return "gone" if "message to" in err and "not found" in err else "failed"
            except TelegramAPIError:
                await asyncio.sleep(1)
        return "failed"

    @staticmethod
    def report(b: dict, title: str) -> str:
        done = b["sent"] + b["blocked"] + b["failed"]
        pct = min(100, done * 100 // max(1, b["total"]))
        return (f"{title}\n\n{'▰' * (pct // 10)}{'▱' * (10 - pct // 10)} {pct}%\n"
                f"👥 Jami: {num(b['total'])}\n✅ Yuborildi: {num(b['sent'])}\n"
                f"🚫 Botni bloklagan: {num(b['blocked'])}\n❌ Xato: {num(b['failed'])}")

    async def _progress(self, bot: Bot, b: dict, title: str, kb=None) -> None:
        try:
            await bot.edit_message_text(self.report(b, title), chat_id=b["admin_id"],
                                        message_id=b["progress_msg"], reply_markup=kb)
        except TelegramAPIError:
            pass

    async def _run(self, bot: Bot, bid: int) -> None:
        stop_kb = ikb([("⏹ To'xtatish", f"bc:stop:{bid}")])
        last = 0.0
        status = "done"
        while True:
            b = await db.one("SELECT * FROM broadcasts WHERE id=?", bid)
            if b["status"] != "running":
                status = "stopped"
                break
            ids = await db.all(f"SELECT user_id FROM users WHERE user_id>? AND {AUDIENCE[b['audience']][1]} "
                               "ORDER BY user_id LIMIT 25", b["cursor"])
            if not ids:
                break
            t0 = time.monotonic()
            res = await asyncio.gather(*(self._one(bot, b, r["user_id"]) for r in ids))
            await db.run("UPDATE broadcasts SET cursor=?, sent=sent+?, blocked=blocked+?, failed=failed+? WHERE id=?",
                         ids[-1]["user_id"], res.count("sent"), res.count("blocked"),
                         res.count("failed") + res.count("gone"), bid)
            if res.count("gone") == len(res):
                status = "gone"
                break
            if time.monotonic() - last > 4:
                last = time.monotonic()
                await self._progress(bot, await db.one("SELECT * FROM broadcasts WHERE id=?", bid),
                                     "📤 <b>Xabar yuborilmoqda...</b>", stop_kb)
            await asyncio.sleep(max(0.0, 1.05 - (time.monotonic() - t0)))   # ~25 ta/soniya
        await db.run("UPDATE broadcasts SET status=? WHERE id=?", status, bid)
        b = await db.one("SELECT * FROM broadcasts WHERE id=?", bid)
        title = {"done": "✅ <b>Xabar yuborish tugadi</b>", "stopped": "⏹ <b>To'xtatildi</b>",
                 "gone": "❌ <b>Asl xabar o'chirilgan, yuborish to'xtadi</b>"}[status]
        await self._progress(bot, b, title)


broadcaster = Broadcaster()


# ======================= FON VAZIFALARI =======================
async def expire_channels(bot: Bot) -> None:
    """Muddati tugagan kanallarni majburiy obunadan oladi va hisobot yuboradi."""
    for c in await db.all("SELECT * FROM channels WHERE active=1 AND expires_at>0 AND expires_at<=?", now()):
        await db.run("UPDATE channels SET active=0 WHERE id=?", c["id"])
        n = await db.val("SELECT COUNT(*) FROM channel_users WHERE channel_id=? AND joined=1", c["id"])
        await notify(bot, "channels", f"⏰ <b>{esc(c['title'])}</b> muddati tugadi va majburiy obunadan olindi.\n"
                     f"👥 Bot orqali qo'shilgan: <b>{num(n)}</b>", ikb([("📢 Kanalni ochish", f"ch:v:{c['id']}")]))


async def deletion_worker(bot: Bot) -> None:
    while True:
        try:
            await expire_channels(bot)
            for d in await db.all("SELECT * FROM deletions WHERE delete_at<=? LIMIT 100", now()):
                try:
                    await bot.delete_message(d["chat_id"], d["message_id"])
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after)
                    continue
                except (TelegramBadRequest, TelegramForbiddenError):
                    pass
                await db.run("DELETE FROM deletions WHERE chat_id=? AND message_id=?", d["chat_id"], d["message_id"])
                await asyncio.sleep(0.04)
        except Exception:
            log.exception("Avto-o'chirish xatosi")
        await asyncio.sleep(10)


async def send_backup(bot: Bot, to: list[int]) -> None:
    path = DATA_DIR / "backup.db"
    path.unlink(missing_ok=True)
    await db.run("VACUUM INTO ?", str(path))
    name = f"kinobot_{datetime.now(TZ):%Y-%m-%d_%H-%M}.db"
    for uid in to:
        try:
            await bot.send_document(uid, FSInputFile(path, filename=name),
                                    caption="💾 Baza nusxasi. Bu faylni hech kimga bermang.", protect_content=False)
        except TelegramAPIError as e:
            log.warning("Zaxira yuborilmadi: %s", e)
    path.unlink(missing_ok=True)


async def backup_worker(bot: Bot) -> None:
    while True:
        try:
            await db.run("DELETE FROM misses WHERE ts<?", now() - 30 * 86400)
            today = f"{datetime.now(TZ):%Y-%m-%d}"
            if db.on("autobackup") and db.get("last_backup") != today:
                if db.get("last_backup"):
                    await send_backup(bot, list(OWNER_IDS))
                await db.set("last_backup", today)
        except Exception:
            log.exception("Zaxira xatosi")
        await asyncio.sleep(1800)


async def users_csv() -> BufferedInputFile:
    import csv
    import io
    from ui import fdate
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["ID", "Ism", "Username", "Qo'shilgan", "Oxirgi faollik", "Bloklagan", "Ban"])
    for u in await db.all("SELECT * FROM users ORDER BY joined_at"):
        name = u["full_name"] or ""
        if name[:1] in "=+-@":      # Excel formulasi sifatida ochilmasin
            name = "'" + name
        w.writerow([u["user_id"], name, u["username"] or "", fdate(u["joined_at"], True),
                    fdate(u["last_active"], True), u["blocked"], u["banned"]])
    return BufferedInputFile(buf.getvalue().encode("utf-8-sig"), "foydalanuvchilar.csv")
