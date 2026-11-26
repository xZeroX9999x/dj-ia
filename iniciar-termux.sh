#!/data/data/com.termux/files/usr/bin/bash
# Inicia DJ IA en Termux con el motor mpv: la música sigue sonando con la pantalla bloqueada.
# Uso: bash iniciar-termux.sh [--puerto N] [--red]
cd "$(dirname "$0")" || exit 1
LOG="$(mktemp)"
PID=""
limpiar() {
  [ -n "$PID" ] && kill "$PID" 2>/dev/null
  command -v termux-wake-unlock >/dev/null && termux-wake-unlock
  rm -f "$LOG"
}
trap limpiar EXIT INT TERM
command -v termux-wake-lock >/dev/null && termux-wake-lock
python server.py --motor mpv "$@" > "$LOG" 2>&1 &
PID=$!
# espera a que el servidor imprima su URL (con la clave si usas --red) y abre el navegador
URL=""
for _ in $(seq 1 60); do
  URL="$(grep -m1 -o 'http://127.0.0.1:[^ ]*' "$LOG")"
  [ -n "$URL" ] && curl -s -o /dev/null "$URL" && break
  kill -0 "$PID" 2>/dev/null || { cat "$LOG"; exit 1; }
  sleep 0.5
done
[ -n "$URL" ] && command -v termux-open-url >/dev/null && termux-open-url "$URL"
tail -n +1 -f "$LOG" &
wait "$PID"
