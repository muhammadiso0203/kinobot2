"""SQLite baza va unga tegishli barcha so'rovlar."""
from __future__ import annotations

import time
from datetime import datetime

import aiosqlite

from config import DB_PATH, OWNER_IDS, TZ

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  user_id INTEGER PRIMARY KEY, full_name TEXT, username TEXT,
  joined_at INTEGER NOT NULL, last_active INTEGER NOT NULL,
  blocked INTEGER NOT NULL DEFAULT 0, banned INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_users_joined ON users(joined_at);
CREATE INDEX IF NOT EXISTS ix_users_active ON users(last_active);
CREATE TABLE IF NOT EXISTS admins(
  user_id INTEGER PRIMARY KEY, name TEXT, perms TEXT NOT NULL DEFAULT '',
  added_by INTEGER, added_at INTEGER);
CREATE TABLE IF NOT EXISTS movies(
  id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL, title_norm TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  poster TEXT, views INTEGER NOT NULL DEFAULT 0,
  added_by INTEGER, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS parts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  movie_id INTEGER NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
  number INTEGER NOT NULL, file_id TEXT NOT NULL, file_uid TEXT, kind TEXT NOT NULL,
  base_chat INTEGER, base_msg INTEGER, src_msg INTEGER);
CREATE INDEX IF NOT EXISTS ix_parts_movie ON parts(movie_id, number);
CREATE INDEX IF NOT EXISTS ix_parts_uid ON parts(file_uid);
CREATE TABLE IF NOT EXISTS genres(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS movie_genres(
  movie_id INTEGER NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
  genre_id INTEGER NOT NULL REFERENCES genres(id) ON DELETE CASCADE,
  PRIMARY KEY(movie_id, genre_id));
CREATE TABLE IF NOT EXISTS channels(
  id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, kind TEXT NOT NULL,
  title TEXT NOT NULL, url TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
  join_limit INTEGER NOT NULL DEFAULT 0, auto_approve INTEGER NOT NULL DEFAULT 0,
  warned INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS channel_users(
  channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL, joined INTEGER NOT NULL DEFAULT 0, ts INTEGER NOT NULL,
  PRIMARY KEY(channel_id, user_id));
CREATE TABLE IF NOT EXISTS join_requests(
  chat_id INTEGER NOT NULL, user_id INTEGER NOT NULL, ts INTEGER NOT NULL,
  PRIMARY KEY(chat_id, user_id));
CREATE TABLE IF NOT EXISTS views(
  user_id INTEGER NOT NULL, movie_id INTEGER NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
  ts INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ix_views_user ON views(user_id, movie_id, ts);
CREATE INDEX IF NOT EXISTS ix_views_ts ON views(ts);
CREATE INDEX IF NOT EXISTS ix_views_movie ON views(movie_id);
CREATE TABLE IF NOT EXISTS sources(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
  clicks INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS misses(
  code TEXT NOT NULL, user_id INTEGER NOT NULL, ts INTEGER NOT NULL, PRIMARY KEY(code, user_id));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS deletions(
  chat_id INTEGER NOT NULL, message_id INTEGER NOT NULL, delete_at INTEGER NOT NULL,
  PRIMARY KEY(chat_id, message_id));
CREATE TABLE IF NOT EXISTS broadcasts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER NOT NULL,
  from_chat INTEGER NOT NULL, message_id INTEGER NOT NULL, markup TEXT, mode TEXT NOT NULL,
  audience TEXT NOT NULL, status TEXT NOT NULL, cursor INTEGER NOT NULL DEFAULT 0,
  total INTEGER NOT NULL DEFAULT 0, sent INTEGER NOT NULL DEFAULT 0,
  blocked INTEGER NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0,
  progress_msg INTEGER, created_at INTEGER NOT NULL);
"""

# Keyingi yangilanishlarda qo'shilgan ustunlar (eski bazaga ham avtomatik qo'shiladi)
NEW_COLUMNS = [
    ("users", "source_id", "INTEGER"),
    ("channels", "expires_at", "INTEGER NOT NULL DEFAULT 0"),
]

DEFAULT_GENRES = [
    "Jangari", "Komediya", "Drama", "Melodrama", "Fantastika", "Triller", "Qo'rqinchli",
    "Sarguzasht", "Detektiv", "Tarixiy", "Multfilm", "Anime", "Hind kino", "Turk serial",
    "Koreys serial", "O'zbek kino", "Oilaviy", "Hujjatli",
]

DEFAULTS = {
    "protect": "1",        # saqlash / uzatishni taqiqlash
    "maintenance": "0",
    "autodelete": "0",     # daqiqa, 0 = o'chirilmaydi
    "autopost": "0",
    "autobackup": "1",
    "base_channel": "", "base_title": "",
    "post_channel": "", "post_title": "",
    "footer": "",
    "premium": "0", "premium_map": "{}",      # premium emojilar
    "codes_url": "",       # /start tagidagi «Kino kodlari» tugmasi havolasi
    "start_text": "👋 Salom, <b>{name}</b>!\n\n🎬 Kino <b>kodini</b> yuboring — kinoni darhol olasiz.",
    "sub_text": "🔔 Botdan foydalanish uchun quyidagi kanallarga a'zo bo'ling, "
                "so'ng <b>✅ Tekshirish</b> tugmasini bosing:",
}

PERMS = {
    "movies": "🎬 Kinolar",
    "channels": "📢 Kanallar",
    "stats": "📊 Statistika",
    "broadcast": "✉️ Xabar yuborish",
    "users": "👥 Foydalanuvchilar",
    "settings": "⚙️ Sozlamalar",
    "admins": "👮 Adminlar",
}


def now() -> int:
    return int(time.time())


def day_start(days_ago: int = 0) -> int:
    d = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(d.timestamp()) - days_ago * 86400


_APOS = str.maketrans({c: "'" for c in "‘’ʻʼ`´ʹ"})


def norm(text: str) -> str:
    """Qidiruv uchun: kichik harf, bir xil apostrof, ortiqcha bo'shliqsiz."""
    return " ".join(text.translate(_APOS).casefold().split())


class DB:
    conn: aiosqlite.Connection

    def __init__(self) -> None:
        self.settings: dict[str, str] = dict(DEFAULTS)
        self.admins: dict[int, set[str]] = {}

    async def open(self) -> None:
        self.conn = await aiosqlite.connect(DB_PATH, isolation_level=None)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode=WAL")
        await self.conn.execute("PRAGMA synchronous=NORMAL")
        await self.conn.execute("PRAGMA foreign_keys=ON")
        fresh = not await self.one("SELECT 1 FROM sqlite_master WHERE name='genres'")
        await self.conn.executescript(SCHEMA)
        for table, col, ddl in NEW_COLUMNS:
            if col not in [r["name"] for r in await self.all(f"PRAGMA table_info({table})")]:
                await self.run(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        await self.run("CREATE INDEX IF NOT EXISTS ix_users_source ON users(source_id)")
        if fresh:
            for g in DEFAULT_GENRES:
                await self.run("INSERT OR IGNORE INTO genres(name) VALUES(?)", g)
        for r in await self.all("SELECT key, value FROM settings"):
            self.settings[r["key"]] = r["value"]
        await self.load_admins()

    async def close(self) -> None:
        await self.conn.close()

    # --- asosiy yordamchilar ---
    async def all(self, sql: str, *args) -> list[dict]:
        async with self.conn.execute(sql, args) as c:
            return [dict(r) for r in await c.fetchall()]

    async def one(self, sql: str, *args) -> dict | None:
        async with self.conn.execute(sql, args) as c:
            r = await c.fetchone()
            return dict(r) if r else None

    async def val(self, sql: str, *args):
        async with self.conn.execute(sql, args) as c:
            r = await c.fetchone()
            return r[0] if r else None

    async def run(self, sql: str, *args) -> aiosqlite.Cursor:
        async with self.conn.execute(sql, args) as c:
            return c

    # --- sozlamalar ---
    def get(self, key: str) -> str:
        return self.settings.get(key, "")

    def on(self, key: str) -> bool:
        return self.get(key) == "1"

    def num(self, key: str) -> int:
        return int(self.get(key) or 0)

    async def set(self, key: str, value) -> None:
        self.settings[key] = str(value)
        await self.run("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       key, str(value))

    # --- adminlar ---
    async def load_admins(self) -> None:
        self.admins = {r["user_id"]: {p for p in r["perms"].split(",") if p}
                       for r in await self.all("SELECT user_id, perms FROM admins")}

    def perms(self, uid: int) -> set[str]:
        return set(PERMS) if uid in OWNER_IDS else self.admins.get(uid, set())

    def is_admin(self, uid: int) -> bool:
        return uid in OWNER_IDS or uid in self.admins

    def admins_with(self, perm: str) -> list[int]:
        return [u for u in {*OWNER_IDS, *self.admins} if perm in self.perms(u)]

    # --- foydalanuvchilar ---
    async def touch(self, uid: int, name: str, username: str | None) -> dict:
        t = now()
        await self.run(
            "INSERT INTO users(user_id,full_name,username,joined_at,last_active) VALUES(?,?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET full_name=excluded.full_name, username=excluded.username, "
            "last_active=excluded.last_active, blocked=0", uid, name, username, t, t)
        return await self.one("SELECT * FROM users WHERE user_id=?", uid)

    # --- kinolar ---
    async def movie(self, mid: int) -> dict | None:
        return await self.one("SELECT * FROM movies WHERE id=?", mid)

    async def by_code(self, code: str) -> dict | None:
        return await self.one("SELECT * FROM movies WHERE code=?", code.strip().lstrip("#").lower())

    async def next_code(self) -> str:
        n = await self.val("SELECT MAX(CAST(code AS INTEGER)) FROM movies "
                           "WHERE code NOT GLOB '*[^0-9]*' AND LENGTH(code)<10")
        return str((n or 0) + 1)

    async def parts(self, mid: int) -> list[dict]:
        return await self.all("SELECT * FROM parts WHERE movie_id=? ORDER BY number, id", mid)

    async def genres_of(self, mid: int) -> list[dict]:
        return await self.all("SELECT g.* FROM genres g JOIN movie_genres m ON m.genre_id=g.id "
                              "WHERE m.movie_id=? ORDER BY g.name", mid)

    async def renumber(self, mid: int, after: int = 0) -> None:
        """Qismlarni yuborilgan tartibi bo'yicha qayta raqamlaydi."""
        rows = await self.all("SELECT id FROM parts WHERE movie_id=? AND number>? "
                              "ORDER BY COALESCE(src_msg,0), id", mid, after)
        for i, r in enumerate(rows, after + 1):
            await self.run("UPDATE parts SET number=? WHERE id=?", i, r["id"])

    async def search(self, q: str, limit: int, offset: int = 0) -> tuple[list[dict], int]:
        words = norm(q).split()[:6]
        if not words:
            return [], 0
        cond = " AND ".join(["title_norm LIKE ? ESCAPE '\\'"] * len(words))
        args = ["%" + w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for w in words]
        total = await self.val(f"SELECT COUNT(*) FROM movies WHERE {cond}", *args)
        rows = await self.all(f"SELECT * FROM movies WHERE {cond} ORDER BY views DESC, id DESC LIMIT ? OFFSET ?",
                              *args, limit, offset)
        return rows, total


db = DB()
