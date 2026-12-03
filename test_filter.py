import json
from pathlib import Path

from server import keep, mark_country

G = json.loads((Path(__file__).parent / "genres.json").read_text(encoding="utf-8"))
FLAT = {k: v for s in G.values() for k, v in s.items() if "stages" not in v}  # la sesión DJ se prueba aparte


def t(title, dur=240, up=""):
    return {"title": title, "uploader": up, "duration": dur}


assert keep(t("Warface - X [Rawstyle]"), FLAT["rawstyle"])
assert not keep(t("Rawstyle Mix 2025", 3000), FLAT["rawstyle"])
assert not keep(t("Rawstyle mix"), FLAT["rawstyle"])
# "TNT" a secas también es una banda brasileña de rock: en hardstyle solo entra el dúo Technoboy 'N' Tuneboy
assert not keep(t("Me Sinto Bem", 200, "TNT"), FLAT["hardstyle"])
assert keep(t("Technoboy 'N' Tuneboy - Ravers Rock", 240, "Technoboy 'N' Tuneboy"), FLAT["hardstyle"])
assert keep(t("Song (Rawstyle Remix)", 200), FLAT["rawstyle"])
assert not keep(t("X - Y [Rawstyle]"), FLAT["hardstyle"])
assert keep(t("X - Y [Hardstyle]"), FLAT["hardstyle"])
assert not keep(t("X - Y [Hardstyle Zaag Kick]"), FLAT["hardstyle"]) and not keep(t("X - Zaagkick [Hardstyle]"), FLAT["hardstyle"])
assert keep(t("X - Y (Zaags Kick Edit)"), FLAT["rawstyle"])
H = FLAT["hardstyle"]
assert keep(t("Showtek - FTS (Original Mix)", 300), H) and keep(t("Technoboy - Next Dimensional World (Extended Mix)", 400), H)
assert not keep(t("Technoboy - X (Extended Mix)", 421), H) and keep(t("Warface - X", 600), FLAT["rawstyle"])
for bad in ("Brennan Heart - X [Hardstyle]", "X - Y [Euphoric Hardstyle]", "X - Y [Rawphoric]", "X - Y (Melodic Hardstyle)",
            "Hardstyle Mix 2010", "Hardstyle Radioshow Episode 12", "Showtek - X (Piep Kick Edit)", "Hardstyle Set"):
    assert not keep(t(bad, 300), H), bad
assert not keep(t("House Mix"), FLAT["rawstyle"]) and keep(t("Warface - X (Original Mix)"), FLAT["rawstyle"])
E = FLAT["euphoric"]
assert keep(t("Sylence - X (Extended Mix)", 300), E) and keep(t("X - Song (Hardstyle Bootleg)", 200), E) and keep(t("Wildstylez - X", 240), E)
for bad in ("X - Y [Classic Hardstyle]", "X - Y (Euphoric Reverse Bass)", "Wildstylez - X (Rawphoric Edit)", "Showtek - X (Euphoric Edit)",
            "Euphoric Hardstyle Yearmix 2024", "Euphoric Hardstyle Podcast Episode 5", "Showtek - X [Hardstyle]"):
    assert not keep(t(bad, 300), E), bad
assert not keep(t("Sylence - X (Extended Mix)", 421), E)
assert keep(t("Euphoric Hardstyle 2008", 300), E) and keep(t("Showtek - FTS (2008 Original Mix)", 300), H)
assert not keep(t("Wildstylez - X [Hardstyle]", 300), H) and not keep(t("X - Y (Sylence Remix) [Hardstyle]", 300), H)
assert not keep(t("Band - Song (Hardcore Punk)"), FLAT["hardcore"])
assert not keep(t("Gabber Hardcore anthem"), FLAT["hardcorepunk"])
assert not keep(t("Band - Song (Metalcore Deathcore)"), FLAT["metalcore"])
assert "hardtrance" in G["Trance"] and "hardtrance" not in G["Hard Dance"]
for k, c in FLAT.items():
    assert c["include"] and c["queries"], k
assert not keep(t("X - Y [Hardstyle]", None), FLAT["hardstyle"])
assert not keep(t("Musicians Reacting to Nu Metal", 341), FLAT["numetal"])
assert not keep(t("TOP 100 NU-METAL SONGS", 536), FLAT["numetal"])
assert keep(t("Korn - Freak On a Leash (Official Video)", 255), FLAT["numetal"])
assert keep(t("Warface - Taste The Blade (Official Video)", 199), FLAT["rawstyle"])
for k, c in FLAT.items():
    assert c["artists"], k
for sec, keys in {"Urbano": ["rap", "hiphop", "reggae", "reggaeton"], "Latino": ["cumbia", "ranchera"],
                  "Japón": ["jrock", "jpop", "jmetal", "jcore", "jmetalcore", "jhardcore", "jposthardcore"]}.items():
    assert set(keys) <= set(G[sec]), sec
    names = [a.lower() for g in keys for a in G[sec][g]["artists"] if a not in ("Bob Marley", "Vicente Fernandez", "Jose Alfredo Jimenez")]
    assert len(names) == len(set(names)), sec  # sin artistas repetidos entre géneros de la sección
g1, g2 = t("Gauze - X (Japanese Hardcore Punk)"), t("t+pazolite - X [J-Core]")
assert keep(g1, FLAT["jhardcore"]) and not keep(g1, FLAT["jcore"])
assert keep(g2, FLAT["jcore"]) and not keep(g2, FLAT["jhardcore"])
assert "ska" in G["Rock/Metal"] and "ska punk" in FLAT["punk"]["exclude"] and "reggae" in FLAT["ska"]["exclude"]
# artistas destacados de Chile / Argentina
assert FLAT["cumbia"]["featured"]["CL"] and FLAT["cumbia"]["featured"]["AR"] and FLAT["ranchera"]["featured"]["CL"]
for g in ("cumbia", "ranchera"):
    assert all(a in FLAT[g]["artists"] for names in FLAT[g]["featured"].values() for a in names), g
assert mark_country(t("Tema", 200, "Américo"), FLAT["cumbia"])["country"] == "CL"
assert mark_country(t("Tema", 200, "Gilda"), FLAT["cumbia"])["country"] == "AR"
assert "country" not in mark_country(t("Tema", 200, "Celso Piña"), FLAT["cumbia"])
R = FLAT["rawstyle"]
assert not keep(t("Malice - Official Trailer | Prime Video"), R)
assert not keep(t("MALICE MIZER - Beast Of Blood (OFFICIAL MUSIC VIDEO)"), R)
assert not keep(t("Warface: 80 Million Players to 247 - Gaming's Most Shocking Betrayal"), R)
assert keep(t("Act Of Rage - Can't Take This (Rejecta Remix)"), R)
assert keep(t("Marshmello - Silence (Sub Sonik Remix)", 200), R)
assert keep(t("Taste The Blade", 199, "Warface"), R)
assert not keep(t("TERROR - Stick Tight (OFFICIAL VIDEO)"), FLAT["terror"])
assert keep(t("Sihk, Drokz - Terrorcore Addict"), FLAT["terror"])
assert not keep(t("Paul van Dyk / Armin van Buuren Style Sounds & FLPs | Interplanetary Progressive"), FLAT["progressivetrance"])
import base64
import numpy as np
from server import BASE, BC_PAGE, analyze, mark_country, validate, validate_page, ytm_entry

# analyze(): bombos de 60 Hz a 150 BPM durante 20 s
sr = 11025
k = np.hanning(int(0.03 * sr)) * np.sin(2 * np.pi * 60 * np.arange(int(0.03 * sr)) / sr)
sig = np.zeros(sr * 20, dtype=np.float32)
for i in range(50):
    s = int(i * 0.4 * sr)
    sig[s:s + len(k)] += k
r = analyze(sig, sr)
assert abs(r["bpm"] - 150) < 1, r["bpm"]
assert 45 <= len(r["beats"]) <= 55, len(r["beats"])
assert len(r["wave"]) == 400
assert len(base64.b64decode(r["bands"])) == 32 * len(base64.b64decode(r["rms"]))
# 5 s de silencio en medio: sin beats en el tramo (con margen por el suavizado de 2 s)
sig2 = sig.copy()
sig2[int(7.5 * sr):int(12.5 * sr)] = 0
r2 = analyze(sig2, sr)
assert not [b for b in r2["beats"] if 8.0 < b < 12.0], r2["beats"]
assert any(b < 7 for b in r2["beats"]) and any(b > 13 for b in r2["beats"])
# tempo preciso (envolvente a 100 fps): bombos y, opcionalmente, un bajo de 80 Hz en los contratiempos
def kicks(bpm, secs=20, bass=False):
    out, per = np.zeros(sr * secs, dtype=np.float32), 60 / bpm
    burst = 0.5 * np.hanning(len(k)) * np.sin(2 * np.pi * 80 * np.arange(len(k)) / sr)
    for i in range(int(secs / per)):
        for pos, w in ((i * per, k), ((i + 0.5) * per, burst if bass else None)):
            s = int(pos * sr)
            if w is not None and s + len(w) <= len(out):
                out[s:s + len(w)] += w
    return out
assert abs(analyze(kicks(150, bass=True), sr, 150)["bpm"] - 150) < 1
assert abs(analyze(kicks(200), sr, 200)["bpm"] - 200) < 1.5
assert abs(analyze(kicks(174), sr)["bpm"] - 174) < 1.5
# hint múltiple con bombos sincopados (sin 4x4): trap a 140 y boom-bap a 90 con hint [90, 140]; lista de uno = número
def synco(bpm, secs=20):
    out, per = np.zeros(sr * secs, dtype=np.float32), 60 / bpm
    for bar in range(int(secs / (4 * per))):
        for off in (0, 1.5, 2.5):
            s = int((bar * 4 + off) * per * sr)
            if s + len(k) <= len(out):
                out[s:s + len(k)] += k
    return out
bt = analyze(synco(140), sr, [90, 140])["bpm"]
assert abs(bt - 140) < 2 or abs(bt - 70) < 1, bt
assert abs(analyze(synco(90), sr, [90, 140])["bpm"] - 90) < 1.5
assert abs(analyze(kicks(150, bass=True), sr, [150])["bpm"] - 150) < 1
# inicio/fin musicales: 10 s de "voz" (ruido > 300 Hz, sin graves), 40 s de bombos con ruido, 10 s de silencio
rng = np.random.default_rng(0)
voice = np.fft.rfft(rng.normal(0, 0.1, sr * 10))
voice[np.fft.rfftfreq(sr * 10, 1 / sr) < 300] = 0
sig3 = np.zeros(sr * 60, dtype=np.float32)
sig3[:sr * 10] = np.fft.irfft(voice, sr * 10)
for i in range(100):
    s = sr * 10 + int(i * 0.4 * sr)
    sig3[s:s + len(k)] += k
sig3[sr * 10:sr * 50] += rng.normal(0, 0.02, sr * 40).astype(np.float32)
r3 = analyze(sig3, sr)
assert 9 <= r3["start"] <= 12, r3["start"]
assert 48 <= r3["end"] <= 51, r3["end"]
assert validate_page("abc") is None and validate_page(99) is None and validate_page("8") == 8 and validate_page("0") == 0
# validador anti-SSRF
assert validate("youtube", "dQw4w9WgXcQ", "https://www.youtube.com/watch?v=dQw4w9WgXcQ") is None  # YouTube normal no se admite
assert validate("ytmusic", "dQw4w9WgXcQ", None).endswith("dQw4w9WgXcQ")
assert validate("ytmusic", "../x", None) is None
assert validate("bandcamp", "1", "https://x.bandcamp.com/track/slug_1") == "https://x.bandcamp.com/track/slug_1"
assert validate("bandcamp", "1", "https://evil.com/track/x") is None
assert validate("bandcamp", "1", "https://x.bandcamp.com/album/y") is None
bc = {"source": "bandcamp", "title": "Song", "uploader": "Warface", "duration": None, "tags": []}
assert keep({**bc, "verified": True}, FLAT["rawstyle"])
assert not keep({**bc, "verified": False}, FLAT["rawstyle"])
for ok in ("https://x.bandcamp.com", "https://x.bandcamp.com/", "https://x.bandcamp.com/music",
           "https://x.bandcamp.com/album/y", "https://x.bandcamp.com/track/y_1"):
    assert BC_PAGE.match(ok), ok
for bad in ("https://evil.com", "https://x.bandcamp.com/../../etc", "http://x.bandcamp.com", "https://x.bandcamp.com.evil.com/track/y"):
    assert not BC_PAGE.match(bad), bad
assert keep({**bc, "title": "Cualquier cosa", "uploader": "Nadie", "verified": True}, None, curated=True)  # curado: sin include
assert not keep({**bc, "title": "Gameplay", "uploader": "Nadie", "verified": True}, None, curated=True)
assert not keep({**bc, "title": "Cualquier cosa", "uploader": "Nadie", "duration": 30}, None, curated=True)
assert keep({"title": "Song", "uploader": "Nobody", "duration": 200, "tags": ["rawstyle"]}, FLAT["rawstyle"])
assert not keep({"title": "Song", "uploader": "Nobody", "duration": 200, "tags": ["rawstyle", "frenchcore"]}, FLAT["rawstyle"])
song = {"videoId": "dQw4w9WgXcQ", "title": "Taste The Blade", "artists": [{"name": "Warface"}, {"name": "Rejecta"}],
        "duration_seconds": 199, "album": {"name": "X"}}
e = ytm_entry(song, "warface")
assert e and e["source"] == "ytmusic" and e["uploader"] == "Warface, Rejecta" and e["url"].endswith("dQw4w9WgXcQ")
assert ytm_entry(song, "Malice") is None
assert keep(e, FLAT["rawstyle"])
# homónimos: con el canal exacto, el Sylence rapero no entra en euphoric
syl = lambda cid: {"videoId": "dQw4w9WgXcQ", "title": "Pimp Walk", "artists": [{"name": "Sylence", "id": cid}], "duration_seconds": 209}
sid = FLAT["euphoric"]["artist_ids"]["Sylence"]
assert ytm_entry(syl(sid), "Sylence", sid) and ytm_entry(syl("UCZz8BnXgy-2WOil3orawqdw"), "Sylence", sid) is None
assert validate("soundcloud", "123", "http://evil.com/x") is None
assert validate("soundcloud", "123", "https://soundcloud.com/a/b") == "https://soundcloud.com/a/b"
# include/exclude en límite de palabra: "toska" no es "ska"; un canal llamado "Hip Hop" no basta
assert not keep(t("ARTIOLA TOSKA - DASHNIA S'KA KOMBESI", 200, "Ed-Tironci"), FLAT["ska"])
assert keep(t("Red Rubber Ball", 200, "Streetlight Manifesto"), FLAT["ska"])
assert not keep(t("Gunna - Top Off", 200, "Hip Hop"), FLAT["hiphop"])
assert keep(t("In This Life...", 200, "Gang Starr, Snoop Dogg"), FLAT["hiphop"])
# modo móvil / motor mpv (sin red ni mpv)
from engine import auto_sync_ratio, fade_vols, featured_order
assert abs(auto_sync_ratio(150, 152) - 150 / 152) < 1e-9 and abs(auto_sync_ratio(150, 75) - 1.0) < 1e-9
assert auto_sync_ratio(180, 155) is None and auto_sync_ratio(0, 150) is None and auto_sync_ratio(150, 0) is None
# doctor, opciones de yt-dlp con Node y argumentos de mpv en Android (simulado)
import doctor, engine
from unittest import mock
rep = doctor.check("navegador")
assert {"python", "numpy", "yt_dlp", "yt_dlp_ejs", "ytmusicapi", "ffmpeg", "mpv", "node"} <= set(rep["items"]) and isinstance(rep["ok"], bool)
assert json.loads(json.dumps(rep))["items"]["python"]["ok"] is True
with mock.patch("engine.shutil.which", return_value="/usr/bin/node"):
    assert engine.ydl_opts(skip_download=True)["js_runtimes"] == {"node": {}} and engine.ydl_opts()["quiet"] is True
with mock.patch("engine.shutil.which", return_value=None):
    assert "js_runtimes" not in engine.ydl_opts()
with mock.patch.dict("os.environ", {"PREFIX": "/data/data/com.termux/files/usr"}):
    assert engine.is_termux() and "--ao=aaudio,opensles," in engine.mpv_args("mpv", "/tmp/x.sock", node=False)
assert "--ao=aaudio,opensles," not in engine.mpv_args("mpv", "x", termux=False, node=False)
assert "--ytdl-raw-options=js-runtimes=node" in engine.mpv_args("mpv", "x", termux=False, node=True)
from server import check_token, validate_control
for bad in ({"accion": "nada"}, {"accion": "fader", "deck": "C", "valor": 0.5}, {"accion": "tempo", "deck": "A", "valor": 3.0},
            {"accion": "fader", "deck": "A", "valor": -1}, {"accion": "kill", "deck": "A", "valor": 1}, {"accion": "genero", "valor": "no-existe"},
            {"accion": "bandcamp", "genero": "rawstyle", "valor": ["https://evil.com"]}, "texto", None):
    assert validate_control(bad), bad
for ok in ({"accion": "siguiente"}, {"accion": "fader", "deck": "A", "valor": 0.5}, {"accion": "tempo", "deck": "B", "valor": 1.25},
            {"accion": "kill", "deck": "B", "valor": True}, {"accion": "genero", "valor": "rawstyle"},
            {"accion": "bandcamp", "genero": "rawstyle", "valor": ["https://x.bandcamp.com"]}):
    assert validate_control(ok) is None, ok
assert check_token("clave-correcta", "clave-correcta") and not check_token("clave-correcta", "otra") and not check_token("clave-correcta", None)
assert fade_vols(0, 8) == (1.0, 0.0) and fade_vols(8, 8) == (0.0, 1.0) and fade_vols(4, 8) == (0.5, 0.5) and fade_vols(20, 8) == (0.0, 1.0)
cfg = {"featured": {"CL": [], "AR": []}}
mk_t = lambda n, c: {"source": "soundcloud", "id": f"{c}{n}", "title": "x", "uploader": "y", "country": c}
fo = featured_order([mk_t(i, "CL") for i in range(6)] + [mk_t(i, "AR") for i in range(6)] + [mk_t(i, "") for i in range(6)], cfg)
assert len(fo) == 18 and all(x["country"] == "CL" for x in fo[0:12:2])  # 1 de cada 2 es chilena
assert sum(x["country"] == "AR" for x in fo[1:13:2]) == 2  # de las restantes, 1 de cada 3 argentina
assert featured_order([mk_t(1, ""), mk_t(2, "")], {}) == [mk_t(1, ""), mk_t(2, "")]
# nunca se guarda audio en cache
assert not [p for e in ("webm", "m4a", "mp3", "opus") for p in (BASE / "cache").rglob("*." + e)]
print("OK")
# Headhunterz: su época EDM (2013-2017) no entra en hardstyle, sus temas hardstyle sí
for bad in ("Headhunterz & Krewella - United Kids Of The World", "Headhunterz - Colors", "Headhunterz & KSHMR - Dharma",
            "Steve Aoki & Headhunterz - The Power Of Now", "Headhunterz feat. KiFi - Live Before We Die"):
    assert not keep(t(bad, 240, "Headhunterz"), H), bad
assert keep(t("Headhunterz - Scrap Attack", 300, "Headhunterz"), H)
# EDM de Headhunterz (colabs/sellos EDM) fuera de hardstyle
R = FLAT["rawstyle"]
for bad in (("Headhunterz & W&W - Shine", "Headhunterz"), ("Headhunterz - Kiss The Sky", "Spinnin' Records"),
            ("R3HAB & Headhunterz - X", "Headhunterz")):
    assert not keep(t(bad[0], 240, bad[1]), H), bad
# Destiny y Landslide son hardstyle clásico
assert keep(t("Headhunterz - Destiny", 240, "Headhunterz"), H) and keep(t("Headhunterz - Landslide", 240, "Headhunterz"), H)
# su etapa raw va a rawstyle y no a hardstyle
for raw in ("Sub Zero Project & Headhunterz - Our Church", "Headhunterz - Say My Name",
            "Headhunterz & Vertile - Before I Wake", "Headhunterz & Sefa - The Hunter And The Prey"):
    assert keep(t(raw, 240, "Headhunterz"), R) and not keep(t(raw, 240, "Headhunterz"), H), raw
assert not keep(t("Destiny's Child - Say My Name", 240, "Destiny's Child"), R)  # otro artista: no aplica
# remixes de Headhunterz sí entran en hardstyle
assert keep(t("Illenium - Good Things Fall Apart (Headhunterz Remix)", 240, "Headhunterz"), H)
assert keep(t("Hardwell - Spaceman (Headhunterz Remix)", 240, "Hardwell"), H)
# era Project One (2008-2012, con Wildstylez): hardstyle aunque "wildstylez" esté excluido
assert keep(t("Headhunterz & Wildstylez - Project One", 300, "Headhunterz"), H)
assert keep(t("Project One - Luminosity", 300, "Project One"), H)

# Sesión DJ: etapas en orden de energía, 2 clásicos + 3 modernos por etapa, sin repetir artista
import server
from server import artist_key, era_of, session_tracks
assert artist_key(t("Headhunterz & Wildstylez - Project One")) == "headhunterz"
assert artist_key(t("Song", up="Rebelion - Topic")) == "rebelion"
assert era_of(t("X - Y (2008 Remaster)"), "modern") == "classic" and era_of(t("X - Y"), "modern") == "modern"
assert era_of(t("X - Y 2018"), "modern") is None
S = G["Hard Dance"]["sesion"]
WORD = ["euphoric hardstyle", "rawphoric", "xtra raw", "hardcore", "uptempo"]
n = [0]


def fake(q, k=15, *a):
    i = next(j for j, st in enumerate(S["stages"]) if q.rsplit(" ", 1)[0] in st["artists"] + [st["style"]])
    n[0] += 1
    return [{"source": "soundcloud", "id": f"{n[0]}-{j}", "title": f"Art{n[0]}-{j % 3} - Song{n[0]}-{j} [{WORD[i]}]",
             "uploader": "u", "duration": 240, "url": "u"} for j in range(6)]


server.search, server.search_ytm = fake, fake
out = session_tracks(S, [])
assert [x["stage"] for x in out] == [st["name"] for st in S["stages"] for _ in range(5)], [x["stage"] for x in out]
arts = [artist_key(x) for x in out]
assert len(arts) == len(set(arts))
nxt = session_tracks(S, out)
assert not {artist_key(x) for x in nxt} & set(arts)  # la página siguiente tampoco repite artistas

# Cerebro + Google Drive
import brain
import numpy as np
FULL = {k: v for s in G.values() for k, v in s.items()}
nm = lambda title: brain.by_name(server.drive_track("x" * 25, title), FULL, keep)
assert nm("Warface - Wake Up.mp3") == "rawstyle" and nm("01 - Vertile - Still Happy.flac") == "rawstyle" and nm("01 - Phuture Noize - Inside.flac") == "rawphoric"
assert nm("Brennan Heart - Imaginary.mp3") == "euphoric" and nm("Showtek - FTS.m4a") == "hardstyle"
assert nm("Song X [Rawphoric].mp3") == "rawphoric" and nm("Angerfist - Raise Your Fist.mp3") == "hardcore"
assert nm("pista sin nombre 12.mp3") is None
dt = server.drive_track("y" * 25, "03_Rooler_-_Pump_It.mp3")
assert dt["title"] == "Rooler - Pump It" and dt["uploader"] == "Rooler" and dt["url"].startswith("https://drive.usercontent.google.com/")
f = lambda bpm, c=0.5, h=0.39: {"bpm": bpm, "chord_b": c, "hi_d": h, "breaks": 0.3, "long_break": 20}
assert brain.by_audio(f(200)) == "uptempo" and brain.by_audio(f(170)) == "hardcore" and brain.by_audio(f(120)) is None
assert brain.by_audio(f(75)) == brain.by_audio(f(150))  # tempo medido a la mitad
assert brain.by_audio(f(145, 0.42, 0.34)) == "hardstyle" and brain.by_audio(f(150, 0.62, 0.37)) == "euphoric"
assert brain.by_audio(f(158, 0.43, 0.45)) == "rawstyle"
# aprende: con correcciones suficientes, un sonido así pasa al género que dice el usuario
assert brain.by_audio(f(158, 0.43, 0.45), [("euphoric", f(158, 0.43, 0.45))] * 30) == "euphoric"
# características sobre audio sintético: bombo a 150 BPM con un break sin bombo en medio
sr = server.SR; tt = np.arange(sr * 60) / sr
kick = np.sin(2 * np.pi * 55 * tt) * (np.mod(tt, 60 / 150) < 0.08)
kick[sr * 20:sr * 40] = 0
x = kick + 0.3 * np.sin(2 * np.pi * 440 * tt)
ft = brain.features(x, sr, 150.0)
assert 0.2 < ft["breaks"] < 0.5 and 15 <= ft["long_break"] <= 25, ft
assert brain.is_hard(ft) and brain.is_hard({"bpm": 150}) is None  # bombo en cada negra a 150 BPM: hardstyle
# rap: 85 BPM con bombo sincopado (1, "y" del 2, 3½) -> sin kick 4x4, el cerebro lo descarta
beat = 60 / 85; ph = np.mod(tt, 4 * beat)
rap = sum(np.sin(2 * np.pi * 50 * tt) * ((ph >= o * beat) & (ph < o * beat + 0.12)) for o in (0, 1.5, 2.5)) + 0.3 * np.sin(2 * np.pi * 440 * tt)
fr = brain.features(rap, sr, 85.0)
assert not brain.is_hard(fr), fr
assert "NO (no es hardstyle)" in brain.explain(fr)
assert server.validate("gdrive", "z" * 25, None).endswith("id=" + "z" * 25 + "&export=download&confirm=t")
assert server.validate("gdrive", "../etc", None) is None
assert server.drive_control({"accion": "agregar", "url": "https://evil.com/drive/folders/" + "a" * 30})
assert server.drive_control({"accion": "genero", "id": "nope", "genero": "rawstyle"})
assert server.drive_control({"accion": "x"}) == "Acción no válida"
# artistas: con o sin guion, con comas y acentos; el usuario decide un artista entero
known = {"radical redemption", "act of rage", "rebelion", "phuture noize"}
ta = lambda title: brain.track_artists(server.drive_track("q" * 25, title + ".flac"), known)
assert ta("3134 - Radical Redemption, Act of Rage & GLDY LX Redemption & Rage") == ["radical redemption"]
assert ta("5482 - Phuture Noize Who Is She") == ["phuture noize"] and ta("0001 - Rebelión - X") == ["rebelion"]
assert ta("4987 -Sparkz Hey Boss") == []
assert brain.by_artist(["dr peacock"], {}) == "frenchcore" and brain.by_artist(["dr peacock"], {"dr peacock": "hardcore"}) == "hardcore"
assert brain.norm("Dr. Peacock") == "dr peacock" and brain.norm("Rebelión") == "rebelion"
assert server.drive_control({"accion": "artista", "artista": "x", "genero": "sesion"})
assert server.drive_control({"accion": "artista", "artista": "", "genero": "rawstyle"})
# caché de análisis: fuera versiones viejas y, sobre el tope, primero lo menos usado
import os, tempfile, time as _t
from pathlib import Path as _P
with tempfile.TemporaryDirectory() as td:
    old_dir, server.CACHE_DIR = server.CACHE_DIR, _P(td)
    (_P(td) / "x_a_v5.json").write_text("v" * 10)
    for i, n in enumerate(("viejo", "medio", "nuevo")):
        p = _P(td) / f"x_{n}{server.AN_VER}"
        p.write_text("z" * 100)
        os.utime(p, (_t.time() - 100 + i, _t.time() - 100 + i))
    server.cache_prune(limit=250)
    assert sorted(p.name for p in _P(td).iterdir()) == ["x_medio" + server.AN_VER, "x_nuevo" + server.AN_VER]
    server.CACHE_DIR = old_dir
# Drive mezclado con YouTube Music y SoundCloud: sus canciones se reparten entre las 9 páginas, sin repetirse
_saved = (server._get_tracks, server.drive_for)
server._get_tracks = lambda g, p: [{"source": "soundcloud", "id": f"{p}"}]
server.drive_for = lambda g: [{"source": "gdrive", "id": str(i)} for i in range(20)]
pages = [[t["id"] for t in server.get_tracks("rawstyle", p) if t["source"] == "gdrive"] for p in range(9)]
assert sorted(sum(pages, []), key=int) == [str(i) for i in range(20)] and max(map(len, pages)) == 3
server._get_tracks, server.drive_for = _saved
# carpeta por defecto: se conecta sola, sin duplicarse, y no vuelve si el usuario la quitó
with tempfile.TemporaryDirectory() as td:
    saved = (server.BASE, server.DRIVE_FILE, dict(server.DRIVE))
    server.BASE, server.DRIVE_FILE = _P(td), _P(td) / "data" / "drive.json"
    u = "https://drive.google.com/drive/folders/" + "d" * 33
    (_P(td) / "drive_folder.txt").write_text(u + "\n")
    server.DRIVE.update(folders=[], tracks={}, artists={}, removed=[])
    server.drive_load(); server.drive_load()
    assert server.DRIVE["folders"] == [u]
    assert server.drive_control({"accion": "quitar", "url": u}) is None
    server.DRIVE.update(folders=[], removed=[])
    server.drive_load()  # relee drive.json guardado: la quitó, no vuelve
    assert server.DRIVE["folders"] == [] and u in server.DRIVE["removed"]
    server.BASE, server.DRIVE_FILE = saved[0], saved[1]
    server.DRIVE.clear(); server.DRIVE.update(saved[2])
# fin de canción (full): el saliente sigue a volumen completo y el fade no acaba hasta que termina de verdad
E2 = engine.Engine.__new__(engine.Engine)
E2.paused, E2.manual, E2.master = False, False, 80
fr, to = engine.Deck("A"), engine.Deck("B")
fr.track, fr.dur, fr.pos, to.track, to.started = {"id": "a"}, 200.0, 195.0, {"id": "b"}, True
ended = []
E2._apply, E2._end_fade = lambda d, force=False: None, lambda: ended.append(1)
E2.fade = {"from": fr, "to": to, "t0": _t.time() - 9, "len": 8, "tw": 0, "full": True}
E2._ramp()
assert fr.vol == 80 and to.vol == 80 and not ended  # quedan 5 s: no se corta
fr.pos = 199.8; E2._ramp(); assert ended
E2.fade = {"from": fr, "to": to, "t0": _t.time() - 4, "len": 8, "tw": 0, "full": False}
fr.pos = 100.0; E2._ramp(); assert 30 < fr.vol < 50  # "siguiente" manual: fade normal
# Sound Check: sonoridad medida y ganancia que iguala canciones (solo baja)
s1 = 0.5 * np.sin(2 * np.pi * 100 * tt)  # RMS 0.354 -> -9 dB
assert abs(brain.loudness(s1, sr) - (-9.0)) < 0.2 and abs(brain.loudness(s1 * 0.5, sr) - (-15.0)) < 0.2
s2 = s1.copy(); s2[: sr * 30] = 0  # el silencio no baja la medida (compuerta)
assert abs(brain.loudness(s2, sr) - brain.loudness(s1, sr)) < 0.2 and brain.loudness(np.zeros(sr), sr) is None
assert abs(engine.norm_gain(-6.0) - 10 ** (-6 / 20)) < 1e-9 and engine.norm_gain(-20.0) == 1.0 and engine.norm_gain(None) == 1.0
assert engine.eff_vol(80, 1, 1, False, 0.5) == 40 and engine.eff_vol(80, 1, 1, False) == 80
# dúos: el nombre completo se reconoce antes de separar por "&"
for up, g in (("Jeckyll & Hyde", "jumpstyle"), ("Bolo & Uri", "makina"), ("Pastis & Buenri", "makina")):
    assert brain.by_artist(brain.track_artists({"title": "X", "uploader": up}, brain.ARTISTS), {}) == g, up
# collect: presupuesto de tiempo y espera a la primera búsqueda con resultados
from concurrent.futures import ThreadPoolExecutor
_ex = ThreadPoolExecutor(4)
_t0 = _t.time()
assert server.collect([_ex.submit(lambda: [1]), _ex.submit(lambda: (_t.sleep(3), [2])[1])], 0.5, 5) == [1] and _t.time() - _t0 < 1.5
assert server.collect([_ex.submit(lambda: []), _ex.submit(lambda: []), _ex.submit(lambda: (_t.sleep(1), [3])[1])], 0.2, 4) == [3]
_ex.shutdown(wait=False, cancel_futures=True)
# _get_tracks solo busca ART_PER_PAGE artistas por página
_saved = (server.search, server.search_ytm)
_qs = []
server.search = server.search_ytm = lambda q, n=15, *a: (_qs.append(q), [])[1]
server.CACHE.clear()
server._get_tracks("rawstyle", 0)
_RC = FLAT["rawstyle"]
_used = {a for q in _qs for a in _RC["artists"] if q == a or q == f"{a} {_RC['name']}"}
assert 0 < len(_used) <= server.ART_PER_PAGE, _used
server.search, server.search_ytm = _saved
server.CACHE.clear()
