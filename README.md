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

## Android (APK, sin Termux)

Cada push a `main` compila dos APK en GitHub Actions (pestaña **Actions** → último run de **APK Android**): artefacto `dj-ia-telefono` (teléfonos, 64 bits) y `dj-ia-android-tv` (Android TV, 32 y 64 bits; también sirve en cualquier teléfono). Instálala permitiendo "orígenes desconocidos" o con `adb install -r dj-ia-telefono-<versión>.apk`.

- Lleva Python, yt-dlp, numpy y ytmusicapi dentro; la interfaz es la misma página web. Usa el puerto 8765, así que puede convivir con Termux (8000).
- Sigue sonando al cambiar de app o bloquear la pantalla (servicio en primer plano con notificación "DJ IA"). Para apagarla del todo, quítala de las apps recientes.
- El análisis de audio (onda, beats, BPM) usa los decodificadores de Android en lugar de ffmpeg.
- La notificación "DJ IA" tiene botones **Pausa / Reanudar** y **Siguiente**.
- Sin Node.js dentro: si YouTube Music falla, SoundCloud y Bandcamp siguen funcionando; para todo completo, Termux.

## Android (Termux): sigue sonando con la pantalla bloqueada

1. Instala **Termux**, **Termux:API** y **Termux:Widget** desde [F-Droid](https://f-droid.org/) (las versiones de Google Play están desactualizadas).
2. En Termux, un solo bloque (copiar y pegar):
   ```
   pkg install -y git && git clone https://github.com/xZeroX9999x/dj-ia.git && cd dj-ia && bash instalar-termux.sh
   ```
3. Para usarlo: `bash iniciar-termux.sh` (abre el navegador solo). `instalar-termux.sh` también crea el atajo **DJ-IA** para Termux:Widget (añade el widget a la pantalla de inicio). Si falta algo, `iniciar-termux.sh` vuelve a instalarlo automáticamente.
4. Actualizar: `bash actualizar.sh` (`git pull` sin pisar tus cambios, más yt-dlp y ytmusicapi).
5. Comprobar el estado: `python doctor.py` (tabla ✓/✗ con la solución de cada cosa que falte; `--json` para otros programas).

En Termux el motor por defecto es **mpv**: el servidor hace de DJ con dos procesos mpv y el navegador solo muestra el estado y envía órdenes, así que puede dormir sin que la música se pare. Con Termux:API hay una notificación persistente con botones **Pausa** y **Siguiente**. `iniciar-termux.sh` mantiene el wake-lock mientras corre. La salida de audio de Android se elige sola (aaudio, luego opensles).

## Si algo falla

- Ejecuta `python doctor.py`: te dice qué falta y cómo arreglarlo.
- **La música se corta con la pantalla bloqueada**: quita la optimización de batería de Termux (Ajustes de Android → Aplicaciones → Termux → Batería → Sin restricciones). `instalar-termux.sh` puede abrir esos ajustes por ti.
- **YouTube Music falla o avisa de "JavaScript runtime"**: instala Node.js (`pkg install nodejs-lts` en Termux) y `pip install --upgrade "yt-dlp[default]"`. `actualizar.sh` lo hace.
- **Sin sonido en Android**: mira que mpv esté instalado (`mpv --version`) y que Termux no tenga restringida la batería.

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
