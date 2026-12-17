"""Tugmalar, matnlar va kichik yordamchilar."""
import html
import re
from datetime import datetime

from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Filter
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery, ChatAdministratorRights, InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, KeyboardButtonRequestChat, KeyboardButtonRequestUsers, Message,
    ReplyKeyboardMarkup, ReplyKeyboardRemove,
)

from config import TZ
from db import db

PAGE = 8
esc = html.escape


# ---------- holatlar ----------
class S(StatesGroup):
    contact = State()          # foydalanuvchi -> admin
    # kino qo'shish
    m_video = State()
    m_title = State()
    m_code = State()
    m_genres = State()
    m_desc = State()
    m_poster = State()
    m_quick = State()
    m_parts = State()
    m_edit = State()
    m_replace = State()
    m_find = State()
    m_delete = State()
    g_add = State()
    # kanallar
    c_pick = State()
    c_link = State()
    c_limit = State()
    c_expire = State()
    src_name = State()
    # boshqalar
    a_pick = State()
    b_message = State()
    b_buttons = State()
    b_confirm = State()
    u_find = State()
    u_write = State()
    s_value = State()
    s_channel = State()
    pe_one = State()
    pe_pack = State()


class Perm(Filter):
    """Adminning shu bo'limga ruxsati borligini tekshiradi."""

    def __init__(self, perm: str | None = None) -> None:
        self.perm = perm

    async def __call__(self, event) -> bool:
        uid = event.from_user.id if event.from_user else 0
        return db.is_admin(uid) if self.perm is None else self.perm in db.perms(uid)


# ---------- klaviaturalar ----------
def ikb(*rows) -> InlineKeyboardMarkup:
    """ikb([("Matn", "callback yoki https://..."), ...], ...)"""
    out = []
    for row in rows:
        if not row:
            continue
        out.append([
            InlineKeyboardButton(text=t, url=d) if re.match(r"(https?|tg)://", d)
            else InlineKeyboardButton(text=t, callback_data=d) for t, d in row
        ])
    return InlineKeyboardMarkup(inline_keyboard=out)


def chunk(items: list, n: int) -> list[list]:
    return [items[i:i + n] for i in range(0, len(items), n)]


def pager(prefix: str, page: int, total: int, size: int = PAGE) -> list:
    pages = max(1, (total + size - 1) // size)
    if pages == 1:
        return []
    return [("⬅️", f"{prefix}{(page - 1) % pages}"), (f"{page + 1}/{pages}", "noop"),
            ("➡️", f"{prefix}{(page + 1) % pages}")]


B_ADMIN, B_CANCEL = "🛠 Admin panel", "❌ Bekor qilish"


def main_menu(uid: int) -> ReplyKeyboardMarkup | ReplyKeyboardRemove:
    """Oddiy foydalanuvchida pastki tugmalar yo'q, adminda faqat panel tugmasi."""
    if not db.is_admin(uid):
        return ReplyKeyboardRemove()
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=B_ADMIN)]], resize_keyboard=True,
                               input_field_placeholder="Kino kodi...")


def _rights(**on) -> ChatAdministratorRights:
    # Majburiy maydonlar aiogram versiyasiga qarab o'zgaradi, shuning uchun modeldan olinadi
    base = {k: False for k, f in ChatAdministratorRights.model_fields.items() if f.is_required()}
    return ChatAdministratorRights(**{**base, **on})


def chat_picker(groups: bool = True, posting: bool = False) -> ReplyKeyboardMarkup:
    """Telegramning o'z kanal tanlash oynasi: botni avtomatik admin ham qiladi."""
    extra = {"can_post_messages": True} if posting else {}
    ch = _rights(can_manage_chat=True, can_invite_users=True, **extra)
    rows = [[KeyboardButton(text="📢 Kanal tanlash", request_chat=KeyboardButtonRequestChat(
        request_id=1, chat_is_channel=True, request_title=True, request_username=True,
        user_administrator_rights=_rights(can_manage_chat=True, can_invite_users=True,
                                          can_promote_members=True, **extra),
        bot_administrator_rights=ch))]]
    if groups:
        rows.append([KeyboardButton(text="👥 Guruh tanlash", request_chat=KeyboardButtonRequestChat(
            request_id=2, chat_is_channel=False, request_title=True, request_username=True,
            user_administrator_rights=_rights(can_manage_chat=True, can_invite_users=True,
                                              can_promote_members=True),
            bot_administrator_rights=_rights(can_manage_chat=True, can_invite_users=True)))])
    rows.append([KeyboardButton(text=B_CANCEL)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def user_picker() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[
        [KeyboardButton(text="👤 Odam tanlash", request_users=KeyboardButtonRequestUsers(
            request_id=3, user_is_bot=False, max_quantity=1, request_name=True, request_username=True))],
        [KeyboardButton(text=B_CANCEL)]])


CANCEL = ikb([(B_CANCEL, "cancel")])


def admin_menu(uid: int) -> InlineKeyboardMarkup:
    p = db.perms(uid)
    btn = []
    if "movies" in p:
        btn += [("➕ Kino qo'shish", "mv:add"), ("🗑 Kino o'chirish", "mv:del"),
                ("⚡️ Tez qo'shish", "mv:quick"), ("🎬 Kinolar ro'yxati", "mv:list:0"),
                ("🔎 Kino topish", "mv:find"), ("🎭 Janrlar", "gn:list"),
                ("❓ Topilmagan kodlar", "ms:list:0")]
    if "stats" in p:
        btn.append(("📊 Statistika", "sx:main"))
    if "channels" in p:
        btn += [("📢 Majburiy obuna", "ch:list"), ("🔗 Reklama havolalari", "src:list:0")]
    if "broadcast" in p:
        btn.append(("✉️ Xabar yuborish", "bc:new"))
    if "users" in p:
        btn.append(("👥 Foydalanuvchilar", "us:main"))
    if "admins" in p:
        btn.append(("👮 Adminlar", "ad:list"))
    if "settings" in p:
        btn.append(("⚙️ Sozlamalar", "st:main"))
    return ikb(*chunk(btn, 2))


PANEL_TEXT = "🛠 <b>Admin panel</b>\n\nKerakli bo'limni tanlang:"
BACK_PANEL = [("⬅️ Admin panel", "panel")]


# ---------- xabar yordamchilari ----------
async def ack(cb: CallbackQuery, text: str | None = None, alert: bool = False) -> None:
    try:
        await cb.answer(text, show_alert=alert)
    except TelegramAPIError:
        pass


async def show(cb: CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    """Shu xabarni yangilaydi; iloji bo'lmasa yangisini yuboradi."""
    await ack(cb)
    if isinstance(cb.message, Message) and cb.message.text:
        try:
            await cb.message.edit_text(text, reply_markup=kb)
            return
        except TelegramBadRequest as e:
            if "not modified" in str(e):
                return
    await cb.bot.send_message(cb.from_user.id, text, reply_markup=kb)


def visible_len(text: str) -> int:
    """Telegram hisoblaydigan uzunlik (teglarsiz, UTF-16 birlikda)."""
    plain = html.unescape(re.sub(r"<[^>]+>", "", text))
    return len(plain.encode("utf-16-le")) // 2


def fdate(ts: int, with_time: bool = False) -> str:
    return datetime.fromtimestamp(ts, TZ).strftime("%d.%m.%Y %H:%M" if with_time else "%d.%m.%Y")


def num(n: int | None) -> str:
    return f"{n or 0:,}".replace(",", " ")


def media_of(m: Message) -> dict | None:
    """Xabardagi videoni (yoki video faylni) ajratib oladi."""
    if m.video:
        f, kind = m.video, "video"
    elif m.document and ((m.document.mime_type or "").startswith("video/") or re.search(
            r"\.(mp4|mkv|avi|mov|m4v|webm|ts)$", m.document.file_name or "", re.I)):
        f, kind = m.document, "document"
    else:
        return None
    return {"file_id": f.file_id, "uid": f.file_unique_id, "kind": kind,
            "name": f.file_name or "", "src": m.message_id}


CODE_RE = re.compile(r"[a-z0-9_-]{1,32}")
AD_RE = re.compile(r"ad_(\d{1,9})(?:-([a-z0-9_-]{1,32}))?")     # reklama havolasi: ad_5 yoki ad_5-125
CAPTION_CODE = re.compile(r"(?:kod|code|код)[iи]?\s*[:\-–#]*\s*#?([a-z0-9_]{1,32})\b", re.I)


def title_from(media: dict, caption: str | None) -> str:
    """Izohning birinchi qatoridan yoki fayl nomidan kino nomini taxmin qiladi."""
    for line in (caption or "").splitlines():
        line = CAPTION_CODE.sub("", line).strip(" \t|-–:#")
        if re.search(r"\w", line):
            return line[:150]
    name = re.sub(r"\.\w{2,4}$", "", media["name"])
    return re.sub(r"[._]+", " ", name).strip()[:150]
