"""Admin: reklama havolalari — odamlar qaysi reklamadan kelganini sanaydi."""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from db import day_start, db, now
from services import bot_link
from ui import BACK_PANEL, CANCEL, PAGE, Perm, S, esc, fdate, ikb, num, pager, show

router = Router()
router.message.filter(Perm("channels"))
router.callback_query.filter(Perm("channels"))


@router.callback_query(F.data.startswith("src:list:"))
async def src_list(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    page = int(cb.data.split(":")[2])
    total = await db.val("SELECT COUNT(*) FROM sources")
    rows = await db.all("SELECT s.*, (SELECT COUNT(*) FROM users WHERE source_id=s.id) n FROM sources s "
                        "ORDER BY id DESC LIMIT ? OFFSET ?", PAGE, page * PAGE)
    text = ("🔗 <b>Reklama havolalari</b>\n\nHar bir reklama uchun alohida havola yarating. Qaysi biridan nechta "
            "<b>yangi</b> odam kelgani shu yerda ko'rinadi.")
    if not rows:
        text += "\n\nHali havola yaratilmagan."
    await show(cb, text, ikb(*[[(f"{r['name'][:40]} — {num(r['n'])} kishi", f"src:v:{r['id']}")] for r in rows],
                             pager("src:list:", page, total), [("➕ Yangi havola", "src:add")], BACK_PANEL))


async def card(bot, sid: int):
    s = await db.one("SELECT * FROM sources WHERE id=?", sid)
    if not s:
        return "Havola o'chirilgan.", ikb([("⬅️ Orqaga", "src:list:0")])
    U = "SELECT COUNT(*) FROM users WHERE source_id=?"
    came = await db.val(U, sid)
    today = await db.val(U + " AND joined_at>=?", sid, day_start())
    left = await db.val(U + " AND blocked=1", sid)
    saw = await db.val(U + " AND user_id IN (SELECT user_id FROM views)", sid)
    link = await bot_link(bot, f"ad_{sid}")
    return (f"🔗 <b>{esc(s['name'])}</b>\n📅 {fdate(s['created_at'])}\n\nHavola (bosib nusxalang):\n<code>{link}</code>\n\n"
            f"👆 Bosilgan: {num(s['clicks'])} marta\n🆕 Yangi odam: <b>{num(came)}</b> (bugun {num(today)})\n"
            f"🎬 Kino ko'rgan: {num(saw)}\n📵 Botni bloklagan: {num(left)}\n\n"
            f"<i>Reklamada aniq kinoni ochish uchun oxiriga -KOD qo'shing:</i>\n<code>{link}-125</code>",
            ikb([("🔄 Yangilash", f"src:v:{sid}"), ("🗑 O'chirish", f"src:rm:{sid}")], [("⬅️ Orqaga", "src:list:0")]))


@router.callback_query(F.data.startswith("src:v:"))
async def src_view(cb: CallbackQuery):
    await show(cb, *await card(cb.bot, int(cb.data.split(":")[2])))


@router.callback_query(F.data == "src:add")
async def src_add(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(S.src_name)
    await show(cb, "🔗 Reklamaga nom bering, masalan <code>Instagram</code> yoki <code>Ali kanali 17-dekabr</code>:", CANCEL)


@router.message(S.src_name)
async def src_save(m: Message, state: FSMContext):
    name = " ".join((m.text or "").split())[:60]
    if not name:
        return await m.answer("Nomni matn qilib yozing.", reply_markup=CANCEL)
    cur = await db.run("INSERT INTO sources(name,created_at) VALUES(?,?)", name, now())
    await state.clear()
    text, kb = await card(m.bot, cur.lastrowid)
    await m.answer("✅ Havola tayyor!\n\n" + text, reply_markup=kb)


@router.callback_query(F.data.startswith("src:rm:"))
async def src_rm(cb: CallbackQuery):
    sid = int(cb.data.split(":")[2])
    await show(cb, "🗑 Havola va uning statistikasi o'chirilsinmi?\n\n<i>Foydalanuvchilar o'chmaydi. Tarqatilgan havola ham "
               "ishlayveradi, faqat sanalmaydi.</i>", ikb([("🗑 Ha", f"src:rmok:{sid}"), ("⬅️ Yo'q", f"src:v:{sid}")]))


@router.callback_query(F.data.startswith("src:rmok:"))
async def src_rmok(cb: CallbackQuery):
    sid = int(cb.data.split(":")[2])
    await db.run("DELETE FROM sources WHERE id=?", sid)
    await show(cb, "✅ Havola o'chirildi.", ikb([("⬅️ Orqaga", "src:list:0")]))
