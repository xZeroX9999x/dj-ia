import argparse, base64, hmac, json, os, random, re, secrets, shutil, signal, socket, subprocess, sys, tempfile, threading, time
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import html
import urllib.request

import numpy as np
import yt_dlp

import brain
import doctor
from engine import HARD_GENRES, termux_call, ydl_opts

BASE = Path(__file__).parent
# datos del usuario fuera del código: en la APK, la carpeta del programa se reemplaza al actualizar
DATA_DIR = Path(os.environ.get("DJIA_DATA") or BASE / "data")
GENRES = json.loads((BASE / "genres.json").read_text(encoding="utf-8"))
FLAT = {k: v for sec in GENRES.values() for k, v in sec.items()}
# "Original Mix" / "Extended Mix" son pistas sueltas, no sesiones
MIX_RE = re.compile(r"\b((?<!original )(?<!extended )mix|megamix|set|live at|podcast|radio ?show|year ?mix|full album|album completo|compilation|hours?)\b")
CACHE, LOCK, TTL = {}, threading.Lock(), 30 * 60


JUNK_WORDS = [
    "reaction", "reacting", "react", r"top \d+", "tutorial", "lesson", "review", "ranking", "playlist",
    "best of", "how to", "guitar cover", "drum cover", "bass cover", "karaoke", "slowed", "sped up",
    "nightcore", "8d", "1 hour", "10 hours", "interview", "documentary", "behind the scenes", "unboxing",
    "versión de", "version of", "mixtape", "type beat", "trailer", "gameplay", "gaming", "game", "episode",
    "prime video", "netflix", "explained", "megamashup", "película", "pelicula", "movie", "flps?",
    "sample pack", "presets?", "teaser", "fnf", "style sounds",
]
JUNK_RE = re.compile(r"\b(" + "|".join(JUNK_WORDS) + r")\b")


def artist_ok(track, cfg):
    # sin include, el artista debe ser el uploader, abrir el título o ser remixer
    title = track["title"].lower()
    up = " ".join(re.sub(r"- topic$|\bofficial\b", "", track["uploader"].lower()).split())
    for a in cfg.get("artists", []):
        a = a.lower()
        e = re.escape(a)
        if (a in [x.strip() for x in up.split(",")] or re.match(e + r"\s*(-|–|&|,|x\b|ft\.?\b|feat\.?\b|vs\.?\b)", title)
                or re.search(r"[\(\[][^)\]]*\b" + e + r"\s+(remix|bootleg|edit|rework|flip)\b", title)):
            return True
    return False


def mark_country(track, cfg):
    """Marca country ('CL'|'AR') si el uploader o el título (en posición de artista) coincide con un artista destacado del género."""
    for code, names in (cfg.get("featured") or {}).items():
        if artist_ok(track, {"artists": names}):
            track["country"] = code
            break
    return track


def has(text, w):  # la frase debe empezar en límite de palabra: "toska" no cuenta como "ska"
    return re.search(r"(?<![a-z0-9])" + re.escape(w), text) is not None


def term_hit(text, t):  # t: string, o lista de strings que deben aparecer todos
    return all(has(text, w) for w in ([t] if isinstance(t, str) else t))


def track_text(track):
    return (track["title"] + " " + track["uploader"] + " " + " ".join(track.get("tags", []))).lower()


def excluded(track, cfg):  # exclude aplica salvo que algún término de allow coincida
    text = track_text(track)
    if any(term_hit(text, t) for t in cfg.get("allow", [])):
        return False
    return any(term_hit(text, t) for t in cfg["exclude"])


def keep(track, cfg, curated=False):
    """curated=True (Bandcamp elegido por el usuario): sin include/exclude, pero sí junk, mix y duración si es conocida."""
    text = track_text(track)
    d = track.get("duration")
    if d is None and track.get("verified"):  # sin duración conocida: se comprueba en el cliente
        pass
    elif not d or not 90 <= d <= (cfg or {}).get("max_duration", 660):
        return False
    if not curated:
        allowed = any(term_hit(text, t) for t in cfg.get("allow", []))  # allow: incluye e ignora exclude
        if not (allowed or any(term_hit(text, t) for t in cfg["include"]) or artist_ok(track, cfg)):
            return False
        if not allowed and any(term_hit(text, t) for t in cfg["exclude"]):
            return False
    return not (MIX_RE.search(text) or JUNK_RE.search(text))


def norm_title(t):
    return " ".join(re.sub(r"[\(\[].*?[\)\]]", " ", t.lower()).split())


def search(q, n=15):
    try:
        opts = ydl_opts(extract_flat=True, skip_download=True, noplaylist=True)
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"scsearch{n}:{q}", download=False)
        out = []
        for e in (info or {}).get("entries") or []:
            url = e and e.get("id") and (e.get("webpage_url") or e.get("url"))
            if not url:
                continue
            out.append({"source": "soundcloud", "id": str(e["id"]), "title": e.get("title") or "",
                        "uploader": e.get("uploader") or e.get("channel") or "",
                        "duration": int(e.get("duration") or 0), "url": url})
        return out
    except Exception as ex:
        print(f"error buscando {q}: {ex}", file=sys.stderr)
        LAST_ERR[0] = f"SoundCloud: {type(ex).__name__}: {ex}"[:300]
        return []


LAST_ERR = [""]  # último fallo de búsqueda: se muestra al usuario si un género no devuelve nada
_YTM, _YTM_LOCK = None, threading.Lock()


def ytm():
    global _YTM
    with _YTM_LOCK:
        if _YTM is None:
            import requests
            from ytmusicapi import YTMusic

            class Timed(requests.Session):  # ytmusicapi no pone timeout: una conexión colgada colgaba toda la búsqueda
                def request(self, *a, **k):
                    k.setdefault("timeout", 20)
                    return super().request(*a, **k)
            _YTM = YTMusic(requests_session=Timed())
        return _YTM


def ytm_entry(s, seed_artist=None, seed_id=None):
    """Canción de YouTube Music -> pista normalizada; None si seed_artist no figura entre sus artistas
    (o, con seed_id, si ninguno es ese canal: separa artistas homónimos, p. ej. Sylence hardstyle vs Sylence rapero)."""
    names = [a["name"] for a in s.get("artists") or [] if a.get("name")]
    if seed_artist and seed_artist.lower() not in [n.lower() for n in names]:
        return None
    if seed_id and seed_id not in [a.get("id") for a in s.get("artists") or []]:
        return None
    vid = s.get("videoId")
    if not vid or not s.get("title"):
        return None
    return {"source": "ytmusic", "id": vid, "title": s["title"], "uploader": ", ".join(names),
            "duration": int(s.get("duration_seconds") or 0), "url": f"https://music.youtube.com/watch?v={vid}"}


def search_ytm(q, n, seed_artist=None, seed_id=None):
    try:
        return [t for s in ytm().search(q, filter="songs", limit=n) if (t := ytm_entry(s, seed_artist, seed_id))]
    except Exception as ex:
        print(f"error buscando ytmusic {q}: {ex}", file=sys.stderr)
        LAST_ERR[0] = f"YouTube Music: {type(ex).__name__}: {ex}"[:300]
        return []


BC_URL = re.compile(r"^https://[a-z0-9-]+\.bandcamp\.com/track/[A-Za-z0-9_-]+$")
BC_PAGE = re.compile(r"^https://[a-z0-9-]+\.bandcamp\.com(/music|/album/[A-Za-z0-9_-]+|/track/[A-Za-z0-9_-]+)?/?$")
BC_PAGES = {}  # url -> (ts, pistas)


def bc_info(url):
    """Detalle de una pista de Bandcamp con yt-dlp (stream mp3 fresco, duración, tags)."""
    with yt_dlp.YoutubeDL(ydl_opts(skip_download=True, noplaylist=True)) as y:
        info = y.extract_info(url, download=False)
    fm = [f for f in info.get("formats") or [] if f.get("url")]
    return {"stream": fm[-1]["url"] if fm else info.get("url"), "duration": int(info.get("duration") or 0),
            "tags": [str(t).lower() for t in info.get("tags") or []]}


def bc_expand(url):
    """Pistas de una página de artista/sello, un álbum o una pista de Bandcamp (curado por el usuario, sin buscador)."""
    with LOCK:
        c = BC_PAGES.get(url)
    if c and time.time() - c[0] < TTL:
        return c[1]

    def flat(u):
        with yt_dlp.YoutubeDL(ydl_opts(skip_download=True, extract_flat=True)) as y:
            return y.extract_info(u, download=False)
    info = flat(url)
    ents = info.get("entries") or [info]
    urlof = lambda e: (e.get("webpage_url") or e.get("url") or "").split("?")[0].rstrip("/")
    for a in [e for e in ents if "/album/" in urlof(e)][:6]:  # como mucho 6 álbumes, en serie
        try:
            ents = ents + (flat(urlof(a)).get("entries") or [])
        except Exception as ex:
            print(f"error en álbum bandcamp: {ex}", file=sys.stderr)
    host = (urlparse(url).hostname or "").split(".")[0]
    out, seen = [], set()
    for e in ents:
        u = urlof(e)
        slug = u.rsplit("/", 1)[-1]
        if not BC_URL.match(u) or u in seen:
            continue
        seen.add(u)
        dur = e.get("duration")
        t = {"source": "bandcamp", "id": slug, "title": e.get("title") or slug.replace("-", " ").title(),
             "uploader": e.get("uploader") or e.get("artist") or e.get("creator") or info.get("uploader") or host,
             "duration": int(dur) if dur else None, "url": u, "verified": True}
        if keep(t, None, curated=True):
            out.append(t)
    out = out[:150]
    with LOCK:
        BC_PAGES[url] = (time.time(), out)
    return out


def validate_page(s):
    """Página 0..8 como int, o None si no es válida."""
    try:
        p = int(s)
    except (TypeError, ValueError):
        return None
    return p if 0 <= p <= 8 else None


CLASSIC, MODERN = range(2005, 2017), range(2020, time.localtime().tm_year + 1)
YEAR_RE = re.compile(r"\b(20[0-3]\d)\b")


def artist_key(t):
    """Artista principal en minúsculas: lo de antes de " - " en el título, o el uploader."""
    parts = re.split(r"\s+[-–]\s+", t["title"], maxsplit=1)
    a = parts[0] if len(parts) == 2 else re.sub(r"- topic$", "", t["uploader"].lower())
    return re.split(r"\s*(?:&|,|\bx\b|\bft\.?|\bfeat\.?|\bvs\.?)\s+", a.lower().strip(), maxsplit=1)[0].strip()


def era_of(t, guess):
    # shortcut: sin año en el título se asume la época de la búsqueda ("sello + año"); mejorar con metadatos de año si hiciera falta
    m = YEAR_RE.search(t["title"])
    y = int(m.group(1)) if m else None
    return guess if y is None else "classic" if y in CLASSIC else "modern" if y in MODERN else None


def session_tracks(cfg, prev, per=5, n_classic=2):
    """Sesión DJ: etapas en orden de energía (BPM creciente); por etapa 2 clásicos + 3 modernos (40/60), sin repetir artista."""
    used = {artist_key(t) for t in prev}
    seen = {(t["source"], t["id"]) for t in prev}
    titles = {norm_title(t["title"]) for t in prev}
    jobs = []
    with ThreadPoolExecutor(16) as ex:
        for i, st in enumerate(cfg["stages"]):
            for q in random.sample(st["artists"], min(2, len(st["artists"]))) + [st["style"]]:
                for era, years in (("classic", CLASSIC), ("modern", MODERN)):
                    qy = f"{q} {random.choice(years)}"
                    jobs += [(i, era, ex.submit(search, qy, 15)), (i, era, ex.submit(search_ytm, qy, 15))]
        pools = [{"classic": [], "modern": []} for _ in cfg["stages"]]
        for i, era, f in jobs:
            for t in f.result():
                e = era_of(t, era)
                if e:
                    pools[i][e].append(t)
    out = []
    for st, pool in zip(cfg["stages"], pools):
        picked = {"classic": [], "modern": []}

        def take(era, n):
            for t in pool[era]:
                if len(picked[era]) >= n:
                    return
                k, tn, a = (t["source"], t["id"]), norm_title(t["title"]), artist_key(t)
                if k in seen or tn in titles or a in used or not keep(t, st):
                    continue
                seen.add(k), titles.add(tn), used.add(a)
                t["maxdur"], t["stage"] = st["max_duration"], st["name"]
                picked[era].append(t)
        for p in pool.values():
            random.shuffle(p)
        take("classic", n_classic)
        take("modern", per - n_classic)
        take("classic", per - len(picked["modern"]))  # si faltan modernos, completa con clásicos
        c, m = picked["classic"], picked["modern"]
        out += [x for pair in zip(m, c) for x in pair] + m[len(c):] + c[len(m):]  # alterna épocas dentro de la etapa
    return out


def get_tracks(genre, page=0):
    """Pistas de una página del género, junto con una parte de las canciones de Drive de ese género:
    se reparten entre las 9 páginas (0..8) para que suenen mezcladas con YouTube Music y SoundCloud."""
    res = _get_tracks(genre, page)
    mine = drive_for(genre)
    random.Random(f"{genre}{time.strftime('%Y%m%d')}").shuffle(mine)  # mismo orden en todas las páginas del día
    n = -(-len(mine) // 9)
    return res + mine[page * n:(page + 1) * n]


# --- Google Drive: carpetas compartidas por enlace; el cerebro (brain.py) decide el género de cada canción ---
DRIVE_FOLDER = re.compile(r"^https://drive\.google\.com/drive/(?:u/\d+/)?folders/([\w-]{20,})")
DRIVE_ID = re.compile(r"^[\w-]{20,80}$")
DRIVE_ENTRY = re.compile(r'<div class="flip-entry" id="entry-([\w-]+)".*?<a href="([^"]+)".*?<div class="flip-entry-title">(.*?)</div>', re.S)
AUDIO_EXT = {"mp3", "m4a", "aac", "ogg", "opus", "wav", "flac"}
DRIVE_FILE = DATA_DIR / "drive.json"
DRIVE_LOCK = threading.Lock()
DRIVE = {"folders": [], "tracks": {}, "artists": {}, "busy": "", "error": ""}  # artists: lo que enseñó el usuario


def drive_url(fid):
    return f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"


def drive_load():
    try:
        DRIVE.update(json.loads(DRIVE_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    DRIVE["busy"] = ""
    # carpeta por defecto (drive_folder.txt, fuera de git; en la APK la pone el workflow desde un secreto):
    # se conecta sola si no hay ninguna y el usuario no la quitó antes
    try:
        url = (BASE / "drive_folder.txt").read_text(encoding="utf-8").strip()
    except OSError:
        url = ""
    if DRIVE_FOLDER.match(url) and not DRIVE["folders"] and url not in DRIVE.setdefault("removed", []):
        DRIVE["folders"].append(url)


def drive_save():
    DRIVE_FILE.parent.mkdir(exist_ok=True)
    tmp = DRIVE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({k: DRIVE.get(k, []) for k in ("folders", "tracks", "artists", "removed")}, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, DRIVE_FILE)


def drive_list(folder_id):
    """Audios de una carpeta compartida por enlace y de sus subcarpetas: [(id, nombre)]."""
    # shortcut: lee la vista pública embebida de Drive (HTML, sin clave de API; el extractor de carpetas de yt-dlp
    # devuelve HTTP 400); si Google la cambia, pasar a la API de Drive con clave propia
    out, todo, seen = [], [folder_id], set()
    while todo and len(seen) < 200:  # tope de subcarpetas
        fid = todo.pop()
        seen.add(fid)
        req = urllib.request.Request(f"https://drive.google.com/embeddedfolderview?id={fid}", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as h:
            page = h.read().decode("utf-8", "replace")
        if "flip-entries" not in page:
            if fid == folder_id:
                raise RuntimeError("la carpeta no es pública")
            continue
        for eid, href, title in DRIVE_ENTRY.findall(page):
            name = html.unescape(title)
            if "/drive/folders/" in href:
                if eid not in seen:
                    todo.append(eid)
            elif name.rsplit(".", 1)[-1].lower() in AUDIO_EXT:
                out.append((eid, name))
    return out


def drive_track(fid, name):
    base = name.rsplit(".", 1)[0] if "." in name else name
    base = " ".join(re.sub(r"^\d{1,5}[\s._-]+", "", base).replace("_", " ").split())  # "01 - Artista - Tema" -> "Artista - Tema"
    parts = re.split(r"\s+[-–]\s+", base, maxsplit=1)
    return {"source": "gdrive", "id": fid, "title": base, "uploader": parts[0] if len(parts) == 2 else "Google Drive",
            "duration": None, "verified": True, "url": drive_url(fid), "genre": None, "by": None, "brain": None}


def drive_learned():
    return [(t["genre"], t["brain"]) for t in DRIVE["tracks"].values() if t["by"] == "tú" and t["brain"]]


def drive_classify():
    """Decide sin escuchar (nombre, luego artista) todo lo que no corrigió el usuario. Llamar con DRIVE_LOCK."""
    tracks = DRIVE["tracks"].values()
    known = set(brain.ARTISTS) | set(DRIVE["artists"]) | {
        a for t in tracks if t["uploader"] != "Google Drive" for a in brain.track_artists(t, ())}
    for t in tracks:
        t["artists"] = brain.track_artists(t, known)
        if t["by"] == "tú":
            continue
        g = brain.by_name(t, FLAT, keep)
        if g:
            t["genre"], t["by"] = g, "nombre"
            continue
        g = brain.by_artist(t["artists"], DRIVE["artists"])
        if g and g in FLAT and excluded(t, FLAT[g]):  # EDM de un artista hardstyle no entra en hardstyle por el artista
            g = None
        if g:
            t["genre"], t["by"] = g, "artista"
        elif t["by"] != "audio":
            t["genre"], t["by"] = None, None


def drive_scan(url):
    """Hilo: lista la carpeta y decide por nombre y artista (sin descargar audio)."""
    try:
        files = drive_list(DRIVE_FOLDER.match(url).group(1))
        with DRIVE_LOCK:
            if url not in DRIVE["folders"]:
                DRIVE["folders"].append(url)
            for fid, name in files:
                if fid not in DRIVE["tracks"]:
                    DRIVE["tracks"][fid] = dict(drive_track(fid, name), folder=url)
            ids = {fid for fid, _ in files}  # lo que se borró de Drive se olvida
            DRIVE["tracks"] = {k: t for k, t in DRIVE["tracks"].items() if t.get("folder") != url or k in ids}
            drive_classify()
            drive_save()
    except Exception as ex:
        with DRIVE_LOCK:
            DRIVE["error"] = f"No pude leer la carpeta (¿está compartida con «cualquier persona con el enlace»?): {ex}"[:300]
    finally:
        with DRIVE_LOCK:
            DRIVE["busy"] = ""


def drive_refresh():
    """Hilo: al arrancar y cada 6 h vuelve a leer las carpetas guardadas (canciones nuevas o borradas), sin pedir nada."""
    while True:
        for url in list(DRIVE["folders"]):
            with DRIVE_LOCK:
                if DRIVE["busy"]:
                    continue
                DRIVE["busy"] = "Actualizando tu carpeta de Drive…"
            drive_scan(url)
        time.sleep(6 * 3600)


def drive_listen():
    """Hilo: el cerebro escucha (descarga y analiza) las canciones que siguen sin género, una cada vez."""
    try:
        with DRIVE_LOCK:
            todo = [t for t in DRIVE["tracks"].values() if not t["by"] and not t.get("failed")]
        for i, t in enumerate(todo, 1):
            with DRIVE_LOCK:
                if DRIVE.get("stop"):
                    break
                DRIVE["busy"] = f"Escuchando {i}/{len(todo)}: {t['title']}"
            try:
                an = get_analysis("gdrive", t["id"], drive_url(t["id"]))
                feat = an.get("brain")
                with DRIVE_LOCK:
                    if not t["by"]:  # nadie la decidió mientras tanto
                        t["genre"], t["by"] = (brain.by_audio(feat, drive_learned()) if feat else None), "audio"
                    t["brain"], t["duration"] = feat, int(an.get("duration") or 0) or None
                    drive_save()
            except Exception as ex:
                print(f"drive {t['id']}: {ex}", file=sys.stderr)
                with DRIVE_LOCK:
                    t["failed"] = True
                    drive_save()
    finally:
        with DRIVE_LOCK:
            DRIVE["busy"], DRIVE["stop"] = "", False


def drive_for(genre):
    with DRIVE_LOCK:
        return [dict(t) for t in DRIVE["tracks"].values() if t["genre"] == genre and not t.get("failed")]


def drive_state():
    with DRIVE_LOCK:
        tr = sorted(DRIVE["tracks"].values(), key=lambda t: t["title"].lower())
        todo = Counter(t["artists"][0] for t in tr if not t["by"] and t.get("artists"))
        return {"folders": DRIVE["folders"], "busy": DRIVE["busy"], "error": DRIVE["error"],
                "artists_todo": todo.most_common(150),  # el usuario puede decidir un artista entero de una vez
                "tracks": [{"id": t["id"], "title": t["title"], "genre": t["genre"], "by": t["by"],
                            "failed": bool(t.get("failed")), "why": brain.explain(t["brain"])} for t in tr]}


def drive_control(d):
    """POST /api/drive. Acciones: agregar {url} · escuchar · parar · genero {id, genero} · artista {artista, genero} · quitar {url}.
    Devuelve un mensaje de error o None."""
    a = d.get("accion") if isinstance(d, dict) else None
    if a in ("agregar", "escuchar"):
        url = str(d.get("url") or "").strip()
        if a == "agregar" and not DRIVE_FOLDER.match(url):
            return "Enlace de carpeta de Google Drive no válido"
        with DRIVE_LOCK:
            if DRIVE["busy"]:
                return "Estoy ocupado con la carpeta; espera a que termine"
            DRIVE["busy"], DRIVE["error"] = ("Leyendo la carpeta…" if a == "agregar" else "Empezando a escuchar…"), ""
        if a == "agregar":
            threading.Thread(target=drive_scan, args=(url,), daemon=True).start()
        else:
            threading.Thread(target=drive_listen, daemon=True).start()
    elif a == "parar":
        with DRIVE_LOCK:
            DRIVE["stop"] = True
    elif a == "genero":
        g = d.get("genero")
        with DRIVE_LOCK:
            t = DRIVE["tracks"].get(str(d.get("id")))
            if not t or (g is not None and (g not in FLAT or "stages" in FLAT[g])):
                return "Canción o género no válido"
            t["genre"], t["by"] = g, ("tú" if g else None)
            if g and t.get("artists"):  # aprende el artista: sus otras canciones (no corregidas) lo siguen
                DRIVE["artists"][t["artists"][0]] = g
            drive_classify()
            drive_save()
    elif a == "artista":  # género de un artista entero (lo aprende para todas sus canciones no corregidas)
        g, art = d.get("genero"), brain.norm(str(d.get("artista") or ""))
        if not art or g not in FLAT or "stages" in FLAT[g]:
            return "Artista o género no válido"
        with DRIVE_LOCK:
            DRIVE["artists"][art] = g
            drive_classify()
            drive_save()
    elif a == "quitar":  # olvida la carpeta y sus canciones
        url = d.get("url")
        with DRIVE_LOCK:
            if url not in DRIVE["folders"]:
                return "Carpeta no encontrada"
            DRIVE["folders"].remove(url)
            DRIVE.setdefault("removed", []).append(url)  # no volver a conectarla sola
            DRIVE["tracks"] = {k: t for k, t in DRIVE["tracks"].items() if t.get("folder") != url}
            drive_save()
    else:
        return "Acción no válida"
    return None


# Búsquedas por página: artistas muestreados, presupuesto normal (s) y espera máxima si aún no hay resultados (s)
ART_PER_PAGE, SEARCH_BUDGET, SEARCH_MAX = 8, 40, 150


def collect(futs, budget=SEARCH_BUDGET, hard=SEARCH_MAX):
    """Pistas de las búsquedas que terminan en `budget` s; si aún no hay ninguna, espera hasta `hard` s a la primera que traiga algo."""
    found, pending, t0 = [], set(futs), time.time()
    while pending:
        left = (budget if found else hard) - (time.time() - t0)
        if left <= 0:
            break
        done, pending = wait(pending, timeout=left, return_when=FIRST_COMPLETED)
        for f in done:
            try:
                found += f.result()
            except Exception:
                pass
    return found


def _get_tracks(genre, page=0):
    key = (genre, page)
    with LOCK:
        c = CACHE.get(key)
        if c and time.time() - c[0] < TTL:
            res = list(c[1])
            if "stages" not in FLAT[genre]:  # la sesión DJ ya viene en orden de energía
                random.shuffle(res)
            return res
    cfg = FLAT[genre]
    # una página N solo devuelve lo nuevo respecto a las páginas anteriores (suelen estar en caché)
    prev = [t for p in range(page) for t in get_tracks(genre, p)]
    seen = {(t["source"], t["id"]) for t in prev}
    titles = {norm_title(t["title"]) for t in prev}
    if "stages" in cfg:
        res = session_tracks(cfg, prev)
        with LOCK:
            CACHE[key] = (time.time(), res)
        return list(res)
    arts, nm = cfg.get("artists", []), cfg["name"]
    # cada página busca otros artistas al azar; el filtro keep() sigue usando la lista completa de cfg
    arts = random.sample(arts, min(ART_PER_PAGE, len(arts)))
    if page == 0:
        qs, aq = list(cfg["queries"]), [(v, a) for a in arts for v in (f"{a} {nm}", a)]
    elif page % 2:
        qs, aq = [v for q in cfg["queries"][:2] for v in (f"{q} 2024", f"{q} remix")], [(f"{a} {nm}", a) for a in arts]
    else:
        qs, aq = list(cfg["queries"]), [(v, a) for a in arts for v in (f"{a} new", f"{a} remix")]
    ex = ThreadPoolExecutor(16)
    futs = [ex.submit(search, q, 15 + 10 * page) for q in qs] + [ex.submit(search, q, 10 + 8 * page) for q, _ in aq]
    # YouTube Music (solo canciones de audio oficial): por query y por artista (solo canciones de ese artista)
    futs += [ex.submit(search_ytm, q, 20 + 10 * page) for q in qs]
    ids = cfg.get("artist_ids", {})  # canal exacto de YouTube Music para artistas con homónimos
    futs += [ex.submit(search_ytm, a, 10 + 5 * page, a, ids.get(a)) for a in dict.fromkeys(a for _, a in aq)]
    found = collect(futs)
    ex.shutdown(wait=False, cancel_futures=True)
    # misma canción en varias versiones (norm_title igual): gana Extended/Original Mix sobre Radio Edit
    found.sort(key=lambda t: not re.search(r"\b(extended|original) mix\b", t["title"].lower()))
    res = []
    for t in found:
        k, tn = (t["source"], t["id"]), norm_title(t["title"])
        if k in seen or tn in titles or not keep(t, cfg) or (genre in HARD_GENRES and k in NOT_HARD):
            continue
        seen.add(k)
        titles.add(tn)
        if "max_duration" in cfg:
            t["maxdur"] = cfg["max_duration"]  # el cliente lo usa si la duración solo se conoce al cargar
        res.append(mark_country(t, cfg))
    random.shuffle(res)
    with LOCK:
        CACHE[key] = (time.time(), res)
    return list(res)


# --- Análisis de audio. Es un live-set, NO un descargador: el audio solo vive en memoria (o en un
# directorio temporal efímero si ffmpeg no puede leer el stream) y se descarta; a disco van solo números. ---
SR, FPS = 11025, 20
CACHE_DIR = Path(os.environ.get("DJIA_CACHE") or BASE / "cache") / "analysis"
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
SEM, KEYLOCKS = threading.Semaphore(2), {}
FFMPEG = ["ffmpeg", "-nostdin", "-loglevel", "error"]
FF_OUT = ["-t", "660", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]


def validate(source, vid, url):
    """URL a analizar, o None si la petición no es válida (anti-SSRF)."""
    if source == "gdrive" and DRIVE_ID.match(vid or ""):
        return drive_url(vid)
    if source == "ytmusic" and YT_ID.match(vid or ""):
        return f"https://www.youtube.com/watch?v={vid}"
    if source == "bandcamp" and SAFE_ID.match(vid or "") and BC_URL.match(url or ""):
        return url
    if source == "soundcloud" and SAFE_ID.match(vid or "") and (url or "").startswith(
            ("https://soundcloud.com/", "https://api.soundcloud.com/")):
        return url
    return None


def tempo_beats(pcm, sr, hint=None):
    """BPM y rejilla de beats con una envolvente de onset de graves (40-150 Hz) a ~100 fps; la de 20 fps (visual) no cambia."""
    n, hop = 512, sr // 100
    fps = sr / hop
    nf = (len(pcm) - n) // hop + 1
    if nf < 200:
        return 0.0, []
    win, bw = np.hanning(n).astype(np.float32), sr / n
    lo = int(np.ceil(40 / bw))
    hi = max(lo + 1, int(150 / bw) + 1)
    bass = np.empty(nf, dtype=np.float32)
    for s in range(0, nf, 4000):  # por trozos para no gastar memoria
        e = min(nf, s + 4000)
        fr = pcm[np.arange(n)[None, :] + hop * np.arange(s, e)[:, None]] * win
        bass[s:e] = np.abs(np.fft.rfft(fr, axis=1))[:, lo:hi].sum(1)
    o = np.convolve(np.maximum(0, np.diff(bass, prepend=bass[0])), [.25, .5, .25], "same")
    if o.max() <= 0:
        return 0.0, []
    oc = o - o.mean()
    ac = np.fft.irfft(np.abs(np.fft.rfft(oc, 2 * len(oc))) ** 2)[:len(oc)]
    lmin, lmax = 60 * fps / 230, 60 * fps / 60  # lags de 230 a 60 BPM
    bp = lambda lag: 60 * fps / lag

    def peak(a, b):  # pico de la autocorrelación entre los lags a..b, con interpolación parabólica
        a, b = max(1, int(np.floor(a))), min(int(np.ceil(b)), len(ac) - 2)
        if b < a:
            return None
        i = a + int(np.argmax(ac[a:b + 1]))
        y0, y1, y2 = ac[i - 1], ac[i], ac[i + 1]
        den = y0 - 2 * y1 + y2
        return i + (0.5 * (y0 - y2) / den if den < 0 else 0.0), y1
    g = peak(lmin, lmax)
    if not g:
        return 0.0, []
    best = g
    hints = [h for h in (hint if isinstance(hint, (list, tuple)) else [hint]) if h]
    if hints:  # por cada hint (número o lista): pico solo en [0.85, 1.2] x h (y las candidatas x2 y /2 si caen ahí); gana la de mayor autocorrelación
        cands = []
        for h in hints:
            p = peak(max(lmin, 60 * fps / (1.2 * h)), min(lmax, 60 * fps / (0.85 * h)))
            if p:
                cands.append(p)
            for c in (2 * bp(g[0]), bp(g[0]) / 2):
                if 0.85 * h <= c <= 1.2 * h:
                    p = peak(60 * fps / c - 2, 60 * fps / c + 2)
                    if p:
                        cands.append(p)
        if len(hints) > 1 and cands:  # con varios hints se suma la autocorrelación a 4 beats (un compás): evita el 2/3 del tempo en patrones sincopados
            def score(p):
                q = peak(4 * p[0] * 0.97, 4 * p[0] * 1.03)
                return p[1] + (q[1] if q else 0)
            best = max(cands, key=score)
        else:
            best = max(cands, key=lambda p: p[1]) if cands else g
    elif bp(g[0]) > 180:  # sin hint se prefiere 70-180: si pasa de 180, se compara con la mitad
        h = peak(2 * g[0] - 3, 2 * g[0] + 3)
        if h and h[1] > g[1]:
            best = h
    elif bp(g[0]) < 100:  # pico lento: si el doble tempo pesa casi igual, gana el rápido (empate típico de bombo 4x4)
        h = peak(g[0] / 2 - 2, g[0] / 2 + 2)
        if h and h[1] >= 0.85 * g[1]:
            best = h
    L = best[0]
    p4 = peak(4 * L * 0.97, 4 * L * 1.03)  # refina con el 4.º múltiplo: el error de cuantización se divide entre 4
    if p4 and p4[1] > 0.3 * best[1]:
        L = p4[0] / 4
    # rejilla de beats: periodo fijo y la fase que mejor encaja con los onsets
    ks = np.arange(int(len(o) / L) + 2)

    def grid(ph):
        ix = np.round(ph + ks * L).astype(int)
        return ix[ix < len(o)]
    ph = max(range(int(np.ceil(L))), key=lambda p: o[grid(p)].sum())
    ix = grid(ph)
    # sin bombo (breakdowns): graves suavizados (~2 s) por debajo del 35 % de su percentil 90 -> sin beats
    k = int(2 * fps)
    bs = np.convolve(bass, np.ones(k) / k, "same")
    ix = ix[bs[ix] >= 0.35 * np.percentile(bs, 90)]
    return round(float(bp(L)), 1), [round(float(i) / fps, 3) for i in ix]


def analyze(pcm, sr, hint=None):
    pcm = np.asarray(pcm, dtype=np.float32)
    total, n, hop = len(pcm), 1024, sr // FPS
    if total < n:
        pcm = np.pad(pcm, (0, n - total))
    nf = (len(pcm) - n) // hop + 1
    frames = pcm[np.arange(n)[None, :] + hop * np.arange(nf)[:, None]] * np.hanning(n).astype(np.float32)
    spec = np.abs(np.fft.rfft(frames, axis=1))
    bw = sr / n
    edges = np.geomspace(40, 5000, 33) / bw
    bands = np.log1p(np.stack([spec[:, int(a):max(int(a) + 1, int(b))].mean(1) for a, b in zip(edges[:-1], edges[1:])], 1))
    bands = np.clip(bands / max(np.percentile(bands, 98), 1e-9), 0, 1)
    rms = np.sqrt((frames ** 2).mean(1))
    rms = np.clip(rms / max(np.percentile(rms, 98), 1e-9), 0, 1)
    # onsets de graves (40-150 Hz)
    lo = int(40 / bw)
    bass = spec[:, lo:max(lo + 1, int(150 / bw) + 1)].sum(1)
    bpm, beats = tempo_beats(pcm, sr, hint)
    # inicio/fin musicales: rms y graves suavizados (~2 s) por encima de su umbral durante >= 3 s
    k2 = np.ones(2 * FPS) / (2 * FPS)
    rs, bsm = np.convolve(rms, k2, "same"), np.convolve(bass, k2, "same")
    ok = (rs > 0.4 * np.percentile(rs, 90)) & (bsm > 0.25 * np.percentile(bsm, 90))
    dd = np.diff(np.r_[0, ok.astype(int), 0])
    runs = [(a, b) for a, b in zip(np.flatnonzero(dd == 1), np.flatnonzero(dd == -1)) if b - a >= 3 * FPS]
    dur = total / sr
    start = min(runs[0][0] / FPS, 90.0) if runs else 0.0
    end = min(dur, max(runs[-1][1] / FPS, dur - 120)) if runs else dur
    seg = len(pcm) // 400
    w = np.abs(pcm[:seg * 400]).reshape(400, seg).max(1)
    b64 = lambda a: base64.b64encode((a * 255).astype(np.uint8).tobytes()).decode()
    feat = brain.features(pcm[:total], sr, bpm)
    return {"fps": FPS, "duration": round(total / sr, 1), "bpm": round(float(bpm), 1), "beats": beats,
            "start": round(float(start), 1), "end": round(float(end), 1),
            "bands": b64(bands), "rms": b64(rms), "wave": [int(v) for v in w / max(w.max(), 1e-9) * 255],
            "brain": feat, "hard": brain.is_hard(feat), "loud": brain.loudness(pcm[:total], sr)}


def _pcm(args):
    p = subprocess.run(args, capture_output=True, timeout=120)  # al vencer el timeout, run() mata el proceso
    if p.returncode or not p.stdout:
        raise RuntimeError("ffmpeg: " + (p.stderr.decode(errors="replace")[-200:] or "sin salida"))
    return np.frombuffer(p.stdout[:len(p.stdout) // 4 * 4], dtype="<f4")


def decode(url):
    try:
        with yt_dlp.YoutubeDL(ydl_opts(format="bestaudio/best", skip_download=True, noplaylist=True)) as y:
            info = y.extract_info(url, download=False)
        hdr = "".join(f"{k}: {v}\r\n" for k, v in (info.get("http_headers") or {}).items())
        return _pcm(FFMPEG + ["-headers", hdr, "-i", info["url"]] + FF_OUT)
    except Exception as ex:
        print(f"decodificación directa falló ({ex}); usando directorio temporal", file=sys.stderr)
    with tempfile.TemporaryDirectory() as d:  # se borra siempre al salir
        with yt_dlp.YoutubeDL(ydl_opts(format="bestaudio/best", noplaylist=True,
                                       outtmpl=os.path.join(d, "a.%(ext)s"))) as y:
            y.download([url])
        return _pcm(FFMPEG + ["-i", os.path.join(d, os.listdir(d)[0])] + FF_OUT)


AN_VER, CACHE_MAX = "_v8.json", 300 * 1024 * 1024  # tope de la caché de análisis: 300 MB
# en HARD_GENRES (kick 4x4 de hardstyle) el cerebro descarta lo que no lo tiene (rap de un homónimo, etc.)
# shortcut: en memoria; tras reiniciar se rellena al volver a leer el análisis cacheado de cada pista
NOT_HARD = set()  # (source, id) cuyo audio no tiene kick de hardstyle


def cache_prune(limit=CACHE_MAX):
    """Borra análisis de versiones viejas y, si la caché pasa del tope, los menos usados primero."""
    try:
        files = list(CACHE_DIR.glob("*.json"))
    except OSError:
        return
    keep = []
    for p in files:
        try:
            if p.name.endswith(AN_VER):
                st = p.stat()
                keep.append((st.st_mtime, st.st_size, p))
            else:
                p.unlink()
        except OSError:
            pass
    total = sum(s for _, s, _ in keep)
    for _, s, p in sorted(keep, key=lambda x: x[0]):  # el más antiguo (menos usado) primero
        if total <= limit:
            break
        try:
            p.unlink()
            total -= s
        except OSError:
            pass


def get_analysis(source, vid, url, hint=0):
    f = CACHE_DIR / f"{source}_{vid}{AN_VER}"
    with KEYLOCKS.setdefault(f.name, threading.Lock()):
        if f.exists():
            try:
                os.utime(f)  # marca de uso: el tope borra primero lo que no suena hace tiempo
                return remember_hard(source, vid, json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass  # borrado por el tope entretanto o corrupto: se vuelve a analizar
        with SEM:
            res = analyze(decode(url), SR, hint)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(res), encoding="utf-8")  # solo números, nunca audio
    cache_prune()
    return remember_hard(source, vid, res)


def remember_hard(source, vid, res):
    if res.get("hard") is False and source in ("soundcloud", "ytmusic"):
        NOT_HARD.add((source, vid))
    return res


TOKEN, ENGINE, MOTOR = None, None, "navegador"  # token (solo con --red), motor mpv y nombre del motor
ACCIONES = {"genero", "siguiente", "pausa", "master", "crossfade", "cruce", "fader", "trim", "kill", "play", "cue", "tempo",
            "sync", "seek", "bandcamp"}
POR_DECK = {"fader", "trim", "kill", "play", "cue", "tempo", "sync", "seek"}
RANGOS = {"master": (0, 100), "crossfade": (0, 15), "cruce": (0, 1), "fader": (0, 1), "trim": (0, 1.5), "tempo": (0.5, 2.0), "seek": (0, 4000)}


def check_token(expected, got):
    return bool(expected) and hmac.compare_digest(str(expected).encode(), str(got or "").encode())


def validate_control(d):
    """None si la orden de /api/control es válida; si no, el motivo (se responde 400)."""
    if not isinstance(d, dict):
        return "JSON no válido"
    a, v = d.get("accion"), d.get("valor")
    if a not in ACCIONES:
        return "acción desconocida"
    if a in POR_DECK and d.get("deck") not in ("A", "B"):
        return "deck no válido"
    num = isinstance(v, (int, float)) and not isinstance(v, bool)
    if a in RANGOS and not (num and RANGOS[a][0] <= v <= RANGOS[a][1]):
        return f"valor fuera de rango para {a}"
    if a == "kill" and not isinstance(v, bool):
        return "kill necesita true o false"
    if a == "genero" and v not in FLAT:
        return "género desconocido"
    if a == "bandcamp":
        if d.get("genero") not in FLAT:
            return "género desconocido"
        if not (isinstance(v, list) and len(v) <= 20 and all(isinstance(x, str) and BC_PAGE.match(x) for x in v)):
            return "URLs de Bandcamp no válidas"
    return None


def lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))  # UDP: no envía nada, solo elige la interfaz
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def find_mpv(arg=None):
    if arg:
        return arg if os.path.exists(arg) else None
    return shutil.which("mpv") or next((p for p in (r"C:\Program Files\MPV Player\mpv.exe",) if os.path.exists(p)), None)


def make_notifier(port):
    """Notificación persistente de Termux con botones Pausa y Siguiente; None si termux-api no está."""
    exe = shutil.which("termux-notification")
    if not exe:
        return None
    base = f"http://127.0.0.1:{port}/api/control" + (f"?k={TOKEN}" if TOKEN else "")
    act = lambda a: f"curl -s -X POST -H 'Content-Type: application/json' -d '{{\"accion\":\"{a}\"}}' '{base}'"

    def notify(title):
        if title is None:
            args = [shutil.which("termux-notification-remove") or "termux-notification-remove", "7"]
        else:
            args = [exe, "--id", "7", "--ongoing", "--title", "DJ IA", "--content", title,
                    "--button1", "Pausa", "--button1-action", act("pausa"), "--button2", "Siguiente", "--button2-action", act("siguiente")]
        termux_call(args)  # en un hilo, con timeout de 5 s y sin reintentos si falla
    return notify


def analysis_for(track, hint):
    url = validate(track.get("source"), track.get("id"), track.get("url"))
    if not url:
        return None
    try:
        return get_analysis(track["source"], track["id"], url, hint or 0)
    except Exception as ex:
        print(f"análisis {track.get('id')}: {ex}", file=sys.stderr)
        return None


class H(BaseHTTPRequestHandler):
    _cookie = False

    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if self._cookie:
            self.send_header("Set-Cookie", f"djk={TOKEN}; HttpOnly; SameSite=Strict; Path=/")
        self.end_headers()
        self.wfile.write(body)

    def js(self, code, obj):
        self.send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def authorized(self, u):
        if TOKEN is None:
            return True
        if check_token(TOKEN, (parse_qs(u.query).get("k") or [""])[0]):
            self._cookie = True
            return True
        ck = SimpleCookie(self.headers.get("Cookie") or "")
        return "djk" in ck and check_token(TOKEN, ck["djk"].value)

    def unauthorized(self):
        self.send(401, "<!doctype html><meta charset=utf-8><h1>Falta la clave</h1><p>Abre la URL completa que muestra el servidor (con ?k=...).</p>".encode("utf-8"), "text/html; charset=utf-8")

    def do_POST(self):
        u = urlparse(self.path)
        if not self.authorized(u):
            return self.unauthorized()
        if u.path not in ("/api/control", "/api/drive"):
            return self.js(404, {"error": "No encontrado"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            d = json.loads(self.rfile.read(min(n, 8192)) or b"null")
        except (ValueError, OSError):
            return self.js(400, {"error": "JSON no válido"})
        if u.path == "/api/drive":
            err = drive_control(d)
            return self.js(400, {"error": err}) if err else self.js(200, drive_state())
        err = validate_control(d)
        if err:
            return self.js(400, {"error": err})
        if MOTOR != "mpv":
            return self.js(400, {"error": "el motor actual no es mpv"})
        try:
            ENGINE.control(d)
        except Exception as ex:
            return self.js(502, {"error": str(ex)})
        self.js(200, {"ok": True})

    def do_GET(self):
        u = urlparse(self.path)
        if not self.authorized(u):
            return self.unauthorized()
        if u.path == "/api/motor":
            self.js(200, {"motor": MOTOR})
        elif u.path == "/api/estado":
            self.js(200, ENGINE.state() if MOTOR == "mpv" else {"motor": MOTOR})
        elif u.path == "/":
            self.send(200, (BASE / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif u.path == "/api/genres":
            self.js(200, GENRES)
        elif u.path == "/api/tracks":
            qs = parse_qs(u.query)
            g = (qs.get("genre") or [""])[0]
            if g not in FLAT:
                return self.js(400, {"error": f"Género desconocido: {g}"})
            page = validate_page((qs.get("page") or ["0"])[0])
            if page is None:
                return self.js(400, {"error": "Página no válida (0..8)"})
            tr = get_tracks(g, page)
            self.js(200, {"genre": g, "page": page, "tracks": tr, "more": page < 8, "error": None if tr else LAST_ERR[0] or None})
        elif u.path == "/api/stream":  # solo devuelve la URL fresca del stream; no hace de proxy ni descarga
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if q.get("source") != "bandcamp" or not BC_URL.match(q.get("url") or ""):
                return self.js(400, {"error": "Parámetros no válidos"})
            try:
                self.js(200, {"stream": bc_info(q["url"])["stream"]})
            except Exception as ex:
                self.js(502, {"error": str(ex)})
        elif u.path == "/api/bandcamp":  # pistas de una página de artista/sello que pega el usuario
            url = (parse_qs(u.query).get("url") or [""])[0]
            if not BC_PAGE.match(url):
                return self.js(400, {"error": "URL de Bandcamp no válida"})
            try:
                self.js(200, {"url": url, "tracks": bc_expand(url)})
            except Exception as ex:
                self.js(502, {"error": str(ex)})
        elif u.path == "/api/drive":
            self.js(200, drive_state())
        elif u.path == "/api/gdrive":  # puente de audio: Drive da 403 a <audio> incrustado en otra página
            fid = (parse_qs(u.query).get("id") or [""])[0]
            with DRIVE_LOCK:
                ok = DRIVE_ID.match(fid) and fid in DRIVE["tracks"]  # solo archivos de las carpetas añadidas
            if not ok:
                return self.js(404, {"error": "Canción de Drive desconocida"})
            hdr, sent = {"User-Agent": "Mozilla/5.0"}, False
            if self.headers.get("Range"):
                hdr["Range"] = self.headers["Range"]
            try:
                with urllib.request.urlopen(urllib.request.Request(drive_url(fid), headers=hdr), timeout=30) as r:
                    sent = True
                    self.send_response(r.status)
                    for k in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                        if r.headers.get(k):
                            self.send_header(k, r.headers[k])
                    self.end_headers()
                    shutil.copyfileobj(r, self.wfile, 64 * 1024)
            except (BrokenPipeError, ConnectionResetError):
                pass  # el reproductor cortó (salto o cambio de canción)
            except Exception as ex:
                print(f"gdrive {fid}: {ex}", file=sys.stderr)
                if not sent:
                    self.js(502, {"error": str(ex)})
        elif u.path == "/api/analysis":
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            url = validate(q.get("source"), q.get("id"), q.get("url"))
            if not url:
                return self.js(400, {"error": "Parámetros no válidos"})
            try:  # "90" o "90,140"
                hint = [float(x) for x in (q.get("hint") or "").split(",") if x.strip()] or 0
            except ValueError:
                hint = 0
            try:
                self.js(200, get_analysis(q["source"], q["id"], url, hint))
            except Exception as ex:
                self.js(502, {"error": str(ex)})
        else:
            self.js(404, {"error": "No encontrado"})

    def log_message(self, *a):
        pass


def main():
    global TOKEN, ENGINE, MOTOR
    ap = argparse.ArgumentParser(description="DJ IA: DJ automático por género")
    ap.add_argument("--puerto", type=int, default=8000)
    ap.add_argument("--red", action="store_true", help="escucha en la red local (Wi-Fi) y exige una clave")
    ap.add_argument("--motor", choices=["navegador", "mpv"], default="mpv" if "com.termux" in os.environ.get("PREFIX", "") else "navegador")
    ap.add_argument("--mpv", help="ruta de mpv (si no está en el PATH)")
    args = ap.parse_args()
    MOTOR = args.motor
    rep = doctor.check(MOTOR)
    if not rep["ok"]:  # falta algo obligatorio: tabla de comprobaciones y cómo arreglarlo
        print(doctor.table(rep))
        print("Arréglalo con:", doctor.fix_command())
    TOKEN = secrets.token_urlsafe(16) if args.red else None
    drive_load()
    threading.Thread(target=cache_prune, daemon=True).start()  # limpia análisis viejos al arrancar
    threading.Thread(target=drive_refresh, daemon=True).start()
    if MOTOR == "mpv":
        exe = find_mpv(args.mpv)
        if not exe:
            sys.exit("No encuentro mpv. Instálalo o indica la ruta con --mpv RUTA.")
        from engine import Engine
        ENGINE = Engine(exe, FLAT, get_tracks, bc_expand, analysis_for, make_notifier(args.puerto))
    httpd = ThreadingHTTPServer(("0.0.0.0" if args.red else "127.0.0.1", args.puerto), H)
    k = f"/?k={TOKEN}" if TOKEN else ""
    print(f"DJ IA (motor {MOTOR}) en http://127.0.0.1:{args.puerto}{k}")
    if args.red:
        print(f"En tu Wi-Fi: http://{lan_ip()}:{args.puerto}{k}")
    if threading.current_thread() is threading.main_thread():  # en la APK corre en un hilo
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if ENGINE:
            ENGINE.close()
        httpd.server_close()


if __name__ == "__main__":
    main()
