"""Admin: kino va serial qo'shish, tahrirlash, o'chirish, janrlar."""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import ui
from db import db, norm, now
from services import add_lock, add_part, bot_link, deliver, post_movie
from ui import BACK_PANEL, CANCEL, PAGE, Perm, S, ack, chunk, esc, ikb, media_of, num, pager, show

router = Router()
router.message.filter(Perm("movies"))
router.callback_query.filter(Perm("movies"))

NEED_VIDEO = "🎥 Video yoki video fayl (mp4, mkv...) yuboring."


async def card(mid: int):
    """Bitta kinoning boshqaruv oynasi."""
    m = await db.movie(mid)
    if not m:
        return "Bu kino o'chirilgan.", ikb(BACK_PANEL)
    parts = await db.val("SELECT COUNT(*) FROM parts WHERE movie_id=?", mid)
    genres = ", ".join(g["name"] for g in await db.genres_of(mid)) or "—"
    text = (f"🎬 <b>{esc(m['title'])}</b>\n\n🔢 Kod: <code>{m['code']}</code>\n📺 Qismlar: {parts}\n🎭 Janr: {esc(genres)}\n"
            f"👁 Ko'rishlar: {num(m['views'])}\n"
            f"🖼 Poster: {'bor' if m['poster'] else 'yo‘q'}\n"
            f"📅 Qo'shilgan: {ui.fdate(m['created_at'])}"
            + (f"\n\n{esc(m['description'])}" if m["description"] else ""))
    kb = ikb([("✏️ Nomi", f"mv:e:title:{mid}"), ("🔢 Kodi", f"mv:e:code:{mid}")],
             [("📝 Tavsif", f"mv:e:desc:{mid}"), ("🖼 Poster", f"mv:e:poster:{mid}")],
             [("🎭 Janrlar", f"mv:g:{mid}")],
             [("➕ Qism qo'shish", f"mv:pa:{mid}"), ("📺 Qismlar / video", f"mv:pl:{mid}:0")],
             [("👁 Ko'rish", f"mv:see:{mid}"), ("📣 Kanalga joylash", f"mv:post:{mid}")],
             [("🗑 O'chirish", f"mv:rm:{mid}")],
             [("🎬 Ro'yxat", "mv:list:0"), *BACK_PANEL])
    return text, kb


async def _send_card(m: Message, mid: int, prefix: str = "") -> None:
    text, kb = await card(mid)
    await m.answer(prefix + text, reply_markup=kb)


# ======================= YANGI KINO (bosqichma-bosqich) =======================
@router.callback_query(F.data == "mv:add")
async def add_start(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.m_video)
    await show(cb, "➕ <b>Yangi kino</b> (1/6)\n\n🎥 Kino videosini yuboring yoki boshqa joydan forward qiling.\n\n"
               "<i>Serial bo'lsa, birinchi qismini yuboring — qolganini oxirida qo'shasiz.</i>", CANCEL)


@router.message(S.m_video)
async def add_video(m: Message, state: FSMContext):
    media = media_of(m)
    if not media:
        return await m.answer(NEED_VIDEO, reply_markup=CANCEL)
    title = ui.title_from(media, m.caption)
    await state.update_data(media=media, guess=title)
    await state.set_state(S.m_title)
    dup = await db.one("SELECT m.code, m.title FROM parts p JOIN movies m ON m.id=p.movie_id WHERE p.file_uid=?", media["uid"])
    warn = f"⚠️ Bu video bazada bor: <b>#{dup['code']} {esc(dup['title'])}</b>\n\n" if dup else ""
    kb = ikb([(f"✅ {title[:50]}", "mv:usetitle")] if title else [], [(ui.B_CANCEL, "cancel")])
    await m.answer(f"{warn}✏️ (2/6) Kino <b>nomini</b> yozing" + (" yoki taklifni tanlang:" if title else ":"), reply_markup=kb)


async def _ask_code(m: Message, state: FSMContext, title: str) -> None:
    await state.update_data(title=title)
    await state.set_state(S.m_code)
    code = await db.next_code()
    await m.answer("🔢 (3/6) Kino <b>kodini</b> yozing yoki avtomatik kodni tanlang:",
                   reply_markup=ikb([(f"🔢 Avtomatik: {code}", "mv:autocode")], [(ui.B_CANCEL, "cancel")]))


@router.callback_query(F.data == "mv:usetitle", S.m_title)
async def use_title(cb: CallbackQuery, state: FSMContext):
    await ack(cb)
    await _ask_code(cb.message, state, (await state.get_data())["guess"])


@router.message(S.m_title)
async def add_title(m: Message, state: FSMContext):
    if not m.text:
        return await m.answer("✏️ Kino nomini matn qilib yozing.", reply_markup=CANCEL)
    await _ask_code(m, state, " ".join(m.text.split())[:150])


async def check_code(raw: str | None, own_id: int = 0) -> tuple[str, str]:
    """(kod, xato)"""
    code = (raw or "").strip().lstrip("#").lower()
    if not ui.CODE_RE.fullmatch(code):
        return "", "Kod 1–32 ta lotin harfi, raqam, _ yoki - dan iborat bo'lsin."
    if ui.AD_RE.fullmatch(code):
        return "", "Bunday kod reklama havolalari uchun band. Boshqasini yozing."
    busy = await db.by_code(code)
    if busy and busy["id"] != own_id:
        return "", f"Bu kod band: <b>{esc(busy['title'])}</b>. Boshqasini yozing."
    return code, ""


async def _genre_kb(chosen: list[int], prefix: str, done: str):
    rows = await db.all("SELECT * FROM genres ORDER BY name")
    return ikb(*chunk([(("✅ " if g["id"] in chosen else "") + g["name"], f"{prefix}{g['id']}") for g in rows], 3),
               [("➡️ Davom etish", done)])


async def _ask_genres(m: Message, state: FSMContext, code: str) -> None:
    await state.update_data(code=code, genres=[])
    await state.set_state(S.m_genres)
    await m.answer(f"Kod: <code>{code}</code>\n\n🎭 (4/6) Janrlarni belgilang:", reply_markup=await _genre_kb([], "mv:ng:", "mv:ngok"))


@router.callback_query(F.data == "mv:autocode", S.m_code)
async def auto_code(cb: CallbackQuery, state: FSMContext):
    await ack(cb)
    await _ask_genres(cb.message, state, await db.next_code())


@router.message(S.m_code)
async def add_code(m: Message, state: FSMContext):
    code, err = await check_code(m.text)
    if err:
        return await m.answer("❗️ " + err, reply_markup=CANCEL)
    await _ask_genres(m, state, code)


@router.callback_query(F.data.startswith("mv:ng:"), S.m_genres)
async def toggle_new_genre(cb: CallbackQuery, state: FSMContext):
    gid = int(cb.data.split(":")[2])
    chosen = (await state.get_data())["genres"]
    chosen = [g for g in chosen if g != gid] if gid in chosen else [*chosen, gid]
    await state.update_data(genres=chosen)
    await ack(cb)
    await cb.message.edit_reply_markup(reply_markup=await _genre_kb(chosen, "mv:ng:", "mv:ngok"))


SKIP = ikb([("⏭ O'tkazib yuborish", "mv:skip")], [(ui.B_CANCEL, "cancel")])


@router.callback_query(F.data == "mv:ngok", S.m_genres)
async def genres_done(cb: CallbackQuery, state: FSMContext):
    await state.set_state(S.m_desc)
    await show(cb, "📝 (5/6) Tavsif yozing: yili, davlati, tili, sifati, qisqacha mazmuni (600 belgigacha).", SKIP)


@router.message(S.m_desc)
async def add_desc(m: Message, state: FSMContext):
    if not m.text:
        return await m.answer("📝 Tavsifni matn qilib yozing.", reply_markup=SKIP)
    await state.update_data(desc=m.text.strip()[:600])
    await _ask_poster(m, state)


async def _ask_poster(m: Message, state: FSMContext) -> None:
    await state.set_state(S.m_poster)
    await m.answer("🖼 (6/6) Poster (rasm) yuboring. U kanalga e'lon joylashda ishlatiladi.", reply_markup=SKIP)


@router.callback_query(F.data == "mv:skip", S.m_desc)
async def skip_desc(cb: CallbackQuery, state: FSMContext):
    await ack(cb)
    await _ask_poster(cb.message, state)


@router.callback_query(F.data == "mv:skip", S.m_poster)
async def skip_poster(cb: CallbackQuery, state: FSMContext):
    await ack(cb)
    await _finish(cb.message, state, None, cb.from_user.id)


@router.message(S.m_poster)
async def add_poster(m: Message, state: FSMContext):
    if not m.photo:
        return await m.answer("🖼 Rasm yuboring (fayl emas, oddiy rasm).", reply_markup=SKIP)
    await _finish(m, state, m.photo[-1].file_id, m.from_user.id)


async def create_movie(bot, admin: int, media: dict, title: str, code: str, desc="", poster=None, genres=()) -> tuple[dict, str]:
    """Faqat add_lock ichida chaqiriladi."""
    cur = await db.run("INSERT INTO movies(code,title,title_norm,description,poster,added_by,created_at) "
                       "VALUES(?,?,?,?,?,?,?)", code, title, norm(title), desc, poster, admin, now())
    m = await db.movie(cur.lastrowid)
    for g in genres:
        await db.run("INSERT OR IGNORE INTO movie_genres SELECT ?, id FROM genres WHERE id=?", m["id"], g)
    warn = await add_part(bot, m, media, 1)
    if db.on("autopost") and db.get("post_channel"):
        err = await post_movie(bot, m)
        if err:
            warn += f"\n\n⚠️ Kanalga joylanmadi: {esc(err)}"
    return m, warn


async def _finish(m: Message, state: FSMContext, poster: str | None, admin: int) -> None:
    async with add_lock:
        if await state.get_state() != S.m_poster.state:    # tugma ikki marta bosilgan
            return
        d = await state.get_data()
        await state.clear()
        code = d["code"]
        if await db.by_code(code):                         # orada boshqa admin band qilgan
            code = await db.next_code()
        movie, warn = await create_movie(m.bot, admin, d["media"], d["title"], code, d.get("desc", ""), poster, d["genres"])
    await m.answer(f"✅ <b>{esc(movie['title'])}</b> saqlandi!\n\n🔢 Kod: <code>{code}</code>\n"
                   f"🔗 {await bot_link(m.bot, code)}{warn}",
                   reply_markup=ikb([("➕ Yana qism (serial)", f"mv:pa:{movie['id']}"), ("📣 Kanalga joylash", f"mv:post:{movie['id']}")],
                                    [("🎬 Ochish", f"mv:v:{movie['id']}"), ("➕ Yana kino", "mv:add")], BACK_PANEL))


# ======================= TEZ QO'SHISH =======================
@router.callback_query(F.data == "mv:quick")
async def quick_start(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.m_quick)
    await show(cb, "⚡️ <b>Tez qo'shish</b>\n\nKinolarni ketma-ket yuboring yoki bir nechtasini birdan forward qiling — "
               "har biri alohida kino bo'lib saqlanadi.\n\n• Nomi izohning birinchi qatoridan olinadi\n"
               "• Izohda <code>kod: 123</code> bo'lsa, shu kod, bo'lmasa avtomatik kod beriladi",
               ikb([("✅ Tugatish", "panel")]))


@router.message(S.m_quick)
async def quick_add(m: Message):
    media = media_of(m)
    if not media:
        return await m.answer(NEED_VIDEO, reply_markup=ikb([("✅ Tugatish", "panel")]))
    async with add_lock:
        dup = await db.one("SELECT m.code, m.title FROM parts p JOIN movies m ON m.id=p.movie_id WHERE p.file_uid=?", media["uid"])
        if dup:
            return await m.reply(f"↩️ Bu video bor: <code>{dup['code']}</code> — {esc(dup['title'])}")
        found = ui.CAPTION_CODE.search(m.caption or "")
        code = found.group(1).lower() if found else ""
        if not code or ui.AD_RE.fullmatch(code) or await db.by_code(code):
            code = await db.next_code()
        title = ui.title_from(media, m.caption) or f"Kino {code}"
        movie, warn = await create_movie(m.bot, m.from_user.id, media, title, code)
    await m.reply(f"✅ <code>{code}</code> — {esc(title)}{warn}",
                  reply_markup=ikb([("✏️ Tahrirlash", f"mv:v:{movie['id']}"), ("✅ Tugatish", "panel")]))


# ======================= SERIAL QISMLARI =======================
@router.callback_query(F.data.startswith("mv:pa:"))
async def parts_add_start(cb: CallbackQuery, state: FSMContext):
    mid = int(cb.data.split(":")[2])
    m = await db.movie(mid)
    if not m:
        return await ack(cb, "Kino topilmadi.", True)
    last = await db.val("SELECT MAX(number) FROM parts WHERE movie_id=?", mid) or 0
    await state.clear()
    await state.set_state(S.m_parts)
    await state.update_data(mid=mid, base=last)
    await ack(cb)
    await cb.message.answer(f"📺 <b>{esc(m['title'])}</b>\n\n{last + 1}-qismdan boshlab videolarni <b>tartib bilan</b> yuboring "
                            "(bir nechtasini birdan ham mumkin). Tugagach «✅ Tayyor» ni bosing.",
                            reply_markup=ikb([("✅ Tayyor", "mv:paok")]))


@router.message(S.m_parts)
async def parts_add(m: Message, state: FSMContext):
    media = media_of(m)
    if not media:
        return await m.answer(NEED_VIDEO, reply_markup=ikb([("✅ Tayyor", "mv:paok")]))
    async with add_lock:
        d = await state.get_data()
        movie = await db.movie(d["mid"]) if "mid" in d else None
        if not movie:
            return await m.answer("Kino topilmadi.")
        number = (await db.val("SELECT MAX(number) FROM parts WHERE movie_id=?", movie["id"]) or 0) + 1
        warn = await add_part(m.bot, movie, media, number)
    await m.reply(f"✅ Qabul qilindi (jami {number} ta){warn}", reply_markup=ikb([("✅ Tayyor", "mv:paok")]))


@router.callback_query(F.data == "mv:paok", S.m_parts)
async def parts_add_done(cb: CallbackQuery, state: FSMContext):
    async with add_lock:
        d = await state.get_data()
        await state.clear()
        await db.renumber(d["mid"], d["base"])
    await show(cb, *await card(d["mid"]))


@router.callback_query(F.data.startswith("mv:pl:"))
async def parts_list(cb: CallbackQuery):
    _, _, mid, page = cb.data.split(":")
    rows, page = await db.parts(int(mid)), int(page)
    size = 30
    view = rows[page * size:(page + 1) * size]
    await show(cb, "📺 <b>Qismlar</b>\n\nAlmashtirish yoki o'chirish uchun qismni tanlang:" if rows else "Qismlar yo'q.",
               ikb(*chunk([(f"{p['number']}-qism", f"mv:p:{p['id']}") for p in view], 3),
                   pager(f"mv:pl:{mid}:", page, len(rows), size), [("⬅️ Orqaga", f"mv:v:{mid}")]))


@router.callback_query(F.data.startswith("mv:p:"))
async def part_view(cb: CallbackQuery):
    p = await db.one("SELECT p.*, m.title FROM parts p JOIN movies m ON m.id=p.movie_id WHERE p.id=?", int(cb.data.split(":")[2]))
    if not p:
        return await ack(cb, "Qism topilmadi.", True)
    await show(cb, f"📺 <b>{esc(p['title'])}</b> — {p['number']}-qism",
               ikb([("🔄 Videoni almashtirish", f"mv:pr:{p['id']}"), ("🗑 O'chirish", f"mv:pd:{p['id']}")],
                   [("⬅️ Orqaga", f"mv:pl:{p['movie_id']}:0")]))


@router.callback_query(F.data.startswith("mv:pd:"))
async def part_delete(cb: CallbackQuery):
    async with add_lock:
        p = await db.one("SELECT * FROM parts WHERE id=?", int(cb.data.split(":")[2]))
        if not p:
            return await ack(cb, "Qism topilmadi.", True)
        if await db.val("SELECT COUNT(*) FROM parts WHERE movie_id=?", p["movie_id"]) == 1:
            return await ack(cb, "Bu yagona video. Uni almashtiring yoki kinoni butunlay o'chiring.", True)
        await db.run("DELETE FROM parts WHERE id=?", p["id"])
        await db.run("UPDATE parts SET number=number-1 WHERE movie_id=? AND number>?", p["movie_id"], p["number"])
    await show(cb, *await card(p["movie_id"]))


@router.callback_query(F.data.startswith("mv:pr:"))
async def part_replace(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.m_replace)
    await state.update_data(pid=int(cb.data.split(":")[2]))
    await show(cb, "🔄 Yangi videoni yuboring:", CANCEL)


@router.message(S.m_replace)
async def part_replaced(m: Message, state: FSMContext):
    media = media_of(m)
    if not media:
        return await m.answer(NEED_VIDEO, reply_markup=CANCEL)
    async with add_lock:
        p = await db.one("SELECT * FROM parts WHERE id=?", (await state.get_data())["pid"])
        await state.clear()
        if not p:
            return await m.answer("Qism topilmadi.")
        movie = await db.movie(p["movie_id"])
        warn = await add_part(m.bot, movie, media, p["number"])
        await db.run("DELETE FROM parts WHERE id=?", p["id"])
    await _send_card(m, movie["id"], f"✅ Video almashtirildi.{warn}\n\n")


# ======================= RO'YXAT / TOPISH / KO'RISH =======================
@router.callback_query(F.data.startswith("mv:list:"))
async def movie_list(cb: CallbackQuery):
    page = int(cb.data.split(":")[2])
    total = await db.val("SELECT COUNT(*) FROM movies")
    rows = await db.all("SELECT * FROM movies ORDER BY id DESC LIMIT ? OFFSET ?", PAGE, page * PAGE)
    await show(cb, f"🎬 <b>Kinolar:</b> {num(total)} ta" if total else "Hali kino qo'shilmagan.",
               ikb(*[[(f"#{r['code']} · {r['title'][:40]} · 👁 {r['views']}", f"mv:v:{r['id']}")] for r in rows],
                   pager("mv:list:", page, total), [("🔎 Topish", "mv:find"), ("➕ Qo'shish", "mv:add")], BACK_PANEL))


@router.callback_query(F.data == "mv:find")
async def find_start(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.m_find)
    await show(cb, "🔎 Kino kodi yoki nomini yozing:", CANCEL)


@router.callback_query(F.data == "mv:del")
async def delete_start(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.m_delete)
    await show(cb, "🗑 O'chiriladigan kinoning kodi yoki nomini yozing:", CANCEL)


@router.message(S.m_find)
@router.message(S.m_delete)
async def find_result(m: Message, state: FSMContext):
    if not m.text:
        return await m.answer("Kod yoki nomni matn qilib yozing.", reply_markup=CANCEL)
    deleting = await state.get_state() == S.m_delete.state
    movie = await db.by_code(m.text)
    rows = [movie] if movie else (await db.search(m.text, 10))[0]
    if not rows:
        return await m.answer("😕 Topilmadi. Qaytadan yozing:", reply_markup=CANCEL)
    await state.clear()
    if len(rows) == 1:
        if deleting:
            text, kb = await confirm_delete(rows[0]["id"])
            return await m.answer(text, reply_markup=kb)
        return await _send_card(m, rows[0]["id"])
    act = "mv:rm:" if deleting else "mv:v:"
    await m.answer("Tanlang:", reply_markup=ikb(*[[(f"#{r['code']} · {r['title'][:45]}", f"{act}{r['id']}")] for r in rows], BACK_PANEL))


@router.callback_query(F.data.startswith("mv:v:"))
async def movie_view(cb: CallbackQuery):
    await show(cb, *await card(int(cb.data.split(":")[2])))


@router.callback_query(F.data.startswith("mv:see:"))
async def movie_preview(cb: CallbackQuery):
    m = await db.movie(int(cb.data.split(":")[2]))
    await ack(cb)
    if m:
        await deliver(cb.bot, cb.from_user.id, m)


@router.callback_query(F.data.startswith("mv:post:"))
async def movie_post(cb: CallbackQuery):
    m = await db.movie(int(cb.data.split(":")[2]))
    if not m:
        return await ack(cb, "Kino topilmadi.", True)
    err = await post_movie(cb.bot, m)
    await ack(cb, f"❌ {err}"[:190] if err else "✅ Kanalga joylandi", True)


# ======================= O'CHIRISH =======================
async def confirm_delete(mid: int):
    m = await db.movie(mid)
    if not m:
        return "Bu kino allaqachon o'chirilgan.", ikb(BACK_PANEL)
    n = await db.val("SELECT COUNT(*) FROM parts WHERE movie_id=?", mid)
    return (f"🗑 <b>#{m['code']} {esc(m['title'])}</b> ({n} ta video) butunlay o'chirilsinmi?\n\nBuni qaytarib bo'lmaydi.",
            ikb([("🗑 Ha, o'chirish", f"mv:rmok:{mid}"), ("⬅️ Yo'q", f"mv:v:{mid}")]))


@router.callback_query(F.data.startswith("mv:rm:"))
async def delete_ask(cb: CallbackQuery):
    await show(cb, *await confirm_delete(int(cb.data.split(":")[2])))


@router.callback_query(F.data.startswith("mv:rmok:"))
async def delete_do(cb: CallbackQuery):
    cur = await db.run("DELETE FROM movies WHERE id=?", int(cb.data.split(":")[2]))
    await show(cb, "✅ Kino o'chirildi." if cur.rowcount else "Kino topilmadi.",
               ikb([("🗑 Yana o'chirish", "mv:del"), ("🎬 Ro'yxat", "mv:list:0")], BACK_PANEL))


# ======================= TAHRIRLASH =======================
ASK = {"title": "✏️ Yangi nomini yozing:", "code": "🔢 Yangi kodni yozing:",
       "desc": "📝 Yangi tavsifni yozing (o'chirish uchun <code>-</code> yuboring):",
       "poster": "🖼 Yangi poster rasmini yuboring (o'chirish uchun <code>-</code> yuboring):"}


@router.callback_query(F.data.startswith("mv:e:"))
async def edit_start(cb: CallbackQuery, state: FSMContext):
    _, _, field, mid = cb.data.split(":")
    await state.clear()
    await state.set_state(S.m_edit)
    await state.update_data(mid=int(mid), field=field)
    await show(cb, ASK[field], CANCEL)


@router.message(S.m_edit)
async def edit_save(m: Message, state: FSMContext):
    d = await state.get_data()
    mid, field = d["mid"], d["field"]
    if field == "poster":
        if not m.photo and m.text != "-":
            return await m.answer(ASK[field], reply_markup=CANCEL)
        await db.run("UPDATE movies SET poster=? WHERE id=?", m.photo[-1].file_id if m.photo else None, mid)
    elif not m.text:
        return await m.answer(ASK[field], reply_markup=CANCEL)
    elif field == "title":
        title = " ".join(m.text.split())[:150]
        await db.run("UPDATE movies SET title=?, title_norm=? WHERE id=?", title, norm(title), mid)
    elif field == "code":
        code, err = await check_code(m.text, mid)
        if err:
            return await m.answer("❗️ " + err, reply_markup=CANCEL)
        await db.run("UPDATE movies SET code=? WHERE id=?", code, mid)
    else:
        await db.run("UPDATE movies SET description=? WHERE id=?", "" if m.text == "-" else m.text.strip()[:600], mid)
    await state.clear()
    await _send_card(m, mid, "✅ Saqlandi.\n\n")


@router.callback_query(F.data.startswith("mv:g:"))
async def movie_genres(cb: CallbackQuery):
    parts = cb.data.split(":")
    mid = int(parts[2])
    if len(parts) == 4:
        gid = int(parts[3])
        cur = await db.run("DELETE FROM movie_genres WHERE movie_id=? AND genre_id=?", mid, gid)
        if not cur.rowcount and await db.movie(mid):
            await db.run("INSERT INTO movie_genres SELECT ?, id FROM genres WHERE id=?", mid, gid)
    chosen = [g["id"] for g in await db.genres_of(mid)]
    await show(cb, "🎭 Janrlarni belgilang:", await _genre_kb(chosen, f"mv:g:{mid}:", f"mv:v:{mid}"))


# ======================= TOPILMAGAN KODLAR =======================
MISS = "FROM misses WHERE code NOT IN (SELECT code FROM movies)"


@router.callback_query(F.data.startswith("ms:list:"))
async def miss_list(cb: CallbackQuery):
    page, size = int(cb.data.split(":")[2]), 20
    total = await db.val(f"SELECT COUNT(DISTINCT code) {MISS}")
    rows = await db.all(f"SELECT code, COUNT(*) n, MAX(ts) t {MISS} GROUP BY code ORDER BY n DESC, t DESC LIMIT ? OFFSET ?",
                        size, page * size)
    body = "\n".join(f"<code>{r['code']}</code> — {num(r['n'])} kishi · {ui.fdate(r['t'])[:5]}" for r in rows)
    await show(cb, "❓ <b>Topilmagan kodlar</b>\n\nOxirgi 30 kunda odamlar yuborgan, lekin bazada yo'q kodlar:\n\n"
               + (body or "Hozircha bo'sh, hamma so'ralgan kod topilgan 👍"),
               ikb(pager("ms:list:", page, total, size),
                   [("🧹 Ro'yxatni tozalash", "ms:clear")] if rows else [], [("➕ Kino qo'shish", "mv:add"), *BACK_PANEL]))


@router.callback_query(F.data == "ms:clear")
async def miss_clear(cb: CallbackQuery):
    await show(cb, "🧹 Topilmagan kodlar ro'yxati tozalansinmi?", ikb([("🧹 Ha", "ms:clearok"), ("⬅️ Yo'q", "ms:list:0")]))


@router.callback_query(F.data == "ms:clearok")
async def miss_clear_ok(cb: CallbackQuery):
    await db.run("DELETE FROM misses")
    await show(cb, "✅ Ro'yxat tozalandi.", ikb(BACK_PANEL))


# ======================= JANRLAR =======================
async def genre_panel():
    rows = await db.all("SELECT g.*, (SELECT COUNT(*) FROM movie_genres WHERE genre_id=g.id) n FROM genres g ORDER BY name")
    return ("🎭 <b>Janrlar</b>\n\nO'chirish uchun janrni bosing (kinolar o'chmaydi):",
            ikb(*chunk([(f"🗑 {r['name']} ({r['n']})", f"gn:d:{r['id']}") for r in rows], 2),
                [("➕ Janr qo'shish", "gn:add")], BACK_PANEL))


@router.callback_query(F.data == "gn:list")
async def genre_list(cb: CallbackQuery):
    await show(cb, *await genre_panel())


@router.callback_query(F.data.startswith("gn:d:"))
async def genre_ask(cb: CallbackQuery):
    g = await db.one("SELECT * FROM genres WHERE id=?", int(cb.data.split(":")[2]))
    if not g:
        return await show(cb, *await genre_panel())
    await show(cb, f"«{esc(g['name'])}» janri o'chirilsinmi?",
               ikb([("🗑 Ha", f"gn:x:{g['id']}"), ("⬅️ Yo'q", "gn:list")]))


@router.callback_query(F.data.startswith("gn:x:"))
async def genre_delete(cb: CallbackQuery):
    await db.run("DELETE FROM genres WHERE id=?", int(cb.data.split(":")[2]))
    await show(cb, *await genre_panel())


@router.callback_query(F.data == "gn:add")
async def genre_add(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.g_add)
    await show(cb, "🎭 Janr nomini yozing (bir nechta bo'lsa, vergul bilan):", CANCEL)


@router.message(S.g_add, F.text)
async def genre_save(m: Message, state: FSMContext):
    for name in m.text.split(","):
        if name.strip():
            await db.run("INSERT OR IGNORE INTO genres(name) VALUES(?)", name.strip()[:30])
    await state.clear()
    text, kb = await genre_panel()
    await m.answer(text, reply_markup=kb)
