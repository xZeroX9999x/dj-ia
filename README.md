# DJ IA

DJ automático y local: eliges un **género** y mezcla canciones con crossfade, con dos decks, forma de onda, BPM, SYNC y precarga de la siguiente pista como haría un DJ. La selección por género es estricta (palabras clave, artistas propios del subgénero y filtros contra mezclas, reacciones y basura).

**No descarga audio.** Todo se reproduce en streaming. El análisis (BPM, onda, beats) guarda solo números en `cache/`.

## Fuentes

- **SoundCloud**: búsqueda y reproducción.
- **YouTube Music**: solo canciones de audio oficial.
- **Bandcamp**: no se busca automáticamente (su buscador bloquea a los programas). Pega en el panel de géneros la página de un artista o sello (p. ej. `https://artista.bandcamp.com`) y sus pistas se mezclan en el género activo.

## Requisitos

- Python 3.12 o superior
- `pip install -r requirements.txt` (yt-dlp, numpy, ytmusicapi)
- [ffmpeg](https://ffmpeg.org/) en el PATH (para el análisis de audio)
- [mpv](https://mpv.io/) solo si usas el motor mpv (móvil)

## PC (Windows)

1. `pip install -r requirements.txt`
2. Instala ffmpeg y comprueba que `ffmpeg -version` funciona en una terminal nueva.
3. Doble clic en `iniciar-dj.bat` (o `python server.py` y abre http://127.0.0.1:8000).

Con este motor ("navegador") la música sale de las páginas incrustadas (SoundCloud, YouTube) y del reproductor del navegador; la pestaña debe seguir abierta.

## Android (Termux): sigue sonando con la pantalla bloqueada

1. Instala **Termux** y **Termux:API** desde [F-Droid](https://f-droid.org/) (las versiones de Google Play están desactualizadas).
2. En Termux:
   ```
   pkg install git
   git clone https://github.com/xZeroX9999x/dj-ia.git
   cd dj-ia
   bash instalar-termux.sh
   bash iniciar-termux.sh
   ```
3. Desactiva la **optimización de batería** para Termux (Ajustes de Android → Aplicaciones → Termux → Batería → Sin restricciones). Si no, el sistema puede cortar la música.

En Termux el motor por defecto es **mpv**: el servidor hace de DJ con dos procesos mpv y el navegador solo muestra el estado y envía órdenes, así que puede dormir sin que la música se pare. Con Termux:API hay una notificación persistente con botones **Pausa** y **Siguiente**. `iniciar-termux.sh` mantiene el wake-lock mientras corre.

## iPhone u otros dispositivos

Termux no existe en iOS. Ejecuta DJ IA en un PC o en un Android con la opción `--red` y abre la URL con clave desde el otro dispositivo, en la misma Wi-Fi:

```
python server.py --red            # PC
bash iniciar-termux.sh --red      # Android
```

El servidor imprime algo como `http://192.168.1.20:8000/?k=CLAVE`. La clave es aleatoria en cada arranque y se guarda en una cookie. Sin clave, el servidor responde 401. No expongas el puerto a internet.

## Opciones de `server.py`

| Opción | Qué hace |
|---|---|
| `--puerto N` | Puerto (8000 por defecto). |
| `--red` | Escucha en la red local y exige clave. |
| `--motor navegador\|mpv` | Motor de reproducción (mpv por defecto en Termux, navegador en el resto). |
| `--mpv RUTA` | Ruta de mpv si no está en el PATH. |

## Controles

- **Géneros**: panel plegable por secciones. Al elegir uno empieza la sesión (el clic permite al navegador reproducir audio).
- **Siguiente**, **Pausa**, volumen maestro, **crossfade** (0–15 s) y crossfader manual (pausa la automatización hasta la siguiente pista).
- Por deck: **PLAY**, **CUE**, **SYNC**, tempo, fader de canal, **TRIM** y **KILL**. El deck libre queda precargado ("CUE · lista").
- La onda superior es clicable y se maneja con las flechas del teclado (±5 s).
- **Voz del DJ** (modo navegador): anuncia las pistas con la voz del navegador.
- **Analizar audio real**: usa la captura de la pestaña para animar la onda con el sonido real (opcional).

## Limitaciones

- SoundCloud no permite cambiar el tempo en el modo navegador (en mpv sí).
- Bandcamp solo entra por las cajas de artista o sello.
- No hay ecualizador real: las fuentes incrustadas no permiten procesar su audio.
- Los resultados dependen de lo que devuelvan SoundCloud y YouTube Music; algunas pistas pueden no estar disponibles en tu país.

## Pruebas

`python test_filter.py` (sin red y sin mpv).
