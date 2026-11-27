"""Arranque del servidor dentro de la APK (Chaquopy). Los demás .py se copian desde la raíz del repo al compilar."""
import os, sys, threading


def start(home, port):
    os.environ.setdefault("HOME", home)
    os.environ["XDG_CACHE_HOME"] = os.path.join(home, "cache")  # caché de yt-dlp en un sitio escribible
    sys.argv = ["server.py", "--puerto", str(port), "--motor", "navegador"]
    import server
    threading.Thread(target=server.main, daemon=True).start()
