"""Sozlamalar .env faylidan o'qiladi. Fayl bo'lmasa, birinchi ishga tushirishda so'raladi."""
import os
import re
import sys
from datetime import timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"
DATA_DIR = Path(os.getenv("KINOBOT_DATA") or BASE_DIR / "data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "kinobot.db"

load_dotenv(ENV_FILE)


def _parse_ids(raw: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", raw or "")]


def _ask() -> None:
    """Token yoki admin ID yo'q bo'lsa, oynada so'rab .env ga yozadi."""
    print("=" * 60)
    print("  KINO BOT - birinchi sozlash")
    print("=" * 60)
    token = os.getenv("BOT_TOKEN", "").strip()
    while not re.fullmatch(r"\d+:[\w-]{30,}", token):
        token = input("\n1) @BotFather bergan bot tokenini kiriting:\n> ").strip()
    ids = _parse_ids(os.getenv("ADMIN_IDS", ""))
    while not ids:
        ids = _parse_ids(input("\n2) O'zingizning Telegram ID raqamingiz (@userinfobot dan oling):\n> "))
    ENV_FILE.write_text(
        f"BOT_TOKEN={token}\nADMIN_IDS={','.join(map(str, ids))}\n", encoding="utf-8"
    )
    os.environ["BOT_TOKEN"] = token
    os.environ["ADMIN_IDS"] = ",".join(map(str, ids))
    print("\nSaqlandi (.env fayli). Bot ishga tushmoqda...\n")


if not os.getenv("BOT_TOKEN", "").strip() or not _parse_ids(os.getenv("ADMIN_IDS", "")):
    if sys.stdin and sys.stdin.isatty():
        _ask()
    else:
        sys.exit("BOT_TOKEN va ADMIN_IDS topilmadi. .env.example dan nusxa olib .env yarating.")

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
# Bosh adminlar: barcha huquqlarga ega, paneldan o'chirib bo'lmaydi
OWNER_IDS = set(_parse_ids(os.environ["ADMIN_IDS"]))
TZ = timezone(timedelta(hours=int(os.getenv("TZ_OFFSET") or 5)))  # Toshkent vaqti
