"""Motor mpv: el SERVIDOR hace de DJ con dos procesos mpv persistentes (deck A y deck B).
Es la misma lógica que la del navegador (index.html), portada a Python, para que la música siga
sonando aunque el navegador duerma (pantalla bloqueada en el móvil). No descarga audio: mpv reproduce en streaming."""
import json, os, random, shutil, socket, subprocess, sys, tempfile, threading, time
from pathlib import Path

DATA = Path(os.environ.get("DJIA_DATA") or Path(__file__).parent / "data")  # ver server.DATA_DIR


def is_termux():
    return "com.termux" in os.environ.get("PREFIX", "")


def ydl_opts(**extra):
    """Opciones base de yt-dlp; con Node.js disponible, activa el motor JS que YouTube necesita."""
    o = {"quiet": True, "socket_timeout": 20, **extra}  # sin respuesta en 20 s: error, no esperar para siempre
    if shutil.which("node"):
        o["js_runtimes"] = {"node": {}}
    return o


def mpv_args(exe, path, termux=None, node=None):
    """Argumentos de un mpv persistente. En Android (Termux) prueba aaudio, luego opensles y, por la coma final, cualquier otra salida."""
    termux = is_termux() if termux is None else termux
    node = bool(shutil.which("node")) if node is None else node
    args = [exe, "--idle=yes", "--no-video", "--no-terminal", "--cache=yes", "--cache-on-disk=no",
            "--demuxer-max-bytes=64MiB", "--audio-pitch-correction=no", "--volume=0", f"--input-ipc-server={path}"]
    if termux:
        args.append("--ao=aaudio,opensles,")
    if node:
        args.append("--ytdl-raw-options=js-runtimes=node")
    return args


_TERMUX_DEAD = False


def termux_call(args):
    """Lanza un comando termux-* en un hilo (nunca bloquea el motor) con timeout de 5 s.
    Si falla o se cuelga una vez, no se vuelve a intentar en esta sesión."""
    global _TERMUX_DEAD
    if _TERMUX_DEAD:
        return

    def run():
        global _TERMUX_DEAD
        try:
            subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=True)
        except Exception:
            _TERMUX_DEAD = True
    threading.Thread(target=run, daemon=True).start()
# BPM típico por género (pista para el análisis de tempo)
HARD_GENRES = {"hardstyle", "euphoric", "rawstyle", "rawphoric"}  # igual que en server.py
BPM = {"hardstyle": 150, "rawstyle": 160, "rawphoric": 160, "euphoric": 150, "hardcore": 175, "uptempo": 200, "frenchcore": 200, "terror": 250,
       "industrial": 175, "happyhardcore": 175, "jumpstyle": 140, "makina": 165, "tekstyle": 150, "hardtechno": 150, "bigroom": 128, "electrohouse": 128,
       "progressivehouse": 126, "futurehouse": 126, "dubstep": 140, "riddim": 150, "drumandbass": 174, "edmtrap": 140,
       "melodicdubstep": 150, "techhouse": 126, "uplifting": 138, "progressivetrance": 134, "psytrance": 145, "goatrance": 145,
       "vocaltrance": 138, "techtrance": 140, "hardtrance": 145, "rap": 90, "hiphop": 92, "reggae": 76, "reggaeton": 95,
       "cumbia": 96, "jcore": 190}
ALT_BPM = {"rap": 140, "hiphop": 140}  # segundo tempo posible del género (trap: 130-160)


def fade_vols(t, dur):
    """Rampa lineal del crossfade: (saliente, entrante) en 0..1 tras t segundos de una transición de dur segundos."""
    k = 1.0 if dur <= 0 else min(1.0, max(0.0, t / dur))
    return 1.0 - k, k


LOUD_TARGET = -12.0  # dB (medida de brain.loudness); gemela en index.html


def norm_gain(loud):
    """Sound Check: ganancia 0..1 que lleva la canción a LOUD_TARGET (solo baja; subir saturaría). None -> 1."""
    return 1.0 if loud is None else min(1.0, 10 ** ((LOUD_TARGET - loud) / 20))


def eff_vol(vol, fader, trim, kill, gain=1.0):
    """Volumen final de un deck: ganancia (master × crossfader) × Sound Check × fader × trim × kill, con tope 100."""
    return min(100.0, vol * gain * fader * trim * (0 if kill else 1))


def auto_sync_ratio(bpm_out, bpm_in):
    """Velocidad del entrante para igualar el BPM del saliente en el SYNC automático, o None si no conviene.
    Solo se aplica si la razón bpm_out/bpm_in cae en [0.92, 1.08]; prueba también el BPM del entrante x2 y /2 (half/double time)."""
    if not bpm_out or not bpm_in or bpm_out <= 0 or bpm_in <= 0:
        return None
    ok = [r for r in (bpm_out / c for c in (bpm_in, bpm_in * 2, bpm_in / 2)) if 0.92 <= r <= 1.08]
    return min(ok, key=lambda r: abs(r - 1)) if ok else None


def featured_order(tracks, cfg):
    """~1 de cada 2 pistas chilena (si hay) y, de las restantes, ~1 de cada 3 argentina. Igual que featuredOrder() de index.html."""
    if not cfg or not cfg.get("featured"):
        return list(tracks)
    cl = [t for t in tracks if t.get("country") == "CL"]
    ar = [t for t in tracks if t.get("country") == "AR"]
    rest = [t for t in tracks if t.get("country") not in ("CL", "AR")]
    out, ci, ai, ri, n, m = [], 0, 0, 0, 0, 0

    def others():
        nonlocal ai, ri, m
        use_ar = m % 3 == 0 and ai < len(ar)
        m += 1
        if use_ar:
            ai += 1
            return ar[ai - 1]
        if ri < len(rest):
            ri += 1
            return rest[ri - 1]
        if ai < len(ar):
            ai += 1
            return ar[ai - 1]
        return None
    while len(out) < len(tracks):
        if n % 2 == 0 and ci < len(cl):
            t = cl[ci]
            ci += 1
        else:
            t = others()
            if t is None:
                t = cl[ci]
                ci += 1
        n += 1
        out.append(t)
    return out


tid = lambda t: f"{t['source']}:{t['id']}"


class Conn:
    """Conexión al IPC de mpv: tubería con nombre en Windows, socket unix en el resto."""
    def __init__(self, path):
        deadline = time.time() + 15
        while True:
            try:
                if os.name == "nt":
                    self.f = open(path, "r+b", buffering=0)
                else:
                    self.s = socket.socket(socket.AF_UNIX)
                    self.s.connect(path)
                    self.f = self.s.makefile("rb")
                return
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.1)

    def send(self, data):
        if os.name == "nt":
            self.f.write(data)
        else:
            self.s.sendall(data)

    def readline(self):
        return self.f.readline()


class Mpv:
    """Un proceso mpv persistente con cliente JSON-IPC mínimo. Dos conexiones: una para órdenes (petición/respuesta)
    y otra solo de eventos con su hilo lector (en Windows una tubería síncrona no admite leer y escribir a la vez)."""
    def __init__(self, exe, name, on_event):
        self.name, self.lock, self.rid = name, threading.Lock(), 0
        tag = f"djia-{os.getpid()}-{name}"
        self.path = rf"\\.\pipe\{tag}" if os.name == "nt" else os.path.join(tempfile.gettempdir(), tag + ".sock")
        args = mpv_args(exe, self.path)
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        self.cmd, self.evt = Conn(self.path), Conn(self.path)
        for i, p in enumerate(("time-pos", "duration", "pause"), 1):
            self.evt.send((json.dumps({"command": ["observe_property", i, p]}) + "\n").encode())
        threading.Thread(target=self._read, args=(on_event,), daemon=True).start()

    def _read(self, on_event):
        while True:
            try:
                line = self.evt.readline()
            except Exception:
                return
            if not line:
                return
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if "event" in msg:
                try:
                    on_event(self.name, msg)
                except Exception as ex:
                    print(f"error en evento mpv: {ex}", file=sys.stderr)

    def command(self, *args):
        with self.lock:
            self.rid += 1
            rid = self.rid
            self.cmd.send((json.dumps({"command": list(args), "request_id": rid}) + "\n").encode())
            while True:
                line = self.cmd.readline()
                if not line:
                    raise ConnectionError("mpv cerró la conexión")
                msg = json.loads(line)
                if msg.get("request_id") == rid:
                    return msg

    def set_prop(self, prop, val):
        return self.command("set_property", prop, val)

    def close(self):
        try:
            self.command("quit")
            self.proc.wait(2)
        except Exception:
            pass
        if self.proc.poll() is None:
            self.proc.kill()


class Deck:
    def __init__(self, name):
        self.name, self.mpv = name, None
        self.fader, self.trim, self.kill = 1.0, 1.0, False  # ajustes del canal: persisten entre pistas
        self.reset()

    def reset(self):
        self.track, self.pre, self.loaded, self.ready, self.started = None, False, False, False, False
        self.pos = self.dur = self.vol = self.out = self.last_out = self.cue = 0.0
        self.speed, self.hold, self.bpm, self.t0, self.gain = 1.0, False, 0.0, 0.0, 1.0
        self.incoming, self.syncdone, self.an_state = False, False, "none"
        self.glide = None  # {"from": velocidad, "t0": instante}: el pitch vuelve a 1.0 poco a poco tras el fade

    def state(self):
        return "empty" if not self.track else "ready" if self.pre and self.ready else "playing" if self.started and not self.pre else "loading"


class Engine:
    def __init__(self, exe, flat, get_tracks, bc_expand, analysis, notify=None):
        self.flat, self.get_tracks, self.bc_expand, self.analysis, self.notify = flat, get_tracks, bc_expand, analysis, notify
        self.lock = threading.RLock()
        self.closed = False
        self.decks = {"A": Deck("A"), "B": Deck("B")}
        for n, d in self.decks.items():
            d.mpv = Mpv(exe, n, self._event)
        self.active, self.fade, self.paused, self.manual = "A", None, False, False
        self.master, self.crossfade = 80, 8
        self.genre, self.queue, self.page, self.more_flag = None, [], 0, True
        self.loading, self.switching, self.gtok = False, False, 0
        self.known = {}
        DATA.mkdir(exist_ok=True)
        self.hist = self._load_json("historial.json")
        self.bc = self._load_json("bandcamp.json")
        threading.Thread(target=self._loop, daemon=True).start()

    # --- persistencia ---
    def _load_json(self, name):
        try:
            return json.loads((DATA / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_json(self, name, obj):
        try:
            tmp = DATA / (name + ".tmp")
            tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, DATA / name)
        except OSError as ex:
            print(f"no pude guardar {name}: {ex}", file=sys.stderr)

    # --- ayudas ---
    def _act(self):
        return self.decks[self.active]

    def _other(self):
        return self.decks["B" if self.active == "A" else "A"]

    def _playing(self, d):
        return bool(d.track) and d.started and not d.pre and not self.paused and not d.hold

    def _apply(self, d, force=False):
        d.out = eff_vol(d.vol, d.fader, d.trim, d.kill, d.gain)
        if force or abs(d.out - d.last_out) >= 0.4:
            d.last_out = d.out
            try:
                d.mpv.set_prop("volume", d.out)
            except Exception:
                pass

    def _hist(self):
        return self.hist.setdefault(self.genre or "", [])

    def _fresh(self, tracks):
        h = set(self._hist())
        q = {tid(t) for t in self.queue}
        return [t for t in tracks if tid(t) not in h and tid(t) not in q]

    def _merge(self, tracks, at=None):
        ids = {tid(t) for t in self.queue}
        new = [t for t in tracks if tid(t) not in ids]
        at = len(self.queue) if at is None else at
        self.queue = self.queue[:at] + new + self.queue[at:]

    def _add_hist(self, t):
        h = [x for x in self._hist() if x != tid(t)] + [tid(t)]
        self.hist[self.genre or ""] = h[-2000:]
        self._save_json("historial.json", self.hist)

    # --- cola infinita ---
    def _bc_tracks(self):
        out = []
        for u in list(self.bc.get(self.genre or "", [])):
            try:
                out += self.bc_expand(u)
            except Exception as ex:
                print(f"bandcamp {u}: {ex}", file=sys.stderr)
        for t in out:
            self.known[tid(t)] = t
        return out

    def _recycle(self):
        h = self._hist()
        old = [self.known[x] for x in h[:(len(h) + 1) // 2] if x in self.known]
        if not old:
            self.hist[self.genre or ""] = []
            self.page, self.more_flag = -1, True
            return []
        ids = {tid(t) for t in old}
        self.hist[self.genre or ""] = [x for x in h if x not in ids]
        return random.sample(old, len(old))

    def _batch(self, tracks, cfg):
        return featured_order(tracks if cfg.get("stages") else random.sample(tracks, len(tracks)), cfg)

    def _more_async(self):
        with self.lock:
            if self.loading or not self.genre:
                return
            self.loading, tok = True, self.gtok
        threading.Thread(target=self._more, args=(tok,), daemon=True).start()

    def _more(self, tok):
        try:
            for _ in range(12):
                with self.lock:
                    if tok != self.gtok:
                        return
                    more, page, genre = self.more_flag, self.page, self.genre
                cfg = self.flat[genre]
                if more:
                    tracks = self.get_tracks(genre, page + 1)
                    bc = self._bc_tracks()
                    with self.lock:
                        if tok != self.gtok:
                            return
                        self.page, self.more_flag = page + 1, page + 1 < 8
                        for t in tracks:
                            self.known[tid(t)] = t
                        batch = self._batch(self._fresh(tracks + bc), cfg)
                else:
                    with self.lock:
                        if tok != self.gtok:
                            return
                        batch = featured_order(self._fresh(self._recycle()), cfg)
                if batch:
                    with self.lock:
                        if tok == self.gtok:
                            self._merge(batch)
                    return
        except Exception as ex:
            print(f"error rellenando la cola: {ex}", file=sys.stderr)
        finally:
            with self.lock:
                if tok == self.gtok:
                    self.loading = False

    def _pop(self):
        t = self.queue.pop(0) if self.queue else None
        if len(self.queue) < 6:
            self._more_async()
        return t

    # --- carga y reproducción ---
    def _clear(self, d, stop=True):
        if stop:
            try:
                d.mpv.command("stop")
                d.mpv.set_prop("volume", 0)
                d.mpv.set_prop("speed", 1.0)
            except Exception:
                pass
        d.reset()

    def _load(self, d, track, vol, pre=False):
        """pre=True: precarga en pausa, en 0 y con volumen 0 (CUE lista); si no, empieza a sonar."""
        self._clear(d, stop=False)
        d.track, d.pre, d.t0, d.vol = track, pre, time.time(), vol
        self._apply(d, force=True)
        try:
            d.mpv.set_prop("speed", 1.0)
            d.mpv.command("loadfile", track["url"], "replace", -1, "pause=yes" if (pre or self.paused) else "pause=no")
        except Exception as ex:
            print(f"loadfile falló: {ex}", file=sys.stderr)
        d.an_state = "loading"
        threading.Thread(target=self._analyze, args=(d, track), daemon=True).start()

    def _analyze(self, d, track):
        g = self.genre or ""
        an = self.analysis(track, [BPM[g], ALT_BPM[g]] if g in ALT_BPM else BPM.get(g) or None)
        with self.lock:
            if d.track is track:
                d.an_state = "ok" if an else "none"
                d.bpm = float(an.get("bpm") or 0) if an else 0.0
                if an:  # mpv no normaliza nada (ni YouTube): Sound Check para todas las fuentes
                    d.gain = norm_gain(an.get("loud"))
                    self._apply(d, force=True)
                # el cerebro no oye kick de hardstyle (rap de un homónimo, etc.): se descarta como un fallo
                if an and an.get("hard") is False and self.genre in HARD_GENRES and track.get("source") in ("soundcloud", "ytmusic"):
                    self._fail(d)

    def _release(self, d):
        d.pre, d.t0, d.incoming = False, time.time(), True
        if not self.paused and not d.hold:
            try:
                d.mpv.set_prop("pause", False)
            except Exception:
                pass

    def _ensure_preload(self):
        if self.switching or self.fade or not self.genre or not self._act().track:
            return
        o = self._other()
        if o.track:
            return
        if not self.queue:
            self._more_async()
            return
        self._load(o, self._pop(), 0.0, pre=True)

    def _start_fade(self, length=None, full=False):
        """full = transición automática de fin de canción: el saliente no baja ni se corta, termina entero."""
        o, a = self._other(), self._act()
        if not o.track:
            t = self._pop()
            if not t:
                return
            self._load(o, t, 0.0)
        self.fade = {"from": a, "to": o, "t0": None, "len": length or self.crossfade or 0.5, "tw": time.time(), "full": full}
        self.manual, o.incoming = False, True

    def _end_fade(self):
        f = self.fade
        self._clear(f["from"])
        self.active, self.fade, self.manual = f["to"].name, None, False
        f["to"].vol = self.master
        self._apply(f["to"], force=True)
        if f["to"].speed != 1.0:  # suelta el pitch: rampa lineal de 16 s hasta la velocidad 1.0
            f["to"].glide = {"from": f["to"].speed, "t0": time.time()}
        self._announce()
        self._ensure_preload()

    def _announce(self):
        a = self._act()
        if self.notify and a.track:
            try:
                self.notify(a.track["title"])
            except Exception:
                pass

    def _next(self):
        if self.fade or self.switching:
            return
        if self._act().track:
            self._start_fade()
        else:
            t = self._pop()
            if t:
                self._load(self._act(), t, self.master)

    def _fail(self, d):
        """Fallo del reproductor o sin arranque: la precarga se descarta; la activa pasa a la siguiente con fade de 2 s."""
        f = self.fade
        if d.pre:
            if f and d is f["to"]:
                t = self._pop()
                if t:
                    self._load(d, t, 0.0, pre=True)
                    d.incoming = True
                else:
                    self.fade = None
                    self._clear(d)
            else:
                self._clear(d)
            return
        if f and d is f["from"]:
            return self._end_fade()
        if f and d is f["to"]:
            t = self._pop()
            if t:
                self._load(d, t, 0.0)
                d.incoming = True
            else:
                self.fade = None
                self._clear(d)
            return
        if d is self._act():
            self._start_fade(2.0)
            if not self.fade:
                self._clear(d)

    # --- eventos de mpv (hilo lector) ---
    def _event(self, name, msg):
        d, ev = self.decks[name], msg["event"]
        with self.lock:
            if ev == "file-loaded":
                d.loaded = True
            elif ev == "property-change" and d.loaded:
                v = msg.get("data")
                if msg.get("name") == "time-pos" and v is not None:
                    d.pos = float(v)
                elif msg.get("name") == "duration" and v:
                    d.dur = float(v)
            elif ev == "end-file" and msg.get("reason") in ("eof", "error") and d.track:
                if msg["reason"] == "error" or d.pre:
                    self._fail(d)
                elif d.name == self.active and not self.fade:
                    self._next()
                elif self.fade and d is self.fade["from"]:
                    if self.fade["to"].pre:  # el entrante aún no arrancó: que suene ya, sin silencio
                        self._release(self.fade["to"])
                    self._end_fade()

    # --- bucle de control ---
    def _loop(self):
        n = 0
        while not self.closed:
            time.sleep(0.05)
            n += 1
            try:
                with self.lock:
                    self._ramp()
                    if n % 2 == 0:
                        self._glide()
                    if n % 10 == 0:
                        self._poll()
            except Exception as ex:
                print(f"error en el bucle del motor: {ex}", file=sys.stderr)

    def _glide(self):
        now = time.time()
        for d in self.decks.values():
            g = d.glide
            if not g or not d.track:
                d.glide = None
                continue
            k = min(1.0, (now - g["t0"]) / 16)
            self._speed(d, g["from"] + (1.0 - g["from"]) * k)
            if k >= 1.0:
                d.glide = None

    def _ramp(self):
        f = self.fade
        if not f or self.manual:
            return
        now, to = time.time(), f["to"]
        if self.paused:
            f["t0"] = None
            return
        if to.pre:  # precargada: solo hace play al disparar la transición; si en 5 s no está lista, carga la siguiente
            if to.ready:
                self._release(to)
            elif now - f["tw"] > 5:
                t = self._pop()
                if t:
                    self._load(to, t, 0.0)
                    to.incoming = True
                else:
                    self.fade = None
                    self._clear(to)
            return
        if to.hold or not to.started:
            f["t0"] = None
            return
        if f["t0"] is None:
            f["t0"] = now
        out_k, in_k = fade_vols(now - f["t0"], f["len"])
        fr = f["from"]
        fr.vol, to.vol = self.master * (1.0 if f["full"] else out_k), self.master * in_k
        self._apply(fr)
        self._apply(to)
        # con full, el fade acaba cuando el saliente termina de verdad (end-file eof, o aquí como red de seguridad)
        done = not f["full"] or (fr.dur > 0 and fr.pos >= fr.dur - 0.3) or now - f["t0"] > f["len"] + 15
        if now - f["t0"] >= f["len"] and done:
            self._end_fade()

    def _poll(self):
        now = time.time()
        for d in self.decks.values():
            if not d.track:
                continue
            if d.pre:
                if d.loaded and not d.ready and d.dur > 0:
                    if 90 <= d.dur <= d.track.get("maxdur", 660):
                        d.ready = True
                    else:
                        self._fail(d)  # duración fuera de 90-660 s: se descarta
                        continue
                if not d.ready and now - d.t0 > 15:
                    self._fail(d)
                continue
            if not d.started and d.loaded and d.pos > 0.3:
                d.started = True
                self._add_hist(d.track)
                if d is self._act() and not self.fade:
                    self._announce()
            if not d.started and not self.paused and now - d.t0 > 15:
                self._fail(d)
                continue
            if d.started and d.incoming and not d.syncdone and d.an_state != "loading":
                d.syncdone = True
                self._auto_sync(d)
        self._ensure_preload()
        a = self._act()
        if (not self.paused and not self.manual and not self.fade and not self.switching and a.track and a.started
                and a.dur > 0 and a.dur - a.pos <= max(self.crossfade, 1) + 0.7):
            self._start_fade(full=True)

    def _bpm(self, d):
        return d.bpm or BPM.get(self.genre or "", 0)

    def _sync(self, d):
        """SYNC exacto: speed = BPM del otro deck (con su velocidad) / BPM de este, limitado a 0,5-2."""
        o = self.decks["B" if d.name == "A" else "A"]
        b, ob = self._bpm(d), self._bpm(o)
        if o.track and b and ob:
            self._speed(d, ob * o.speed / b)

    def _auto_sync(self, d):
        """SYNC automático de la transición: solo si el BPM es compatible (razón 0.92-1.08, también x2 y /2)."""
        o = self.decks["B" if d.name == "A" else "A"]
        r = auto_sync_ratio(self._bpm(o) * o.speed, self._bpm(d)) if o.track else None
        if r:
            self._speed(d, r)

    def _speed(self, d, v):
        d.speed = max(0.5, min(2.0, float(v)))
        try:
            d.mpv.set_prop("speed", d.speed)
        except Exception:
            pass

    # --- control desde la API ---
    def set_genre(self, key):
        with self.lock:
            self.gtok += 1
            tok = self.gtok
            self.genre, self.fade, self.switching, self.manual = key, None, True, False
            self.queue, self.page, self.more_flag, self.loading = [], 0, True, False
        threading.Thread(target=self._switch, args=(tok, key), daemon=True).start()

    def _switch(self, tok, key):
        cfg = self.flat[key]
        try:
            first = []

            def fetch():
                tracks = self.get_tracks(key, 0)
                bc = self._bc_tracks()
                with self.lock:
                    for t in tracks:
                        self.known[tid(t)] = t
                    first.extend(self._batch(self._fresh(tracks + bc), cfg))
            th = threading.Thread(target=fetch, daemon=True)
            th.start()
            with self.lock:  # fade corto de lo que suena mientras se buscan las pistas nuevas
                ds = [(d, d.vol) for d in self.decks.values() if d.track and d.started]
            for i in range(1, 9):
                time.sleep(0.1)
                with self.lock:
                    for d, v0 in ds:
                        d.vol = v0 * (1 - i / 8)
                        self._apply(d)
            th.join()
            with self.lock:
                if tok != self.gtok:
                    return
                for d in self.decks.values():
                    self._clear(d)
                self.active, self.paused, self.switching = "A", False, False
                self._merge(first)
            if not self.queue:
                self._more(tok)  # todo ya reproducido: página siguiente o reciclado
            with self.lock:
                if tok != self.gtok:
                    return
                t = self._pop()
                if t:
                    self._load(self._act(), t, self.master)
        except Exception as ex:
            print(f"error cambiando de género: {ex}", file=sys.stderr)
            with self.lock:
                if tok == self.gtok:
                    self.switching = False

    def _set_pause(self, p):
        self.paused = p
        for d in self.decks.values():
            if d.track and not d.pre and (p or not d.hold):
                try:
                    d.mpv.set_prop("pause", p)
                except Exception:
                    pass

    def _cross(self, x):
        """Crossfader manual: ajusta A y B y pausa la automatización hasta la siguiente pista."""
        self.manual = True
        a, b = self.decks["A"], self.decks["B"]
        a.vol, b.vol = self.master * (1 - x), self.master * x
        self._apply(a)
        self._apply(b)
        f = self.fade
        if not f:
            o = self._other()
            if o.track and o.started and (x >= 0.99 if o.name == "B" else x <= 0.01):
                self._clear(self._act())
                self.active, self.manual = o.name, False
                self._announce()
            return
        to_b = f["to"].name == "B"
        if x >= 0.99 if to_b else x <= 0.01:
            self._end_fade()
        elif x <= 0.01 if to_b else x >= 0.99:
            self._clear(f["to"])
            self.fade = None

    def control(self, d):
        a, v = d["accion"], d.get("valor")
        deck = self.decks.get(d.get("deck"))
        if a == "genero":
            self.set_genre(v)
            return
        if a == "bandcamp":
            g = d["genero"]
            with self.lock:
                self.bc[g] = list(v)
                self._save_json("bandcamp.json", self.bc)
            if g == self.genre:
                threading.Thread(target=self._add_bc, args=(self.gtok, list(v)), daemon=True).start()
            return
        with self.lock:
            if a == "siguiente":
                self._next()
            elif a == "pausa":
                self._set_pause(not self.paused)
            elif a == "master":
                self.master = float(v)
                if not self.fade and not self.manual:
                    act = self._act()
                    act.vol = self.master
                    self._apply(act)
            elif a == "crossfade":
                self.crossfade = float(v)
            elif a == "cruce":
                self._cross(float(v))
            elif a == "fader":
                deck.fader = float(v)
                self._apply(deck)
            elif a == "trim":
                deck.trim = float(v)
                self._apply(deck)
            elif a == "kill":
                deck.kill = bool(v)
                self._apply(deck)
            elif a == "play" and deck.track:
                if deck.pre:  # PLAY manual del deck precargado: mezcla a mano con el crossfader
                    if deck.ready and not self.fade:
                        self.manual = True
                        self._release(deck)
                else:
                    deck.hold = not deck.hold
                    if not self.paused:
                        deck.mpv.set_prop("pause", deck.hold)
            elif a == "cue" and deck.track and not deck.pre:
                if self._playing(deck):
                    deck.mpv.command("seek", deck.cue, "absolute")
                    deck.hold = True
                    deck.mpv.set_prop("pause", True)
                else:
                    deck.cue = deck.pos
            elif a == "tempo" and deck.track:
                deck.glide = None  # tocar el tempo cancela la rampa
                self._speed(deck, v)
            elif a == "sync" and deck.track:
                deck.glide = None
                self._sync(deck)
            elif a == "seek" and deck.track and not deck.pre:
                deck.mpv.command("seek", float(v), "absolute")
                deck.pos = float(v)

    def _add_bc(self, tok, urls):
        out = []
        for u in urls:
            try:
                out += self.bc_expand(u)
            except Exception as ex:
                print(f"bandcamp {u}: {ex}", file=sys.stderr)
        with self.lock:
            if tok != self.gtok:
                return
            for t in out:
                self.known[tid(t)] = t
            self._merge(random.sample(self._fresh(out), len(self._fresh(out))), 2)

    # --- estado y cierre ---
    def state(self):
        with self.lock:
            def dk(d):
                return {"state": d.state(), "pre": d.pre, "track": d.track, "pos": round(d.pos, 2), "dur": round(d.dur, 2),
                        "vol": round(d.vol, 1), "out": round(d.out, 1), "fader": d.fader, "trim": d.trim, "kill": d.kill,
                        "speed": d.speed, "bpm": d.bpm, "cue": round(d.cue, 2), "hold": d.hold, "glide": d.glide is not None}
            nxt = next((d.track["title"] for d in self.decks.values() if d.pre and d.track), None)
            f = self.fade
            return {"motor": "mpv", "genre": self.genre, "paused": self.paused, "crossfade": self.crossfade,
                    "master": self.master, "decks": {n: dk(d) for n, d in self.decks.items()}, "active": self.active,
                    "next": nxt, "transicion": {"from": f["from"].name, "to": f["to"].name} if f else None,
                    "cola": len(self.queue), "pagina": max(1, self.page + 1), "manual": self.manual,
                    "switching": self.switching, "proximas": self.queue[:30]}

    def close(self):
        self.closed = True
        for d in self.decks.values():
            d.mpv.close()
        if self.notify:
            try:
                self.notify(None)
            except Exception:
                pass
