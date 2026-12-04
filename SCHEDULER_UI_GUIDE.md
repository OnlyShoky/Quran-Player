# Quran Video Scheduler & Studio — Guía rápida

Interfaz web unificada para controlar el generador de vídeos del Corán, ejecutar pruebas sin publicar y automatizar la publicación diaria 24/7 en Raspberry Pi.

---

## 1. Cómo arrancarlo (1 solo comando o doble clic)

Desde la carpeta del proyecto:

```bash
python3 app.py
```

O directamente:

```bash
./app.py
```

También puedes hacer doble clic en `QuranScheduler.desktop` (abre la terminal y lanza automáticamente la web).

Opciones útiles:
- `python3 app.py --port 5050` — cambia el puerto (por defecto `5050`).
- `python3 app.py --autostart` — arranca automáticamente el scheduler 24/7 al iniciar.
- `python3 app.py --no-browser` — no abre el navegador automáticamente (útil por SSH).

Al arrancar verás las URLs en pantalla:
- **Local:** `http://127.0.0.1:5050`
- **Red local (desde tu PC o móvil):** `http://<IP-de-tu-Raspberry>:5050`

---

## 2. Qué puedes hacer desde la Web UI

### Barra superior (`Control & Status`)
- **▶ Start 24/7 / ⏹ Stop 24/7**: Inicia o detiene el ciclo automático diario (1 vídeo al día a la hora configurada).
- **⚡ Run Next Now**: Ejecuta inmediatamente el siguiente vídeo de la cola (genera + sube + limpia si está activado).
- **🛑 Stop Task**: Cancela la generación o subida que esté en curso.
- Muestra el estado actual (`idle`, `generating`, `uploading`, `waiting`, `done`, `error`), el espacio libre en disco y la hora de la próxima publicación.

### Pestaña `⚙️ Configure & Test Run`
1. **Quick Test Run (arriba)**:
   - Elige **1 recitador**, **1 surah (1–114)**, **idioma (`es`/`fr`/`en`)**, **orientación (`horizontal`/`vertical`)** y **fondo (`image`/`video`)**.
   - Pulsa **🧪 Generate Test Video**: genera el vídeo, la miniatura y el JSON **sin subirlo a ninguna plataforma** y **sin borrarlo**, para que puedas revisarlo.
2. **24/7 Scheduler Queue Configuration (abajo)**:
   - **From Surah / To Surah**: rango de surahs a generar (ej. `1` a `114`, o `78` a `114`).
   - **Daily Publish Time**: hora diaria de publicación (ej. `10:00`).
   - **Orientation** (`horizontal` 16:9 / `vertical` 9:16) y **Background Type** (`image` / `video` + `Skip Intro`).
   - **Languages**: `ES`, `FR`, `EN`.
   - **Upload Platforms**: `YouTube`, `TikTok`, `Instagram`.
   - **Delete files after upload**: borra `.mp4`, `.png`, `.json`, `temp/` y `.mp3` tras subir cada vídeo para no llenar la tarjeta SD.
   - **Reciters in Queue**: selecciona uno, varios o todos los **19 recitadores** disponibles.
   - Pulsa **💾 Save & Build Queue** para guardar la configuración y reconstruir la cola.

### Pestaña `🎬 Created Files`
- Lista todos los archivos `.mp4`, `.png`, `.jpg` y `.json` que están actualmente en `outputs/`, con su tamaño y enlace directo para abrir o descargar desde el navegador.
- Botón **🗑️ Clean All Outputs** para liberar espacio manualmente.

### Pestañas `📋 Queue`, `✅ Published` y `🎙️ Reciters`
- **Queue**: próximos elementos en cola con recitador, surah, idioma y bitrate.
- **Published**: historial de vídeos ya publicados con fecha relativa.
- **Reciters**: los 19 recitadores árabes verso-por-verso con su foto de perfil y bitrate verificado en el CDN.

### Panel inferior `📄 Live Log`
- Muestra en vivo las últimas 120 líneas de `logs/scheduler.log` (incluyendo la salida de generación y FFmpeg).

---

## 3. Arquitectura implementada

| Archivo | Función |
|---|---|
| `app.py` | Lanzador único (activa `.venv`, arranca Flask + abre navegador) |
| `quran_scheduler/scheduler.py` | Controlador del daemon 24/7, ejecución asíncrona y limpieza de disco |
| `quran_scheduler/monitor.py` | Servidor Flask con API REST y servicio de archivos/perfiles |
| `quran_scheduler/state.py` | Estado persistente y configuración en `scheduler_state.json` |
| `quran_scheduler/reciters.json` | Catálogo de los 19 recitadores con foto y bitrate CDN (`128`/`64`/`48`/`32`) |
| `quran_scheduler/templates/index.html` | Interfaz web minimalista |
| `run_complete_workflow.py` | Soporta `--language` y `--bitrate` dinámicos por recitador |
