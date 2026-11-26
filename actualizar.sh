#!/data/data/com.termux/files/usr/bin/bash
# Actualiza DJ IA (git pull sin pisar tus cambios) y sus dependencias de Python.
cd "$(dirname "$0")" || exit 1
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "Hay cambios locales sin guardar; no actualizo para no pisarlos."
  echo "Guárdalos (git stash) o descártalos (git checkout .) y vuelve a ejecutar: bash actualizar.sh"
  exit 1
fi
git pull --ff-only || { echo "No se pudo actualizar (¿sin conexión o ramas distintas?)."; exit 1; }
pip install --upgrade "yt-dlp[default]" ytmusicapi
python doctor.py
