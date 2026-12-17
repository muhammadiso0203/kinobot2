#!/usr/bin/env bash
# Serverda botni boshqarish. O'rnatilgach "kinobot" buyrug'i bo'lib ishlaydi.
set -uo pipefail
DIR=/opt/kinobot
[ "$(id -u)" = 0 ] || exec sudo "$0" "$@"

case "${1:-}" in
  status)
    if systemctl is-active -q kinobot; then echo "HOLATI: ishlayapti"; else echo "HOLATI: TO'XTAGAN"; fi
    echo "--- oxirgi yozuvlar ---"
    journalctl -u kinobot -n "${2:-25}" --no-pager -o cat
    ;;
  restart) systemctl restart kinobot && echo "Qayta yoqildi." ;;
  start)   systemctl start kinobot && echo "Yoqildi." ;;
  stop)    systemctl stop kinobot && echo "To'xtatildi." ;;
  token)   exec bash "$DIR/server_install.sh" token ;;
  data)    exec bash "$DIR/server_install.sh" data "${2:-}" ;;
  update)
    SRC="$(cat "$DIR/.src" 2>/dev/null)"
    [ -d "$SRC/.git" ] || { echo "XATO: GitHub'dan yuklangan papka topilmadi: $SRC"; exit 1; }
    echo "GitHub'dan yangilanmoqda..."
    git -C "$SRC" pull --ff-only || { echo "XATO: GitHub'dan yuklab bo'lmadi."; exit 1; }
    exec bash "$SRC/server_install.sh"
    ;;
  *)
    echo "Kino bot buyruqlari:"
    echo "  kinobot status    holati va oxirgi yozuvlar"
    echo "  kinobot update    GitHub'dan yangilash"
    echo "  kinobot restart   qayta yoqish"
    echo "  kinobot stop      to'xtatish"
    echo "  kinobot start     yoqish"
    echo "  kinobot token     token yoki admin ID ni almashtirish"
    ;;
esac
