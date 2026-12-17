"""Premium (custom) emoji: oddiy emojilarni chiqayotgan xabar va tugmalarda premium nusxasiga almashtiradi.

Telegram qoidasi: shaxsiy chat va guruhlarda ishlashi uchun bot egasida (BotFather'da botni ochgan akkauntda)
Telegram Premium bo'lishi kerak. Kanal postlarida bunga ruxsat yo'q, shuning uchun u yerda oddiy emoji qoladi.
"""
import json
import logging
import re

from aiogram import Bot
from aiogram.client.default import Default
from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup

from config import OWNER_IDS
from db import db

log = logging.getLogger("kinobot")

USER_EMOJI = "👋 🎬 🔢 🎭 👁 📤 📺 ⏳ 😕 😔 🔔 ✅ ❌ 📢 🔒 📨 🔗 ⬅️ ➡️ ▶️ ℹ️ 📬 ↩️ ✍️ 🛠 🙂".split()
ADMIN_EMOJI = ("🗑 ➕ 👥 ❗️ 📣 🚫 👤 ⚠️ ⏰ 🟢 ⚪️ 🖼 🔎 👮 ✏️ ✉️ 📝 📅 🏁 🆔 ⚙️ 🧹 🗄 🔄 📵 📊 💾 ⚡️ 🤖 📎 📈 "
               "👆 🎥 🆕 ❓ ⏹ ⏭ 🔥 📥 👑 🏆 🎉 💎").split()
ALL_EMOJI = USER_EMOJI + ADMIN_EMOJI


def key(emoji: str) -> str:
    """Bir emojining ikki xil yozilishini (\\uFE0F bilan va usiz) bitta deb hisoblaydi."""
    return emoji.replace("\ufe0f", "")


_cache: tuple[str, dict[str, str], re.Pattern | None] = ("{}", {}, None)


def _load() -> tuple[dict[str, str], re.Pattern | None]:
    global _cache
    raw = db.get("premium_map") or "{}"
    if raw != _cache[0]:
        m = json.loads(raw)
        # Murakkab emojilarning (👨‍🎤 kabi) bir bo'lagini almashtirib yubormaslik uchun chegaralar bor
        rx = re.compile("(?<!\u200d)(?:" + "|".join(map(re.escape, m)) + ")\ufe0f?(?![\u200d\U0001F3FB-\U0001F3FF])") if m else None
        _cache = (raw, m, rx)
    return _cache[1], _cache[2]


def mapping() -> dict[str, str]:
    return dict(_load()[0])


async def save(m: dict[str, str]) -> None:
    await db.set("premium_map", json.dumps(m, ensure_ascii=False))


def convert_html(text: str) -> str:
    """HTML matndagi emojilarni <tg-emoji> ga o'raydi. code/pre va tayyor tg-emoji ichiga tegmaydi."""
    m, rx = _load()
    if not rx or not rx.search(text):
        return text
    out, closed = [], 0
    for tok in re.split(r"(<[^>]+>)", text):
        if tok.startswith("<") and tok.endswith(">"):
            if re.match(r"<(code|pre|tg-emoji)\b", tok):
                closed += 1
            elif re.match(r"</(code|pre|tg-emoji)>", tok):
                closed -= 1
        elif not closed:
            tok = rx.sub(lambda x: f'<tg-emoji emoji-id="{m[key(x[0])]}">{x[0]}</tg-emoji>', tok)
        out.append(tok)
    return "".join(out)


def strip_icon(text: str) -> str:
    """Tugma boshidagi emojisiz matn (premium belgi alohida yuborilganda shunday ko'rinadi)."""
    return text.split(" ", 1)[1] if " " in text and key(text.split(" ", 1)[0]) in map(key, ALL_EMOJI) else text


def _button(b):
    m, _ = _load()
    head, _, rest = b.text.partition(" ")
    eid = m.get(key(head))
    if not eid or not rest.strip() or b.icon_custom_emoji_id:
        return b
    return b.model_copy(update={"text": rest.strip(), "icon_custom_emoji_id": eid})


def convert_markup(kb):
    if isinstance(kb, InlineKeyboardMarkup):
        return kb.model_copy(update={"inline_keyboard": [[_button(b) for b in r] for r in kb.inline_keyboard]})
    if isinstance(kb, ReplyKeyboardMarkup):
        return kb.model_copy(update={"keyboard": [[_button(b) for b in r] for r in kb.keyboard]})
    return kb


class PremiumEmoji(BaseRequestMiddleware):
    """Telegramga ketayotgan har bir so'rovni o'zgartiradi, shuning uchun qolgan kod oddiy emoji bilan yozilaveradi."""

    async def __call__(self, make_request, bot: Bot, method):
        chat = getattr(method, "chat_id", None)
        if not db.on("premium") or not isinstance(chat, int) or chat < 0 or not _load()[0]:
            return await make_request(bot, method)
        upd = {}
        pm = getattr(method, "parse_mode", None)
        if isinstance(pm, Default) or pm == "HTML":
            for f in ("text", "caption"):
                old = getattr(method, f, None)
                if isinstance(old, str) and (new := convert_html(old)) != old:
                    upd[f] = new
        kb = getattr(method, "reply_markup", None)
        if kb is not None and (new := convert_markup(kb)) != kb:
            upd["reply_markup"] = new
        if not upd:
            return await make_request(bot, method)
        try:
            return await make_request(bot, method.model_copy(update=upd))
        except TelegramBadRequest as e:
            if "not modified" in str(e) or "not found" in str(e):
                raise
            res = await make_request(bot, method)     # oddiy ko'rinishda o'tsa, ayb premium emojida
            await self._disable(bot, e)
            return res

    @staticmethod
    async def _disable(bot: Bot, err: Exception) -> None:
        if not db.on("premium"):
            return
        await db.set("premium", 0)
        log.warning("Premium emoji o'chirildi: %s", err)
        for uid in OWNER_IDS:
            try:
                await bot.send_message(uid, "⚠️ Telegram premium emojini qabul qilmadi, shuning uchun u vaqtincha o'chirildi. "
                                       "Bot oddiy emojilar bilan ishlayapti.\n\nBot egasining Telegram Premium obunasi "
                                       "tugamaganini tekshiring.")
            except TelegramAPIError:
                pass


async def test(bot: Bot, uid: int) -> bool:
    """Bitta premium emoji yuborib, Telegram uni haqiqatan qabul qilganini tekshiradi."""
    m = mapping()
    if not m:
        return False
    e, eid = next(iter(m.items()))
    try:
        msg = await bot.send_message(uid, f'Sinov: <tg-emoji emoji-id="{eid}">{e}</tg-emoji>')
    except TelegramAPIError as err:
        log.warning("Premium emoji sinovi: %s", err)
        return False
    return any(x.type == "custom_emoji" for x in msg.entities or [])
