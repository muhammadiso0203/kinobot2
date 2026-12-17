#!/usr/bin/env bash
# Kino botni serverga o'rnatadi yoki yangilaydi (Ubuntu / Debian).
# Serverdagi baza va token hech qachon ustidan yozilmaydi. Token shu yerda, serverning o'zida so'raladi.
#   bash server_install.sh         - o'rnatish yoki yangilash
#   bash server_install.sh token   - token va admin ID ni almashtirish
#   bash server_install.sh data X  - X papkadagi bazani serverga qo'yish (eskisi saqlab qolinadi)
set -euo pipefail
umask 022

SRC="$(cd "$(dirname "$0")" && pwd)"
NAME=kinobot2            # xizmat, foydalanuvchi va buyruq nomi
DIR=/opt/$NAME
UNIT=/etc/systemd/system/$NAME.service
CTL=/usr/local/bin/$NAME
die() { echo; echo "XATO: $*"; exit 1; }

[ "$(id -u)" = 0 ] || exec sudo bash "$0" "$@"

ask_token() {
  local token ids name
  echo
  echo "  --- BOT TOKENI ---"
  echo "  Qo'yish uchun sichqonchaning o'ng tugmasini bosing, keyin Enter."
  while true; do
    read -r -p "  @BotFather bergan token: " token || die "Token kiritilmadi."
    token="$(printf '%s' "$token" | tr -cd 'A-Za-z0-9:_-')"
    if [[ ! "$token" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]]; then
      echo "  Token to'liq emas. U 1234567890:AAH... ko'rinishida bo'ladi."
      continue
    fi
    name="$(CHECK_TOKEN="$token" python3 -c '
import json, os, urllib.request
try:
    url = "https://api.telegram.org/bot" + os.environ["CHECK_TOKEN"] + "/getMe"
    print(json.load(urllib.request.urlopen(url, timeout=15))["result"]["username"])
except Exception:
    pass')"
    [ -n "$name" ] && break
    echo "  Telegram bu tokenni qabul qilmadi. Tekshirib, qaytadan kiriting."
  done
  echo "  Bot topildi: @$name"
  while true; do
    read -r -p "  Sizning Telegram ID raqamingiz (bir nechta bo'lsa vergul bilan): " ids || die "ID kiritilmadi."
    ids="$(printf '%s' "$ids" | tr -cd '0-9,')"
    [[ "$ids" =~ ^[0-9]{5,}(,[0-9]{5,})*$ ]] && break
    echo "  Faqat raqam yozing, masalan 123456789. ID ni @userinfobot dan olasiz."
  done
  (umask 077; printf 'BOT_TOKEN=%s\nADMIN_IDS=%s\n' "$token" "$ids" > "$DIR/.env.new")
  chown root:"$NAME" "$DIR/.env.new"
  chmod 640 "$DIR/.env.new"
  mv -f "$DIR/.env.new" "$DIR/.env"
  echo "  Saqlandi."
  echo
}

start_and_check() {
  local start
  start="$(date '+%Y-%m-%d %H:%M:%S')"
  systemctl restart "$NAME"
  for _ in $(seq 20); do
    sleep 1
    if journalctl -u "$NAME" --since "$start" --no-pager -o cat | grep -q "Bot ishga tushdi"; then
      echo
      echo "TAYYOR! Bot serverda ishlayapti va server qayta yonsa ham o'zi yoqiladi."
      echo "Kompyuterda start.bat ni endi OCHMANG."
      echo "Serverda boshqarish uchun:  $NAME"
      exit 0
    fi
  done
  journalctl -u "$NAME" -n 20 --no-pager -o cat
  die "Bot ishga tushmadi. Yuqoridagi yozuvning rasmini yuboring."
}

if [ "${1:-}" = token ]; then
  [ -d "$DIR/venv" ] || die "Bot hali o'rnatilmagan. Avval menyudan 1 ni tanlang."
  ask_token
  start_and_check
fi

if [ "${1:-}" = data ]; then
  [ -d "$DIR/venv" ] || die "Bot hali o'rnatilmagan. Avval botni o'rnating."
  [ -f "${2:-}/kinobot.db" ] || die "Baza fayli topilmadi: ${2:-}/kinobot.db"
  systemctl stop "$NAME"
  if [ -f "$DIR/data/kinobot.db" ]; then
    OLD="$DIR/data/eski_$(date +%Y-%m-%d_%H-%M-%S)"
    mkdir "$OLD"
    mv "$DIR"/data/kinobot.db* "$OLD/"
    echo "Serverdagi eski baza saqlab qo'yildi: $OLD"
  fi
  cp "$2"/kinobot.db* "$DIR/data/"
  rm -f "$DIR/data/kinobot.db-shm"
  chown -R "$NAME:$NAME" "$DIR/data"
  echo "Baza ko'chirildi."
  start_and_check
fi

# Papka aynan $DIR bo'lsa, fayllar o'zining ustidan yozilib ketadi
[ "$SRC" != "$DIR" ] || die "Botni $DIR ga emas, boshqa joyga yuklang, masalan: cd ~ && git clone ..."

command -v apt-get >/dev/null || die "Bu server Ubuntu yoki Debian emas. Ubuntu 24.04 o'rnating."

# Serverdagi boshqa botga tegmaslik: shu nomlar band bo'lsa, hech narsa yozmasdan to'xtaymiz.
# .src fayli faqat shu o'rnatuvchi yaratgan papkada bo'ladi.
if [ -e "$DIR" ] && [ ! -f "$DIR/.src" ] && [ -n "$(ls -A "$DIR" 2>/dev/null)" ]; then
  die "$DIR papkasida boshqa dastur bor. Hech narsa o'zgartirilmadi."
fi
if [ -e "$UNIT" ] && ! grep -qx "WorkingDirectory=$DIR" "$UNIT"; then
  die "$NAME nomli boshqa xizmat bor. Hech narsa o'zgartirilmadi."
fi
if [ -e "$CTL" ] && ! grep -qx "DIR=$DIR" "$CTL"; then
  die "$NAME nomli boshqa buyruq bor. Hech narsa o'zgartirilmadi."
fi
mkdir -p "$DIR"
printf '%s\n' "$SRC" > "$DIR/.src"

echo "[1/5] Kerakli dasturlar..."
export DEBIAN_FRONTEND=noninteractive
for i in 1 2 3 4 5 6; do      # yangi server o'zini yangilayotgan bo'lsa, kutamiz
  apt-get update -qq && break
  [ "$i" = 6 ] && die "apt ishlamadi. 5 daqiqadan so'ng qaytadan urinib ko'ring."
  sleep 20
done
apt-get -o DPkg::Lock::Timeout=300 install -y -qq python3 python3-venv ca-certificates >/dev/null
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || die "Python 3.10 yoki yangirog'i kerak. Ubuntu 24.04 o'rnating."

echo "[2/5] Telegramga ulanish..."
python3 - <<'PY' || die "Bu serverdan Telegramga ulanib bo'lmadi. Boshqa davlatdagi serverni oling."
import sys, urllib.error, urllib.request
try:
    urllib.request.urlopen("https://api.telegram.org", timeout=15)
except urllib.error.HTTPError:
    pass
except Exception as e:
    print(e)
    sys.exit(1)
PY

echo "[3/5] Fayllar..."
id "$NAME" >/dev/null 2>&1 || useradd --system --user-group --home-dir "$DIR" --shell /usr/sbin/nologin "$NAME"
if [ ! -x "$DIR/venv/bin/python" ]; then python3 -m venv "$DIR/venv"; fi
"$DIR/venv/bin/pip" install -q --disable-pip-version-check -r "$SRC/requirements.txt"
systemctl stop "$NAME" 2>/dev/null || true
rm -rf "$DIR/handlers"
cp "$SRC"/*.py "$SRC/requirements.txt" "$SRC/server_install.sh" "$DIR/"
install -m 755 "$SRC/server_ctl.sh" "$CTL"
cp -r "$SRC/handlers" "$DIR/handlers"
if [ -f "$DIR/data/kinobot.db" ]; then
  echo "      Serverdagi baza saqlab qolindi."
elif [ -f "$SRC/data/kinobot.db" ]; then
  mkdir -p "$DIR/data"
  cp "$SRC"/data/kinobot.db* "$DIR/data/"
  echo "      Kompyuterdagi baza ko'chirildi."
fi
mkdir -p "$DIR/data"
chown -R root:"$NAME" "$DIR"
chown -R "$NAME:$NAME" "$DIR/data"
chmod 750 "$DIR" "$DIR/data"
if [ -f "$DIR/.env" ]; then
  chmod 640 "$DIR/.env"
  echo "      Serverdagi token saqlab qolindi."
else
  ask_token
fi

echo "[4/5] Avtomatik ishga tushirish..."
cat > "$UNIT" <<UNIT
[Unit]
Description=Kino bot 2
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
User=$NAME
Group=$NAME
WorkingDirectory=$DIR
ExecStart=$DIR/venv/bin/python bot.py
Environment=PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
Restart=always
RestartSec=5
NoNewPrivileges=true
ProtectSystem=full
ProtectHome=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable -q "$NAME"

echo "[5/5] Tekshirish..."
start_and_check
