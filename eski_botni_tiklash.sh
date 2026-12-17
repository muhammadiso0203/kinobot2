#!/usr/bin/env bash
# BIR MARTALIK: server_install.sh ning birinchi versiyasi /opt/kinobot dagi eski kino botning
# kod fayllarini almashtirib yuborgan edi. Bu skript uni asl holiga qaytaradi.
# Eski botning bazasi (kino.db), tokeni (.env) va backups papkasiga tegilmaydi.
set -euo pipefail
[ "$(id -u)" = 0 ] || exec sudo bash "$0" "$@"

HERE="$(cd "$(dirname "$0")" && pwd)"
OLD="${1:-$(dirname "$HERE")/kino bot}"      # eski botning kodi, masalan ~/bots/kino bot
APP=/opt/kinobot
die() { echo; echo "TO'XTATILDI: $*"; exit 1; }

echo "Eski bot kodi: $OLD"
[ -f "$APP/.src" ] || die "$APP da tiklanadigan narsa yo'q."
for f in bot.py config.py middlewares.py requirements.txt handlers/__init__.py handlers/admin.py handlers/user.py update.sh kinobot.service; do
  [ -f "$OLD/$f" ] || die "'$OLD' ichida $f topilmadi."
done
[ -f "$APP/kino.db" ] && [ -f "$APP/.env" ] && [ -x "$APP/.venv/bin/python" ] || die "$APP da eski bot bazasi yoki tokeni topilmadi."

# Almashtirilmagan fayllar bir xil bo'lsa, demak kod ham serverda ishlagan versiyaning o'zi
diff=""
for f in database.py keyboards.py labels.py states.py utils.py; do
  cmp -s "$OLD/$f" "$APP/$f" || diff="$diff $f"
done
if [ -n "$diff" ] && [ "${2:-}" != majburan ]; then
  ls -la --time-style=long-iso "$OLD" "$OLD/handlers"
  die "kod versiyasi serverda ishlagandan farq qiladi:$diff. Hech narsa o'zgartirilmadi. Shu yozuvni yuboring."
fi

SAFE="/opt/kinobot_zaxira_$(date +%Y-%m-%d_%H-%M-%S)"
echo "Ehtiyot nusxa: $SAFE"
systemctl stop kinobot || true
mkdir -m 700 "$SAFE"
tar -C "$APP" --exclude=./venv --exclude=./.venv -cf - . | tar -C "$SAFE" -xf -

# Yangi botdan qolgan fayllar (eski botda bunday fayl yo'q bo'lsagina o'chiriladi)
for f in db.py services.py ui.py premium.py server_install.sh server_ctl.sh handlers/admin_ads.py handlers/admin_channels.py \
         handlers/admin_movies.py handlers/admin_people.py handlers/admin_premium.py handlers/admin_system.py \
         handlers/common.py handlers/events.py; do
  [ -e "$OLD/$f" ] || rm -f "$APP/$f"
done
[ -e "$OLD/venv" ] || rm -rf "$APP/venv"
[ -e "$OLD/data" ] || rmdir "$APP/data" 2>/dev/null || true
if grep -qx 'DIR=/opt/kinobot' /usr/local/bin/kinobot 2>/dev/null; then rm -f /usr/local/bin/kinobot; fi

bash "$OLD/update.sh"
rm -f "$APP/.src"

sleep 8
if systemctl is-active -q kinobot && [ "$(systemctl show -p NRestarts --value kinobot)" = 0 ]; then
  echo; echo "ESKI BOT TIKLANDI va ishlayapti."
else
  journalctl -u kinobot -n 25 --no-pager -o cat
  die "Eski bot ishga tushmadi. Yuqoridagi yozuvni yuboring."
fi
