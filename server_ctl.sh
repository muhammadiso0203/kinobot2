#!/usr/bin/env bash
# Serverda botni boshqarish. O'rnatilgach "kinobot2" buyrug'i bo'lib ishlaydi.
set -uo pipefail
DIR=/opt/kinobot2
[ "$(id -u)" = 0 ] || exec sudo "$0" "$@"

case "${1:-}" in
  status)
    if systemctl is-active -q kinobot2; then echo "HOLATI: ishlayapti"; else echo "HOLATI: TO'XTAGAN"; fi
    echo "--- oxirgi yozuvlar ---"
    journalctl -u kinobot2 -n "${2:-25}" --no-pager -o cat
    ;;
  restart) systemctl restart kinobot2 && echo "Qayta yoqildi." ;;
  start)   systemctl start kinobot2 && echo "Yoqildi." ;;
  stop)    systemctl stop kinobot2 && echo "To'xtatildi." ;;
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
    echo "Kino bot 2 buyruqlari:"
    echo "  kinobot2 status    holati va oxirgi yozuvlar"
    echo "  kinobot2 update    GitHub'dan yangilash"
    echo "  kinobot2 restart   qayta yoqish"
    echo "  kinobot2 stop      to'xtatish"
    echo "  kinobot2 start     yoqish"
    echo "  kinobot2 token     token yoki admin ID ni almashtirish"
    ;;
esac
