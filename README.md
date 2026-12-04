# Quran Video Generator & 24/7 Scheduler (Raspberry Pi)

Generador automático de vídeos del Sagrado Corán con subtítulos multilingües (`ES`, `FR`, `EN`), texto árabe sin errores de fuentes (`Scheherazade` + `KFGQPC Uthmanic Script HAFS` para números coránicos), miniaturas automáticas y programación diaria 24/7 con subida a YouTube (y soporte para TikTok/Instagram vía **UploadVerse**), controlado desde una interfaz web minimalista.

---

## Instalación rápida (Raspberry Pi OS / Linux)

```bash
bash install.sh
```

Esto instala `ffmpeg`, fuentes (`Scheherazade`, `KFGQPC Uthmanic Script HAFS`, `DejaVu Sans`), crea el entorno virtual compartido (`../.venv`) e instala las dependencias de Python.

### Autenticación YouTube (obligatoria la primera vez para subir y crear playlists)

```bash
cd ../UploadVerse
../.venv/bin/video-publisher auth youtube
```

---

## Uso (1 solo comando o doble clic)

```bash
python3 app.py
```

También puedes hacer doble clic en `QuranScheduler.desktop`.

Opciones disponibles:
- `python3 app.py --port 5050` — cambia el puerto web (por defecto `5050`).
- `python3 app.py --autostart` — arranca automáticamente el scheduler 24/7 al iniciar.
- `python3 app.py --no-browser` — no abre el navegador automáticamente (útil por SSH).

Abre en tu navegador:
- Local: `http://127.0.0.1:5050`
- Red local: `http://<IP-Raspberry>:5050`

---

## Qué puedes hacer desde la Web UI

1. **Control & Status**:
   - **Start 24/7 / Stop 24/7**: publica 1 vídeo diario a la hora configurada y borra los archivos tras subirlo para no llenar la tarjeta SD.
   - **Run Next Now**: ejecuta inmediatamente el siguiente vídeo de la cola.
   - **Stop Task**: detiene la generación o subida en curso.
2. **Quick Test Run**:
   - Elige recitador, surah (`1–114`), idioma, orientación (`horizontal` 16:9 / `vertical` 9:16), fondo (`image` / `video`) y playlist opcional.
   - Marca **Upload after generation** y **Delete files after upload** si quieres probar el flujo completo hasta YouTube, o déjalos desmarcados para solo generar y revisar el vídeo localmente.
3. **24/7 Queue Configuration**:
   - Selecciona entre los **19 recitadores árabes verso-por-verso** (todos con foto de perfil y bitrate verificado), rango de surahs (`From`–`To`), idiomas, plataformas y hora diaria.
   - **YouTube Playlist**: introduce un Playlist ID existente o activa **Auto-create playlist per reciter if missing** para que se cree automáticamente una playlist por recitador/idioma y todos sus vídeos restantes se añadan a ella.
4. **Created Files (`outputs/`)**: previsualiza, descarga o limpia los vídeos, miniaturas y JSON generados.
5. **Live Log**: muestra en tiempo real la salida del scheduler y FFmpeg.

Consulta [`SCHEDULER_UI_GUIDE.md`](SCHEDULER_UI_GUIDE.md) para más detalles.

---

## Estructura del proyecto

```
├── app.py                     # Lanzador único (Web UI + Scheduler 24/7)
├── QuranScheduler.desktop     # Acceso directo de escritorio
├── run_complete_workflow.py   # Orquestador de generación y miniaturas
├── config.yaml                # Configuración de vídeo, fuentes y FFmpeg
├── install.sh                 # Instalador para Raspberry Pi OS
├── requirements.txt           # Dependencias Python
├── quran_scheduler/           # Daemon 24/7, API Flask, estado y Web UI
├── src/                       # Motor de audio, subtítulos ASS, vídeo y metadatos
├── inputs/                    # Fondos, recursos y fotos de los 19 recitadores
└── archive/                   # Scripts y guías antiguas (no usados por app.py)
```
