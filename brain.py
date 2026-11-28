"""Cerebro del DJ: decide el subgénero de una canción por su nombre, por su artista o, si no, por cómo suena
(BPM, breaks y drops).

Precisión del audio medida con validación cruzada sobre 43 temas reales: hardstyle vs hardcore 98 %, raw vs no-raw 85 %,
subgénero exacto (hardstyle / euphoric / rawstyle / rawphoric) 67 %. Por eso el nombre y el artista mandan y el usuario
puede corregir: cada corrección enseña el género de ese artista y es un ejemplo más para el audio (aprende)."""
import json
import re
import unicodedata
from pathlib import Path

import numpy as np


def norm(s):
    """Nombre de artista comparable: sin acentos ni puntos, en minúsculas ("Rebelión" = "rebelion", "Dr. Peacock" = "dr peacock")."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().replace(".", " ")
    return " ".join(s.split())


ARTISTS = {norm(k): v for k, v in json.loads((Path(__file__).parent / "artists.json").read_text(encoding="utf-8")).items()
           if not k.startswith("_")}
SPLIT_ART = re.compile(r"\s*(?:&|,|\bx\b|\bft\b\.?|\bfeat\b\.?|\bvs\b\.?|\band\b)\s+", re.I)


def track_artists(track, known):
    """Artistas de la canción (el principal primero). Sin "Artista - Tema", el artista conocido más largo al inicio."""
    if track["uploader"] != "Google Drive":
        return [a for a in (norm(x) for x in SPLIT_ART.split(track["uploader"])) if a]
    s = norm(track["title"]).replace(",", " ,")  # "A, B & C Tema": la coma no tapa al artista
    best = max((a for a in known if s.startswith(a + " ")), key=len, default=None)
    return [best] if best else []


def by_artist(artists, learned):
    """Género por el artista: primero lo que enseñó el usuario, luego artists.json."""
    for a in artists:
        g = learned.get(a) or ARTISTS.get(a)
        if g:
            return g
    return None

# referencias medidas con features() sobre temas conocidos: (género, bpm, acordes en breaks, brillo en drops)
REFS = [
    ("hardstyle", 145.9, 0.4087, 0.3635),  # FTS
    ("hardstyle", 150.0, 0.4815, 0.3797),  # Next Dimensional World (Qlimax Anthem 
    ("hardstyle", 150.0, 0.4706, 0.3336),  # Scrap Attack (Defqon.1 Anthem 2009)
    ("hardstyle", 148.0, 0.4507, 0.3657),  # Crump
    ("hardstyle", 145.0, 0.5733, 0.3024),  # Science & Religion (Qlimax Anthem 2005
    ("hardstyle", 141.0, 0.4048, 0.3496),  # Go Insane
    ("euphoric", 150.0, 0.6077, 0.3676),  # Imaginary (Radio Edit)
    ("euphoric", 150.0, 0.6281, 0.3657),  # Release (feat. David Spekter)
    ("euphoric", 150.1, 0.5946, 0.3709),  # Lose My Mind
    ("euphoric", 150.0, 0.5294, 0.4353),  # Jägermeister
    ("euphoric", 150.0, 0.4892, 0.4073),  # Our Church
    ("rawstyle", 157.1, 0.4424, 0.368),  # Deception (Radio Edit)
    ("rawstyle", 155.1, 0.5549, 0.4361),  # Rise of Rejecta
    ("rawstyle", 155.0, 0.5357, 0.4082),  # Devil In Disguise (feat. ÆLINN)
    ("rawphoric", 150.0, 0.4386, 0.3808),  # The Project
    ("rawphoric", 160.0, 0.4859, 0.4863),  # Rise From The Void
    ("rawphoric", 150.0, 0.6032, 0.3617),  # Black Mirror Society
    ("rawphoric", 160.0, 0.4156, 0.3711),  # Confronting Violence
    ("rawstyle", 160.0, 0.4758, 0.4441),  # Face Rocker
    ("rawstyle", 156.0, 0.432, 0.3696),  # Gucci Boii
    ("rawstyle", 160.0, 0.4155, 0.337),  # Never Surrender
    ("rawstyle", 155.0, 0.449, 0.3694),  # YES!
    ("rawstyle", 157.5, 0.418, 0.3859),  # Blazing (Live)
    ("rawstyle", 155.0, 0.4978, 0.4146),  # Day For Night
    ("rawphoric", 154.9, 0.656, 0.4919),  # Still Happy
    ("rawphoric", 155.0, 0.6856, 0.4806),  # Golden Hour
    ("rawstyle", 160.0, 0.4096, 0.4185),  # Don't Rip My Kick B*tch
    ("rawstyle", 160.1, 0.4231, 0.4838),  # The Rebellion
    ("rawphoric", 150.0, 0.6617, 0.4216),  # Dead To Life (feat. Krigarè)
    ("rawphoric", 155.0, 0.5991, 0.3946),  # Rawfare
    ("rawphoric", 160.0, 0.4538, 0.4868),  # Raw Resurgence (Official Supremacy 202
    ("euphoric", 155.0, 0.5643, 0.4289),  # We Are The Storm
    ("euphoric", 150.0, 0.615, 0.3884),  # Inception
]
# orden de prioridad al decidir por el nombre: lo más específico primero (rawphoric antes que rawstyle, etc.)
NAME_ORDER = ["rawphoric", "euphoric", "rawstyle", "hardstyle", "uptempo", "terror", "frenchcore", "industrial",
              "happyhardcore", "hardcore", "jumpstyle", "hardtechno"]
AUDIO_GENRES = ("hardstyle", "euphoric", "rawstyle", "rawphoric")
KEYS = ("bpm", "chord_b", "hi_d")
W = np.array([2.0, 1.0, 1.0])  # el BPM pesa el doble: con estos pesos acierta 67 % (validación cruzada, 33 temas)


def features(pcm, sr, bpm):
    """Drops (con bombo) y breaks (sin bombo) de la canción y cómo suenan; solo números."""
    pcm = np.asarray(pcm, dtype=np.float32)
    n, hop, fps = 2048, sr // 20, 20
    if len(pcm) < n + hop:
        return None
    nf = (len(pcm) - n) // hop + 1
    sp = np.empty((nf, n // 2 + 1), dtype=np.float32)
    win = np.hanning(n).astype(np.float32)
    for a in range(0, nf, 512):  # por bloques: no reservar todo el espectrograma complejo de golpe (móvil)
        ix = np.arange(a, min(nf, a + 512))
        sp[ix] = np.abs(np.fft.rfft(pcm[np.arange(n)[None, :] + hop * ix[:, None]] * win, axis=1))
    sp += 1e-9
    f = np.fft.rfftfreq(n, 1 / sr)
    band = lambda lo, hi: (f >= lo) & (f < hi)
    k = 2 * fps
    sm = lambda x: np.convolve(x, np.ones(k) / k, "same")
    sub, rms = sm(sp[:, band(40, 100)].sum(1)), sm(sp.mean(1))
    music = rms > 0.2 * np.percentile(rms, 90)
    kick = sub >= 0.35 * np.percentile(sub, 90)
    drop, brk = music & kick, music & ~kick
    # acordes: en ventanas de 2 s, cuánto pesan las 3 notas dominantes (cromagrama 130-2000 Hz)
    m = band(130, 2000)
    pc = np.round(12 * np.log2(f[m] / 440.0)).astype(int) % 12
    P = sp[:, m] ** 2
    ch = np.stack([P[:, pc == c].sum(1) for c in range(12)], 1)
    ch = np.stack([sm(c) for c in (ch / ch.sum(1, keepdims=True)).T], 1)
    top3 = np.sort(ch, 1)[:, -3:].sum(1)
    hi = sp[:, band(1500, 5000)].sum(1) / sp[:, band(40, 5000)].sum(1)
    med = lambda x, mm: float(np.median(x[mm])) if mm.any() else 0.0
    d = np.diff(np.r_[0, brk.astype(int), 0])
    runs = (np.flatnonzero(d == -1) - np.flatnonzero(d == 1)) / fps
    return {"bpm": round(float(bpm), 1), "chord_b": round(med(top3, brk), 4), "hi_d": round(med(hi, drop), 4),
            "breaks": round(float(brk.sum() / max(music.sum(), 1)), 3), "long_break": round(float(runs.max()) if len(runs) else 0.0, 1)}


def by_name(track, flat, keep):
    """Género por título/uploader (palabras clave o artista conocido de genres.json), o None."""
    t = dict(track, verified=True, duration=None)  # la duración no importa para decidir el género
    for g in NAME_ORDER:
        if g in flat and keep(t, flat[g]):
            return g
    return None


def by_audio(feat, extra=()):
    """Género por el sonido. extra = correcciones del usuario [(género, features)], que cuentan como referencias."""
    bpm = feat["bpm"]
    if bpm and bpm < 100:
        bpm *= 2  # el tempo a veces sale a la mitad
    if not bpm or bpm < 135:
        return None  # fuera del rango hard dance: sin clasificar
    if bpm >= 186:
        return "uptempo"
    if bpm >= 163:
        return "hardcore"
    refs = REFS + [(g, *[f[k] for k in KEYS]) for g, f in extra if g in AUDIO_GENRES and f]
    X = np.array([r[1:] for r in refs], dtype=float)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    z = (np.array([bpm, feat["chord_b"], feat["hi_d"]]) - mu) / sd * W
    cents = {g: ((X[[r[0] == g for r in refs]] - mu) / sd * W).mean(0) for g in AUDIO_GENRES}
    return min(cents, key=lambda g: float(((z - cents[g]) ** 2).sum()))


def explain(feat):
    """Resumen legible de lo que oyó el cerebro."""
    if not feat:
        return ""
    return (f"{feat['bpm']:.0f} BPM · breaks {feat['breaks'] * 100:.0f} % (el más largo {feat['long_break']:.0f} s)"
            f" · breaks {'melódicos' if feat['chord_b'] > 0.49 else 'poco melódicos'}"
            f" · drops {'brillantes/distorsionados' if feat['hi_d'] > 0.38 else 'limpios'}")

