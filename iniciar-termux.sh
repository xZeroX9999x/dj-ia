#!/data/data/com.termux/files/usr/bin/bash
# Inicia DJ IA en Termux con el motor mpv: la música sigue sonando con la pantalla bloqueada.
# Uso: bash iniciar-termux.sh [--puerto N] [--red]
cd "$(dirname "$0")" || exit 1

# Si falta algo, instala todo automáticamente y vuelve a comprobar
if ! python doctor.py >/dev/null 2>&1; then
  echo "Faltan dependencias: ejecuto instalar-termux.sh (solo la primera vez)..."
  bash instalar-termux.sh || true
  if ! python doctor.py >/dev/null 2>&1; then
    python doctor.py
    echo
    echo "No pude dejar DJ IA listo. Revisa lo marcado con ✗ arriba y vuelve a ejecutar: bash iniciar-termux.sh"
    exit 1
  fi
fi

LOG="$(mktemp)"
PID=""
limpiar() {
  [ -n "$PID" ] && kill "$PID" 2>/dev/null
  command -v termux-wake-unlock >/dev/null && timeout 5 termux-wake-unlock >/dev/null 2>&1
  rm -f "$LOG"
}
trap limpiar EXIT INT TERM
command -v termux-wake-lock >/dev/null && { timeout 5 termux-wake-lock >/dev/null 2>&1 || true; }

python server.py --motor mpv "$@" > "$LOG" 2>&1 &
PID=$!
# espera (máx. 30 s) a que el servidor imprima su URL (con la clave si usas --red) y responda
URL=""
for _ in $(seq 1 60); do
  URL="$(grep -m1 -o 'http://127.0.0.1:[^ ]*' "$LOG")"
  [ -n "$URL" ] && curl -s -o /dev/null --max-time 2 "$URL" && break
  URL=""
  kill -0 "$PID" 2>/dev/null || { cat "$LOG"; exit 1; }
  sleep 0.5
done
if [ -n "$URL" ]; then
  command -v termux-open-url >/dev/null && { timeout 5 termux-open-url "$URL" || true; }
else
  echo "El servidor no respondió en 30 s; mira el registro:"
  cat "$LOG"
fi
tail -n +1 -f "$LOG" &
wait "$PID"
