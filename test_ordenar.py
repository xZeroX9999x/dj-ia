"""Test de ordenar_headhunterz.py (sin pytest)."""
import tempfile
from pathlib import Path

from mutagen.id3 import ID3, TIT2, TPE1, TDRC, TPUB

from ordenar_headhunterz import clasificar, principal

H, E, R = "Headhunterz_Hardstyle", "EDM_Descartado", "Headhunterz_Rawstyle"


def i(title, artist="Headhunterz", date="", label=""):
    return {"title": title, "artist": artist, "date": date, "label": label}


casos = [
    (i("Scrap Attack", date="2009", label="Scantraxx"), H),
    (i("Dharma", "Headhunterz & KSHMR", "2016", "Spinnin Records"), E),
    (i("Colors", date="2016", label="Ultra Music"), E),
    (i("Destiny", date="2017"), H),
    (i("Our Church", "Headhunterz & Sub Zero Project", "2019"), R),
    (i("Kaskade - Lessons In Love (Headhunterz Remix)", date="2012", label="Ultra Music"), H),
    (i("X (Raw Edit)", date="2020"), R),
    (i("Rise Up (Rawstyle Edit)", date="2020"), R),  # "raw" al inicio de palabra también cuenta
    (i("Drawn", date="2020"), H),  # "raw" dentro de otra palabra no cuenta
    (i("Orange Heart"), H),
]
for info, esperado in casos:
    cat, motivo = clasificar(info)
    assert cat == esperado, (info["title"], cat, motivo)

# Prueba de extremo a extremo con mp3 que solo tienen tag ID3
archivos = [
    ("a.mp3", "Scrap Attack", "Headhunterz", "2009", "Scantraxx", H),
    ("b.mp3", "Dharma", "Headhunterz & KSHMR", "2016", "Spinnin Records", E),
    ("c.mp3", "Our Church", "Headhunterz & Sub Zero Project", "2019", "Art of Creation", R),
]
with tempfile.TemporaryDirectory() as tmp:
    for nombre, t, a, d, l, _ in archivos:
        ruta = Path(tmp) / nombre
        ruta.touch()
        tag = ID3()
        tag.add(TIT2(encoding=3, text=t))
        tag.add(TPE1(encoding=3, text=a))
        tag.add(TDRC(encoding=3, text=d))
        tag.add(TPUB(encoding=3, text=l))
        tag.save(str(ruta))
    principal(tmp, mover=True)
    for nombre, *_, cat in archivos:
        assert (Path(tmp) / cat / nombre).exists(), (nombre, cat)

print("OK")
