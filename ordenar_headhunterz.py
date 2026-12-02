"""Ordena archivos de audio locales de Headhunterz en 3 carpetas según sus metadatos.

Script independiente: no importa server.py. Usa mutagen, que NO está en
requirements.txt porque la app no lo necesita (solo este script).

Uso: python ordenar_headhunterz.py CARPETA [--mover]
Sin --mover solo simula e imprime la tabla categoría | año | sello | archivo | motivo.
"""
import argparse
import re
import shutil
from pathlib import Path

import mutagen
from mutagen.id3 import ID3

EXTENSIONES = {".mp3", ".flac", ".wav", ".m4a", ".ogg"}
CATEGORIAS = ("EDM_Descartado", "Headhunterz_Rawstyle", "Headhunterz_Hardstyle")

RAW_TITULOS = ["our church", "say my name", "amen", "before i wake",
               "lost without you", "the hunter and the prey"]
RAW_COLABS = ["sub zero project", "vertile", "rebelion", "warface", "d-sturb", "sefa"]
EDM_SELLOS = ["spinnin", "revealed", "ultra", "mainstage"]
EDM_COLABS = ["w&w", "r3hab", "kshmr", "skytech", "crystal lake", "steve aoki", "conro"]


def _val(tags, *claves):
    """Primer valor no vacío de tags para las claves dadas, como texto."""
    for c in claves:
        v = tags.get(c)
        if v:
            return str(v[0]) if isinstance(v, list) else str(v)
    return ""


def leer(path):
    """Devuelve dict con title, artist, date, label (cadenas, posiblemente vacías)."""
    path = Path(path)
    try:
        f = mutagen.File(str(path), easy=False)
        tags = f.tags if f is not None else None
    except Exception:
        tags = None
    if not tags and path.suffix.lower() in (".mp3", ".wav"):
        try:
            tags = ID3(str(path))
        except Exception:
            tags = None
    tags = tags or {}
    if path.suffix.lower() == ".m4a":
        t, a, d, l = _val(tags, "\xa9nam"), _val(tags, "\xa9ART"), _val(tags, "\xa9day"), ""
    elif path.suffix.lower() in (".flac", ".ogg"):
        t, a, d = _val(tags, "TITLE", "title"), _val(tags, "ARTIST", "artist"), _val(tags, "DATE", "date")
        l = _val(tags, "LABEL", "label", "ORGANIZATION", "organization")
    else:
        t, a = _val(tags, "TIT2"), _val(tags, "TPE1")
        d, l = _val(tags, "TDRC", "TYER"), _val(tags, "TPUB")
    return {"title": t or path.stem, "artist": a, "date": d, "label": l}


def _hay(texto, frase):
    """Coincidencia por palabra/frase completa."""
    return re.search(r"(?<!\w)" + re.escape(frase) + r"(?!\w)", texto) is not None


def _anio_mes(fecha):
    m = re.search(r"(\d{4})(?:-(\d{1,2}))?", str(fecha or ""))
    if not m:
        return None, None
    return int(m.group(1)), int(m.group(2)) if m.group(2) else None


def clasificar(info):
    """Función pura: (categoría, motivo) según las reglas, en orden."""
    titulo = (info.get("title") or "").lower()
    artista = (info.get("artist") or "").lower()
    sello = (info.get("label") or "").lower()
    anio, mes = _anio_mes(info.get("date"))
    ta = titulo + " " + artista

    if _hay(titulo, "headhunterz remix"):
        return "Headhunterz_Hardstyle", "remix de Headhunterz"
    if anio == 2017 and (_hay(titulo, "destiny") or _hay(titulo, "landslide")):
        return "Headhunterz_Hardstyle", "excepción 2017"
    if any(_hay(titulo, f) for f in RAW_TITULOS):
        return "Headhunterz_Rawstyle", "título rawstyle"
    if any(_hay(ta, c) for c in RAW_COLABS):
        return "Headhunterz_Rawstyle", "colaboración rawstyle"
    if anio and anio >= 2018 and re.search(r"(?<!\w)raw", titulo):
        return "Headhunterz_Rawstyle", "'raw' en título (2018+)"
    colab_edm = next((c for c in EDM_COLABS if _hay(ta, c)), None)
    en_periodo = anio is not None and (2014 <= anio < 2017 or (anio == 2017 and (mes is None or mes <= 6)))
    if en_periodo and any(s in sello for s in EDM_SELLOS):
        return "EDM_Descartado", f"sello EDM en {anio}"
    if colab_edm:
        return "EDM_Descartado", f"colabora con {colab_edm}" + ("" if anio or sello else " (sin fecha/sello)")
    if anio is None and not sello:
        return "Headhunterz_Hardstyle", "sin fecha/sello"
    return "Headhunterz_Hardstyle", f"resto ({anio or '?'} {sello or 'sin sello'})"


def principal(carpeta, mover=False):
    """Clasifica los audios de CARPETA (no recursivo); con mover=True los mueve."""
    carpeta = Path(carpeta)
    if mover:
        for c in CATEGORIAS:
            (carpeta / c).mkdir(exist_ok=True)
    print("categoría | año | sello | archivo | motivo")
    for p in sorted(carpeta.iterdir()):
        if not p.is_file() or p.suffix.lower() not in EXTENSIONES:
            continue
        info = leer(p)
        cat, motivo = clasificar(info)
        print(f"{cat} | {_anio_mes(info['date'])[0] or '-'} | {info['label'] or '-'} | {p.name} | {motivo}")
        if mover:
            destino = carpeta / cat / p.name
            if destino.exists():
                print(f"  AVISO: ya existe {destino}; se salta")
                continue
            shutil.move(str(p), str(destino))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("carpeta")
    ap.add_argument("--mover", action="store_true", help="mueve los archivos (por defecto solo simula)")
    args = ap.parse_args()
    principal(args.carpeta, args.mover)
