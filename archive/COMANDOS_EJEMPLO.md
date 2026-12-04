# Guía de Comandos: Generación y Subida de Vídeos (Raspberry Pi)

Este manual contiene los comandos exactos y actualizados para:
1. **Generar vídeos sin subir** (individual o los 3 idiomas con miniaturas panorámicas).
2. **Subir vídeos ya generados** (sin volver a renderizar) a **YouTube, TikTok e Instagram**.
3. **Flujo completo automatizado** (generar + miniaturas + programar + subir).
4. **Estado de UploadVerse y el entorno virtual unificado**.

---

## 0. Entorno Virtual Unificado (`/home/shoky/dev/projects/.venv`)

* Se ha creado y configurado un **único entorno virtual compartido** en `/home/shoky/dev/projects/.venv`.
* Tanto `QuranVideoGenerator_RaspberryPi` como `UploadVerse` comparten este entorno mediante enlaces simbólicos `.venv`.
* Todas las dependencias (FFmpeg wrappers, Google API Client, Selenium, Undetected Chromedriver, etc.) están instaladas y compartidas.

---

## 1. Comandos para SUBIR VÍDEOS YA GENERADOS (`--upload-only`)

Utiliza estos comandos cuando ya tengas el vídeo generado en `outputs/` y solo quieras publicarlo sin perder tiempo codificando:

### A. Subir a YouTube (Shorts o vídeo horizontal)
```bash
./run.sh run_complete_workflow.py --surah 109 --upload-only --platforms youtube
```

### B. Subir a TikTok
```bash
./run.sh run_complete_workflow.py --surah 109 --upload-only --platforms tiktok
```

### C. Subir a Instagram Reels
```bash
./run.sh run_complete_workflow.py --surah 109 --upload-only --platforms instagram
```

### D. Subir a TODAS las plataformas a la vez (YouTube, TikTok, Instagram)
```bash
./run.sh run_complete_workflow.py --surah 109 --upload-only --platforms youtube tiktok instagram
```

---

## 2. Comandos para SOLO GENERAR VÍDEO (Sin Subir)

### Opción A: Orquestador Completo - Vídeos Verticales (ES, FR, EN + 3 Miniaturas Panorámicas)
Genera la Sura en los 3 idiomas (9:16) y crea las 3 miniaturas panorámicas para el grid de TikTok:
```bash
./run.sh run_complete_workflow.py --surah 109 --skip-publish
```

*Con limpieza previa:*
```bash
./run.sh run_complete_workflow.py --surah 109 --clean --skip-publish
```

### Opción B: Orquestador Completo - Vídeos Horizontales (16:9 para YouTube)
Genera la Sura en los 3 idiomas en horizontal (1920x1080) y crea automáticamente las miniaturas 16:9 (`.png`) correspondientes a cada vídeo:
```bash
./run.sh run_complete_workflow.py --surah 109 --orientation horizontal --skip-publish
```

*Con limpieza previa:*
```bash
./run.sh run_complete_workflow.py --surah 109 --orientation horizontal --clean --skip-publish
```

### Opción C: Generar un único vídeo individual

* **Vertical (Shorts / Reels / TikTok):**
```bash
./run.sh generate-video \
  --surah 109 \
  --reciter ar.alafasy \
  --reciter-name "Mishary Rashid Alafasy" \
  --language es \
  --orientation vertical \
  --background-type image
```

* **Horizontal (YouTube 16:9 tradicional):**
```bash
./run.sh generate-video \
  --surah 109 \
  --reciter ar.alafasy \
  --reciter-name "Mishary Rashid Alafasy" \
  --language es \
  --orientation horizontal \
  --background-type image
```

---

## 3. Comandos para FLUJO COMPLETO (Generar + Subir en un solo paso)

### A. Vídeos Verticales (TikTok, Instagram Reels, YouTube Shorts):
Genera automáticamente los vídeos verticales (ES, FR, EN), crea las miniaturas panorámicas de 3 secciones, asigna los horarios en el JSON (`18:00`, `20:00`, `22:00`) y ejecuta la subida:
```bash
./run.sh run_complete_workflow.py --surah 109 --platforms youtube tiktok instagram
```

### B. Vídeos Horizontales (Subir a YouTube tradicional en 16:9 con miniatura 16:9):
```bash
./run.sh run_complete_workflow.py --surah 109 --orientation horizontal --platforms youtube
```

### C. Subir vídeos horizontales ya generados previamente (sin renderizar de nuevo):
```bash
./run.sh run_complete_workflow.py --surah 109 --orientation horizontal --upload-only --platforms youtube
```

---

## 4. Estado de Verificación de Credenciales en UploadVerse

Ejecuta el chequeo de estado de `UploadVerse` en cualquier momento con:
```bash
/home/shoky/dev/projects/.venv/bin/python /home/shoky/dev/projects/UploadVerse/cli/main.py status
```

* **YouTube**: **Autenticado y Activo** (`client_secrets.json` y `youtube_token.pickle` validados y refrescados con éxito).
* **TikTok**: Sesión detectada en `data/sessions/tiktok_session.pkl` y `data/cookies/tiktok_cookies.pkl`.
* **Instagram**: Sesión detectada en `data/sessions/instagram_session.pkl` y `data/cookies/instagram_cookies.pkl`.

---

## 5. Resumen de Opciones del Orquestador (`run_complete_workflow.py`)

| Parámetro | Valor por defecto | Descripción |
| :--- | :--- | :--- |
| `--surah` | `114` | Número de la sura (1–114). |
| `--reciter` | `ar.alafasy` | Identificador del recitador en la API. |
| `--reciter-name` | `Mishary Rashid Alafasy` | Nombre completo visible en títulos y portadas. |
| `--orientation` | `vertical` | `vertical` (9:16) o `horizontal` (16:9). |
| `--background-type`| `image` | `image` (óptimo en Pi) o `video`. |
| `--skip-publish` | `False` | **Solo genera vídeo y miniaturas (no sube).** |
| `--upload-only` | `False` | **Solo sube los archivos ya existentes (no renderiza).** |
| `--clean` | `False` | Borra archivos anteriores de esa sura antes de procesar. |
| `--platforms` | `tiktok instagram` | Plataformas destino: `youtube`, `tiktok`, `instagram`. |
| `--skip-intro` | `None` | Segundos o timestamp a omitir del inicio del fondo. |
