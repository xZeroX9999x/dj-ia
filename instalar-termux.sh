#!/data/data/com.termux/files/usr/bin/bash
# Instala todo lo necesario para DJ IA en Termux (Android). Se puede ejecutar varias veces sin problema.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

echo "==> Actualizando e instalando paquetes de Termux"
pkg update -y
pkg install -y python python-numpy ffmpeg mpv nodejs-lts git termux-api termux-tools curl

echo "==> Instalando yt-dlp y ytmusicapi (numpy va por pkg, nunca por pip)"
pip install --upgrade "yt-dlp[default]" ytmusicapi

echo "==> Creando el atajo DJ-IA para Termux:Widget"
mkdir -p "$HOME/.shortcuts"
cat > "$HOME/.shortcuts/DJ-IA" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
cd "$DIR" && bash iniciar-termux.sh
EOF
chmod +x "$HOME/.shortcuts/DJ-IA"

echo "==> Comprobación final"
ESTADO=0
python "$DIR/doctor.py" || ESTADO=$?

echo
echo "Pasos manuales que quedan:"
echo " 1) Instala las apps 'Termux:API' y 'Termux:Widget' desde F-Droid (notificación con botones y atajo en la pantalla de inicio)."
echo " 2) Quita la optimización de batería de Termux (si no, Android puede cortar la música con la pantalla bloqueada)."
if [ -t 0 ]; then
  read -r -p "¿Abrir ahora los ajustes de batería? [s/N] " R || R=""
  case "$R" in [sS]*) am start -a android.settings.IGNORE_BATTERY_OPTIMIZATION_SETTINGS >/dev/null 2>&1 || true ;; esac
fi
echo " 3) Arranca con:  bash iniciar-termux.sh   (o el atajo DJ-IA de Termux:Widget)"
exit "$ESTADO"
