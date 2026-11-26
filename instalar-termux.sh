#!/data/data/com.termux/files/usr/bin/bash
# Instala lo necesario para DJ IA en Termux (Android).
set -e
pkg update -y
pkg install -y python python-numpy ffmpeg mpv termux-api git curl
pip install yt-dlp ytmusicapi
echo
echo "Listo. Pasos que faltan (a mano):"
echo " 1) Instala también la app 'Termux:API' desde F-Droid (da la notificación con botones Pausa y Siguiente)."
echo " 2) En Ajustes de Android, desactiva la optimización de batería para Termux (si no, el sistema puede cortar la música)."
echo " 3) Arranca con:  bash iniciar-termux.sh"
