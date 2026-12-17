"""Admin: premium emojilarni sozlash."""
import re

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import premium
from db import db
from premium import ADMIN_EMOJI, ALL_EMOJI, USER_EMOJI, key
from ui import Perm, S, chunk, ikb, show

router = Router()
router.message.filter(Perm("settings"))
router.callback_query.filter(Perm("settings"))

BACK = [("⬅️ Orqaga", "pe:main")]
NO_PREMIUM = ("❗️ Telegram premium emojini ko'rsatmadi, shuning uchun bot oddiy emojilar bilan qoldi.\n\n"
              "Buning uchun <b>bot egasida</b> (@BotFather'da botni ochgan akkauntda) <b>Telegram Premium</b> bo'lishi kerak. "
              "Premium olgach, shu bo'limda «Yoqish» ni bosing. Tanlagan emojilaringiz saqlanib turadi.")


async def panel(admin_side: bool = False):
    m = premium.mapping()
    items = ADMIN_EMOJI if admin_side else USER_EMOJI
    on = db.on("premium")
    text = (f"💎 <b>Premium emoji</b>\n\nHolati: <b>{'yoqilgan' if on else 'o‘chirilgan'}</b>\nTanlangan: {len(m)} / {len(ALL_EMOJI)}\n\n"
            "Eng osoni: «Paketdan qo'shish» ni bosib, premium emoji paketining havolasini yuboring, bot mosini o'zi topadi.\n"
            "Yoki pastdan emojini bosib, o'rniga premiumini yuboring. ✓ — premiumga almashgan.\n\n"
            f"Hozir: <b>{'admin paneldagi' if admin_side else 'foydalanuvchi ko‘radigan'}</b> emojilar")
    btns = [(e + (" ✓" if key(e) in m else ""), f"pe:e:{ALL_EMOJI.index(e)}") for e in items]
    return text, ikb([("O'chirish" if on else "Yoqish", "pe:toggle"), ("Paketdan qo'shish", "pe:pack")], *chunk(btns, 6),
                     [("Foydalanuvchi emojilari", "pe:main") if admin_side else ("Admin panel emojilari", "pe:adm")],
                     [("Hammasini tozalash", "pe:clear")] if m else [], [("⬅️ Sozlamalar", "st:main")])


@router.callback_query(F.data.in_({"pe:main", "pe:adm"}))
async def pe_main(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show(cb, *await panel(cb.data == "pe:adm"))


async def activate(bot, uid: int) -> bool:
    """Telegram ruxsat berayotganini sinab, keyin yoqadi."""
    ok = await premium.test(bot, uid)
    await db.set("premium", int(ok))
    return ok


@router.callback_query(F.data == "pe:toggle")
async def pe_toggle(cb: CallbackQuery):
    if db.on("premium"):
        await db.set("premium", 0)
    elif not premium.mapping():
        return await show(cb, "Avval kamida bitta premium emoji tanlang.", ikb(BACK))
    elif not await activate(cb.bot, cb.from_user.id):
        return await show(cb, NO_PREMIUM, ikb(BACK))
    await show(cb, *await panel())


async def _saved(m: Message, text: str) -> None:
    """Saqlangandan keyin: hali yoqilmagan bo'lsa, o'zi sinab yoqadi."""
    if not db.on("premium") and not await activate(m.bot, m.from_user.id):
        await m.answer(NO_PREMIUM)
    body, kb = await panel()
    await m.answer(f"✅ {text}\n\n{body}", reply_markup=kb)


def custom_ids(m: Message) -> list[tuple[str, str]]:
    """Xabardagi premium emojilar: [(oddiy ko'rinishi, ID)]"""
    text = m.text or m.caption or ""
    return [(e.extract_from(text), e.custom_emoji_id) for e in m.entities or m.caption_entities or [] if e.type == "custom_emoji"]


# ---------- bittalab ----------
@router.callback_query(F.data.startswith("pe:e:"))
async def pe_one(cb: CallbackQuery, state: FSMContext):
    e = ALL_EMOJI[int(cb.data.split(":")[2])]
    await state.clear()
    await state.set_state(S.pe_one)
    await state.update_data(emoji=e)
    has = key(e) in premium.mapping()
    await show(cb, f"{e} o'rniga chiqadigan <b>premium emojini</b> yuboring.",
               ikb([("Oddiysiga qaytarish", f"pe:d:{ALL_EMOJI.index(e)}")] if has else [], BACK))


@router.callback_query(F.data.startswith("pe:d:"))
async def pe_del(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    m = premium.mapping()
    m.pop(key(ALL_EMOJI[int(cb.data.split(":")[2])]), None)
    await premium.save(m)
    await show(cb, *await panel())


@router.message(S.pe_one)
async def pe_one_save(m: Message, state: FSMContext):
    ids = custom_ids(m)
    if not ids:
        return await m.answer("❗️ Bu oddiy emoji. Premium emoji yuboring.\n\nAkkauntingizda Premium bo'lmasa, emojilar paneli ularni "
                              "yubortirmaydi, bunda «Paketdan qo'shish» dan foydalaning.",
                              reply_markup=ikb([("Paketdan qo'shish", "pe:pack")], BACK))
    e = (await state.get_data())["emoji"]
    await state.clear()
    await premium.save({**premium.mapping(), key(e): ids[0][1]})
    await _saved(m, f"{e} almashtirildi.")


# ---------- paketdan ----------
@router.callback_query(F.data == "pe:pack")
async def pe_pack(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.pe_pack)
    await show(cb, "Premium emoji paketi havolasini yuboring:\n<code>https://t.me/addemoji/PaketNomi</code>\n\n"
               "<i>Havolani olish: Telegramda premium emojini bosing → paket ochiladi → ⋮ → «Ulashish» yoki «Havolani nusxalash».</i>\n\n"
               "Bir xabarda bir nechta premium emoji yuborsangiz ham bo'ladi. Oldin tanlangan emojilar o'zgarmaydi, "
               "faqat bo'sh joylar to'ldiriladi.", ikb(BACK))


@router.message(S.pe_pack)
async def pe_pack_save(m: Message, state: FSMContext):
    found = custom_ids(m)
    if x := re.search(r"addemoji/(\w{1,64})", m.text or ""):
        try:
            pack = await m.bot.get_sticker_set(x[1])
        except TelegramAPIError:
            return await m.answer("❗️ Bunday paket topilmadi. Havolani tekshirib, qaytadan yuboring.", reply_markup=ikb(BACK))
        found = [(s.emoji or "", s.custom_emoji_id) for s in pack.stickers if s.custom_emoji_id]
    if not found:
        return await m.answer("❗️ Paket havolasini (<code>t.me/addemoji/...</code>) yoki premium emojilarni yuboring.", reply_markup=ikb(BACK))
    known, cur, added = set(map(key, ALL_EMOJI)), premium.mapping(), 0
    for e, eid in found:
        if key(e) in known and key(e) not in cur:
            cur[key(e)] = eid
            added += 1
    if not added:
        return await m.answer("😕 Bu paketda botga mos yangi emoji topilmadi. Boshqa paket yuboring.", reply_markup=ikb(BACK))
    await state.clear()
    await premium.save(cur)
    await _saved(m, f"{added} ta premium emoji qo'shildi.")


@router.callback_query(F.data == "pe:clear")
async def pe_clear(cb: CallbackQuery):
    await show(cb, "Hamma premium emojilar o'chirilib, oddiylariga qaytarilsinmi?", ikb([("Ha", "pe:clearok"), ("Yo'q", "pe:main")]))


@router.callback_query(F.data == "pe:clearok")
async def pe_clear_ok(cb: CallbackQuery):
    await premium.save({})
    await db.set("premium", 0)
    await show(cb, *await panel())
