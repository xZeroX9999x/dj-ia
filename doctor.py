"""Comprueba que DJ IA tiene todo lo necesario (solo biblioteca estándar).
Uso: python doctor.py [--motor navegador|mpv] [--json]   (sale con 0 si está lo obligatorio, 1 si no)"""
import importlib.util, json, os, shutil, sys

MPV_WINDOWS = r"C:\Program Files\MPV Player\mpv.exe"


def is_termux():
    return "com.termux" in os.environ.get("PREFIX", "")


def fix_command():
    return "bash instalar-termux.sh" if is_termux() else "pip install -r requirements.txt  (y instala ffmpeg y mpv si faltan)"


def check(motor=None):
    """Devuelve {"ok", "motor", "termux", "items": {nombre: {"ok", "required", "fix"}}}."""
    termux = is_termux()
    motor = motor or ("mpv" if termux else "navegador")
    pip = lambda pkg: "pkg install python-numpy" if termux and pkg == "numpy" else f'pip install "{pkg}"'
    mod = lambda name: importlib.util.find_spec(name) is not None
    exe = lambda name: shutil.which(name) is not None
    items = {
        "python": (sys.version_info >= (3, 10), True, "Instala Python 3.10 o superior" if not termux else "pkg install python"),
        "numpy": (mod("numpy"), True, pip("numpy")),
        "yt_dlp": (mod("yt_dlp"), True, pip("yt-dlp[default]")),
        "yt_dlp_ejs": (mod("yt_dlp_ejs"), False, pip("yt-dlp[default]") + " (sin esto YouTube Music puede fallar)"),
        "ytmusicapi": (mod("ytmusicapi"), True, pip("ytmusicapi")),
        "ffmpeg": (exe("ffmpeg"), True, "pkg install ffmpeg" if termux else "Instala ffmpeg y ponlo en el PATH (winget install ffmpeg)"),
        "mpv": (exe("mpv") or os.path.exists(MPV_WINDOWS), motor == "mpv", "pkg install mpv" if termux else "Instala mpv (https://mpv.io) o usa --mpv RUTA"),
        "node": (exe("node"), False, "pkg install nodejs-lts" if termux else "Instala Node.js (https://nodejs.org); mejora la reproducción de YouTube Music"),
    }
    if termux:
        items["termux-notification"] = (exe("termux-notification"), False, "pkg install termux-api e instala la app Termux:API desde F-Droid")
        items["termux-wake-lock"] = (exe("termux-wake-lock"), False, "pkg install termux-api termux-tools")
    out = {k: {"ok": bool(ok), "required": req, "fix": fix} for k, (ok, req, fix) in items.items()}
    return {"ok": all(v["ok"] for v in out.values() if v["required"]), "motor": motor, "termux": termux, "items": out}


def table(rep):
    lines = []
    for name, v in rep["items"].items():
        mark = "✓" if v["ok"] else "✗"
        kind = "obligatorio" if v["required"] else "opcional"
        lines.append(f"  {mark} {name:<20} {kind}" + ("" if v["ok"] else f"  -> {v['fix']}"))
    return "Comprobación de DJ IA (motor %s):\n%s" % (rep["motor"], "\n".join(lines))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    motor = argv[argv.index("--motor") + 1] if "--motor" in argv and argv.index("--motor") + 1 < len(argv) else None
    rep = check(motor)
    if "--json" in argv:
        print(json.dumps(rep, ensure_ascii=False))
    else:
        print(table(rep))
        print("Todo lo obligatorio está listo." if rep["ok"] else "Falta algo obligatorio: " + fix_command())
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
