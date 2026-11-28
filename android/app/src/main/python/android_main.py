"""Arranque del servidor dentro de la APK (Chaquopy). Los demás .py se copian desde la raíz del repo al compilar."""
import os, sys, tempfile, threading


def decode(url):
    """Igual que server.decode, pero con los códecs de Android (AudioDecoder.java) en vez de ffmpeg."""
    import numpy as np
    import yt_dlp
    import server
    from java import jclass
    dec, Map = jclass("com.djia.app.AudioDecoder"), jclass("java.util.HashMap")
    pcm = lambda b: np.frombuffer(bytes(b), dtype="<f4")
    try:  # directo desde la URL (solo formatos http progresivos: MediaExtractor no lee HLS)
        with yt_dlp.YoutubeDL(server.ydl_opts(format="bestaudio[protocol^=http]", skip_download=True, noplaylist=True)) as y:
            info = y.extract_info(url, download=False)
        hdr = Map()
        for k, v in (info.get("http_headers") or {}).items():
            hdr.put(k, v)
        return pcm(dec.decode(info["url"], hdr, server.SR, 660))
    except Exception as ex:
        print(f"decodificación directa falló ({ex}); usando directorio temporal", file=sys.stderr)
    with tempfile.TemporaryDirectory() as d:  # se borra siempre al salir
        with yt_dlp.YoutubeDL(server.ydl_opts(format="bestaudio/best", noplaylist=True,
                                              outtmpl=os.path.join(d, "a.%(ext)s"))) as y:
            y.download([url])
        return pcm(dec.decode(os.path.join(d, os.listdir(d)[0]), None, server.SR, 660))


def start(home, port):
    os.environ.setdefault("HOME", home)
    os.environ["XDG_CACHE_HOME"] = os.path.join(home, "cache")  # caché de yt-dlp en un sitio escribible
    # historial, carpetas de Drive y lo aprendido: en files/ de la app, que sobrevive a las actualizaciones
    os.environ["DJIA_DATA"] = os.path.join(home, "data")
    os.environ["DJIA_CACHE"] = os.path.join(home, "cache")
    tmp = os.path.join(home, "tmp")
    os.makedirs(tmp, exist_ok=True)
    os.environ["TMPDIR"] = tempfile.tempdir = tmp
    sys.argv = ["server.py", "--puerto", str(port), "--motor", "navegador"]
    import server
    server.decode = decode  # get_analysis la busca en el módulo al llamarla
    threading.Thread(target=server.main, daemon=True).start()
