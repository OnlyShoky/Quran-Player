# Tutorial de uso

Ejecuta todo desde la raíz. `./run.sh` usa `.venv` y fija el directorio de trabajo correcto.

## Ayuda y diagnóstico

```bash
./run.sh --help
./run.sh generate-video --help
./run.sh list-reciters
./run.sh list-reciters --format json
./run.sh validate-config
```

`list-reciters` usa la API y necesita Internet. `validate-config` no renderiza vídeo.

## Generar una sura completa

Sintaxis:

```bash
./run.sh generate-video --surah NUMERO --reciter ID --reciter-name "NOMBRE" [opciones]
```

Ejemplo:

```bash
./run.sh generate-video --surah 112 --reciter ar.husary \
  --reciter-name "Mahmoud Khalil Al-Husary" --language fr \
  --orientation horizontal --background-type image
```

El resultado es `outputs/ID/NUMERO_IDIOMA_ORIENTACION.mp4`, con JSON de metadata y PNG de miniatura junto a él.

| Opción | Uso real |
| --- | --- |
| `--surah` | Obligatoria, 1–114. Genera la sura completa. |
| `--reciter` | Obligatoria; ID de AlQuran Cloud, por ejemplo `ar.alafasy`. |
| `--reciter-name` | Nombre visible en títulos, metadata e introducción. |
| `--language` | `es` (por defecto), `fr` o `en`. |
| `--orientation` | `horizontal` (por defecto) o `vertical`. |
| `--bitrate` | Bitrate de audio de la descarga: normalmente `64` o `128`; por defecto `128`. |
| `--background-type` | `image` o `video`; sin esta opción toma el valor de `config.yaml`. |
| `--background-start-time` | Segundos no negativos que se saltan en un fondo de vídeo. |
| `--no-basmalah` | Omite la introducción basmalah donde corresponda. |
| `--duration-no-basmalah` | Introducción silenciosa si no existe ese audio; por defecto `2.0`. |
| `--playlist-id` | Solo se añade al JSON de metadata. |
| `--dry-run` | Valida argumentos sin descargar ni renderizar. |
| `--log-level` | `DEBUG`, `INFO`, `WARNING` o `ERROR`. |

`--publish-now`, `--schedule` y `--upload` son banderas heredadas del CLI original; no implementan subida en este paquete standalone.

## Fondos, tipografías y personalización

- Imagen horizontal: `inputs/backgrounds/background.png`.
- Vídeo horizontal: `inputs/resources/videoHorizontalDark.mp4`.
- Imagen vertical: `inputs/backgrounds/backgroundVertical.jpg`.
- Vídeo vertical: `inputs/backgrounds/videoVertical.mp4`.

Edita `config.yaml` para cambiar rutas, códec, CRF, preset, dimensiones o tamaños. Las fuentes configuradas son `Noto Naskh Arabic` y `DejaVu Sans`. Para rutas alternativas, copia `.env.example` a `.env` y establece `INPUT_DIR`, `OUTPUT_DIR` o `TEMP_DIR`.

Para menor consumo en la Pi usa `--background-type image`; también puedes usar `preset: ultrafast` en `config.yaml` si aceptas menor eficiencia de compresión.

## Miniaturas panorámicas

Además del PNG junto al vídeo, el generador preserva la herramienta de tres secciones:

```bash
.venv/bin/python src/core/generate_thumbnail.py \
  --surah 114 --reciter ar.alafasy \
  --reciter-name "Mishary Rashid Alafasy" --language es
```

Genera `outputs/thumbnails/thumb_114_es_1.jpg`, `_2.jpg` y `_3.jpg`. Acepta `--background-path ruta/imagen.jpg`.

## Solución de problemas

- `FFmpeg not found`: ejecuta `ffmpeg -version` o define `FFMPEG_PATH=/ruta/a/ffmpeg` en `.env`.
- Falta filtro ASS: `ffmpeg -filters | grep ass`; reinstala `ffmpeg` desde APT.
- Árabe incorrecto: `fc-match "Noto Naskh Arabic"`; instala `fonts-noto-core`.
- Descarga fallida: verifica Internet y AlQuran Cloud; los audios se descargan en tiempo de ejecución.
- Renderización lenta: usa imagen de fondo y libera CPU/RAM.
