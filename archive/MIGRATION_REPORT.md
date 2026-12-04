# Informe de migración Windows → Raspberry Pi OS ARM64

## Arquitectura analizada

El punto de entrada es `src.cli.main`: consulta AlQuran Cloud, descarga y concatena audio, genera subtítulos ASS, renderiza con FFmpeg y crea MP4, JSON y PNG. Los dos flujos n8n de referencia se conservan en `project_reference/workflows/`, pero no se necesitan al ejecutar.

`UploadVerse` es un proyecto separado de publicación y el README del generador lo declara opcional. No se incluyó porque requiere credenciales/sesiones personales y automatización de navegador; este paquete no depende de él. El directorio `D:\ffmpeg` contenía ejecutables Windows incompatibles con ARM64; se sustituyen por el paquete APT `ffmpeg` de Raspberry Pi OS.

## Adaptaciones realizadas solo en la copia

- Se eliminaron referencias Windows y el forzado de `ffmpeg.exe` de la herramienta de miniaturas.
- Se añadieron `run.sh`, `install.sh` y `test.sh`, con entorno aislado `.venv`.
- Se añadieron `--background-type` y `--background-start-time` al CLI para exponer parámetros ya existentes.
- `Arial` se sustituyó por `DejaVu Sans`; se mantiene `Noto Naskh Arabic` y el instalador prepara ambas.
- Se corrigieron fondos: el original apuntaba a un archivo horizontal inexistente y a uno vertical de 9.8 GB. Esta copia incluye `videoHorizontalDark.mp4` y `videoVertical.mp4`.
- `requirements.txt` se redujo a módulos importados por el generador.
- Se retiraron cachés Python, tests, entorno virtual, outputs, logs y archivos temporales.

## Recursos

Se incluyen código runtime, configuración, flujos n8n de referencia, cuatro perfiles de recitadores, fondos de imagen y dos fondos de vídeo funcionales (~110 MB), más directorios vacíos de salida/temporal.

Se excluyen resultados previos, cachés, sesiones/tokens de UploadVerse y cuatro fondos no referenciados de aproximadamente 35 GB (`backgroundVideo1`, `backgroundVideo2`, `backgroundVolcano`, `videoplayback`). Los audios y ASS de recitadores se generan/descargan durante la ejecución, por lo que no son requeridos para crear vídeos nuevos.

## Prueba e integridad

No se ha ejecutado esta distribución en una Raspberry Pi ARM64 desde el entorno actual. `bash test.sh` en la Pi comprueba FFmpeg/libass y fuentes, genera realmente la sura 114 con recursos incluidos y valida el MP4 con `ffprobe`.

No se escribieron los originales. Los estados Git iniciales ya tenían cambios del usuario: `quran_workflow` en `run_complete_workflow.py` y `run_workflow.py`; `UploadVerse` en `app.py` y `data/safety/rate_limits.json`. La distribución no hace referencia a `D:\`, `ffmpeg.exe`, `UploadVerse` ni `quran_workflow` en el runtime.
