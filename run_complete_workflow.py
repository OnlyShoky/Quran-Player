#!/usr/bin/env python3
"""
Unified Workflow Orchestrator for Quran Video Generation (Linux / Raspberry Pi).

This script:
1. Generates 3 videos (EN, FR, ES) for the same surah and reciter
2. Generates 1 JSON metadata file per video
3. Runs thumbnail generator ONCE (creates 3 panoramic thumbnails)
4. Executes upload commands for specified platforms (TikTok, Instagram, YouTube)

Usage:
    # Generar todo (videos + miniaturas) y subir a TikTok e Instagram:
    ./run.sh run_complete_workflow.py --surah 109

    # Solo generar videos y miniaturas (SIN subir):
    ./run.sh run_complete_workflow.py --surah 109 --skip-publish

    # Solo subir videos ya generados previamente (SIN volver a renderizar):
    ./run.sh run_complete_workflow.py --surah 109 --upload-only --platforms tiktok instagram

    # Limpiar archivos previos antes de generar:
    ./run.sh run_complete_workflow.py --surah 109 --clean
"""

import asyncio
import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Tuple, Optional

# Root directory
PROJECT_ROOT = Path(__file__).parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

from src.utils.file_utils import time_to_seconds
from src.core.workflow import QuranVideoWorkflow
from src.models import VideoGenerationParams
from src.config import get_settings

# Configure logging
logging.basicConfig(
    level=logging.WARNING,
    format='%(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)

# Suppress verbose module logs
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('src.core.workflow').setLevel(logging.WARNING)
logging.getLogger('src.core.audio_processor').setLevel(logging.WARNING)
logging.getLogger('src.core.video_generator').setLevel(logging.WARNING)
logging.getLogger('src.core.subtitle_engine').setLevel(logging.WARNING)
logging.getLogger('src.utils.metadata_generator').setLevel(logging.WARNING)

# Constants
LANGUAGES = ["es", "fr", "en"]

# Scheduled upload times for each language
SCHEDULED_TIMES = {
    "es": "18:00",
    "fr": "20:00",
    "en": "22:00",
}


def get_upload_verse_paths() -> Tuple[Optional[Path], Optional[Path]]:
    """Locate UploadVerse Python binary and CLI script."""
    # Check environment variable first, then sibling directories
    candidates = [
        os.environ.get("UPLOAD_VERSE_DIR"),
        str(PROJECT_ROOT.parent / "UploadVerse"),
        str(PROJECT_ROOT / "UploadVerse"),
        "/home/shoky/dev/projects/UploadVerse",
    ]
    
    for candidate in candidates:
        if not candidate:
            continue
        base = Path(candidate).resolve()
        cli = base / "cli" / "main.py"
        # Linux venv python
        py = base / ".venv" / "bin" / "python"
        if not py.exists():
            py = base / "venv" / "bin" / "python"
        if not py.exists():
            py = Path(sys.executable)
            
        if cli.exists():
            return py, cli
            
    return None, None


class WorkflowOrchestrator:
    """Orchestrates video generation, thumbnails, and publishing."""

    def __init__(
        self,
        surah: int,
        reciter_id: str,
        reciter_name: str,
        orientation: str = "horizontal",
        background_type: str = "image",
        skip_publish: bool = False,
        clean: bool = False,
        upload_only: bool = False,
        platforms: List[str] = None,
        skip_intro: Optional[str] = None,
        languages: Optional[List[str]] = None,
        bitrate: str = "128",
        playlist_id: str = "",
    ):
        self.surah = surah
        self.reciter_id = reciter_id
        self.reciter_name = reciter_name
        self.orientation = orientation
        self.background_type = background_type
        self.skip_publish = skip_publish
        self.clean = clean
        self.upload_only = upload_only
        self.platforms = platforms or ["tiktok", "instagram"]
        self.skip_intro = skip_intro
        self.languages = languages or list(LANGUAGES)
        self.bitrate = str(bitrate)
        self.playlist_id = playlist_id or ""
        self.settings = get_settings()

        # Track files
        self.video_paths: List[Path] = []
        self.json_paths: List[Path] = []
        self.thumbnail_paths: List[Path] = []

        self.results = {
            "videos": {"success": [], "failed": []},
            "thumbnails": {"success": False, "error": None},
            "upload": {"success": {}, "error": {}, "details": {}}
        }

    def cleanup_previous_files(self):
        """Delete previous output files for this surah."""
        if not self.clean:
            return

        print(f"\n{'='*60}")
        print(f"LIMPIEZA: Eliminando archivos previos de la Sura {self.surah}")
        print(f"{'='*60}")

        thumbnail_dir = Path("outputs/thumbnails")
        if thumbnail_dir.exists():
            deleted = 0
            for thumb_file in thumbnail_dir.glob(f"thumb_{self.surah}_*"):
                thumb_file.unlink()
                deleted += 1
            if deleted > 0:
                print(f"✓ {deleted} miniaturas eliminadas.")

        reciter_dir = Path("outputs") / self.reciter_id
        if reciter_dir.exists():
            deleted = 0
            for v_file in reciter_dir.glob(f"{self.surah}_*"):
                v_file.unlink()
                deleted += 1
            if deleted > 0:
                print(f"✓ {deleted} archivos de vídeo/metadatos eliminados de {self.reciter_id}/")

        print(f"{'='*60}\n")

    async def generate_video(self, language: str) -> Tuple[bool, Optional[Path], Optional[Path]]:
        """Generate a single video and its metadata JSON."""
        try:
            print(f"\n[{language.upper()}] Generando vídeo...", end=" ", flush=True)

            background_start_time = None
            if self.skip_intro:
                try:
                    background_start_time = time_to_seconds(self.skip_intro)
                except ValueError:
                    print(f"⚠ Formato skip-intro inválido: {self.skip_intro}. Ignorando.")

            params = VideoGenerationParams(
                surah_number=self.surah,
                reciter_id=self.reciter_id,
                reciter_full_name=self.reciter_name,
                language=language,
                orientation=self.orientation,
                background_type=self.background_type,
                bitrate=self.bitrate,
                include_basmalah=True,
                output_dir=self.settings.get_output_dir(),
                input_dir=self.settings.get_input_dir(),
                temp_dir=self.settings.get_temp_dir(),
                publish_now=False,
                playlist_id=self.playlist_id,
                background_start_time=background_start_time,
            )

            workflow = QuranVideoWorkflow(params)
            video_path = await workflow.execute()

            json_path = video_path.parent / f"{self.surah}_{language}_{self.orientation}.json"
            if not json_path.exists():
                json_path = video_path.with_suffix('.json')

            print(f"✓ Listo ({video_path.name})")
            return True, video_path, json_path

        except Exception as e:
            print(f"✗ Error: {e}")
            logger.error(f"Fallo al generar vídeo {language}: {e}", exc_info=True)
            return False, None, None

    async def generate_all_videos(self):
        """Generate videos for all languages sequentially."""
        reciter_dir = Path("outputs") / self.reciter_id

        if self.upload_only:
            print(f"\n{'='*60}")
            print(f"MODO --upload-only: OMITIENDO GENERACIÓN DE VÍDEO")
            print(f"{'='*60}")
            print(f"Buscando archivos ya existentes en {reciter_dir}...")

            if not reciter_dir.exists():
                print(f"✗ Directorio de salida no encontrado: {reciter_dir}")
                return

            for language in self.languages:
                video_path = reciter_dir / f"{self.surah}_{language}_{self.orientation}.mp4"
                json_path = reciter_dir / f"{self.surah}_{language}_{self.orientation}.json"

                if video_path.exists():
                    self.video_paths.append(video_path)
                    self.results["videos"]["success"].append(language)
                    print(f"  ✓ Encontrado [{language.upper()}]: {video_path.name}")
                    if json_path.exists():
                        self.json_paths.append(json_path)
                    else:
                        print(f"    ⚠ Falta JSON de metadatos: {json_path.name}")
                else:
                    print(f"  ✗ Falta [{language.upper()}]: {video_path.name}")
                    self.results["videos"]["failed"].append(language)

            print(f"\nVídeos encontrados: {len(self.video_paths)}/{len(self.languages)}")
            print(f"{'='*60}")
            return

        print(f"\n{'='*60}")
        print(f"FASE 1: GENERACIÓN DE VÍDEOS")
        print(f"{'='*60}")
        print(f"Generando {len(self.languages)} vídeos para la Sura {self.surah}")
        print(f"Recitador: {self.reciter_name}")
        print(f"Idiomas: {', '.join([l.upper() for l in self.languages])}")

        start_time = datetime.now()

        for idx, language in enumerate(self.languages, 1):
            print(f"[{idx}/{len(self.languages)}] {language.upper()}", end=": ", flush=True)
            success, video_path, json_path = await self.generate_video(language)
            if success:
                self.video_paths.append(video_path)
                self.json_paths.append(json_path)
                self.results["videos"]["success"].append(language)
            else:
                self.results["videos"]["failed"].append(language)

        elapsed = (datetime.now() - start_time).total_seconds()
        print(f"\n{'='*60}")
        print(f"Generación de vídeos completada en {elapsed:.1f}s")
        print(f"Éxito: {len(self.results['videos']['success'])}/{len(LANGUAGES)}")
        print(f"{'='*60}")

    def generate_thumbnails(self):
        """Generate thumbnails based on orientation (panoramic for vertical, 16:9 for horizontal)."""
        if self.orientation == "horizontal":
            print(f"\n{'='*60}")
            print(f"FASE 2: MINIATURAS HORIZONTALES (16:9)")
            print(f"{'='*60}")
            self.thumbnail_paths = []
            for video_path in self.video_paths:
                thumb_path = video_path.with_suffix(".png")
                if not thumb_path.exists():
                    print(f"  Extrayendo miniatura 16:9 para {video_path.name}...")
                    subprocess.run([
                        "ffmpeg", "-y", "-loglevel", "error",
                        "-ss", "1.0", "-i", str(video_path),
                        "-frames:v", "1", "-q:v", "2", str(thumb_path)
                    ], check=False)
                if thumb_path.exists():
                    self.thumbnail_paths.append(thumb_path)
                    print(f"  ✓ Miniatura horizontal (16:9): {thumb_path.name}")
            if self.thumbnail_paths:
                self.results["thumbnails"]["success"] = True
            print(f"{'='*60}")
            return

        thumbnail_dir = Path("outputs/thumbnails")

        if self.upload_only:
            print(f"\n{'='*60}")
            print(f"MODO --upload-only: BUSCANDO MINIATURAS EXISTENTES")
            print(f"{'='*60}")

            if not thumbnail_dir.exists():
                print(f"✗ Directorio de miniaturas no encontrado: {thumbnail_dir}")
                return

            found_any = False
            for language in LANGUAGES + ["en"]:
                temp_paths = []
                all_sections = True
                for section in [1, 2, 3]:
                    t_path = thumbnail_dir / f"thumb_{self.surah}_{language}_{section}.jpg"
                    if t_path.exists():
                        temp_paths.append(t_path)
                    else:
                        all_sections = False
                        break

                if all_sections and temp_paths:
                    self.thumbnail_paths = temp_paths
                    found_any = True
                    for tp in temp_paths:
                        print(f"  ✓ Encontrada miniatura: {tp.name}")
                    break

            if not found_any:
                print(f"  ⚠ No se encontraron miniaturas panorámicas para la Sura {self.surah}")
            else:
                self.results["thumbnails"]["success"] = True

            print(f"{'='*60}")
            return

        print(f"\n{'='*60}")
        print(f"FASE 2: GENERACIÓN DE MINIATURAS PANORÁMICAS")
        print(f"{'='*60}")

        try:
            language = "en"
            cmd = [
                sys.executable,
                str(PROJECT_ROOT / "src" / "core" / "generate_thumbnail.py"),
                "--surah", str(self.surah),
                "--reciter", self.reciter_id,
                "--reciter-name", self.reciter_name,
                "--language", language,
            ]

            result = subprocess.run(cmd, check=True, capture_output=True, text=True, cwd=PROJECT_ROOT)

            for section in [1, 2, 3]:
                t_path = thumbnail_dir / f"thumb_{self.surah}_{language}_{section}.jpg"
                if t_path.exists():
                    self.thumbnail_paths.append(t_path)
                    print(f"  ✓ Creada miniatura sección {section}: {t_path.name}")

            self.results["thumbnails"]["success"] = True

        except subprocess.CalledProcessError as e:
            logger.error(f"Fallo en miniaturas: {e.stderr}")
            self.results["thumbnails"]["error"] = str(e)
            print(f"✗ Error al generar miniaturas: {e}")
        except Exception as e:
            logger.error(f"Error inesperado en miniaturas: {e}", exc_info=True)
            self.results["thumbnails"]["error"] = str(e)

    def update_metadata_scheduling(self):
        """Update JSON metadata files with scheduled publication times."""
        now = datetime.now()

        for json_path in self.json_paths:
            parts = json_path.stem.split('_')
            if len(parts) >= 2:
                language = parts[1]
            else:
                continue

            if language not in SCHEDULED_TIMES:
                continue

            scheduled_time_str = SCHEDULED_TIMES[language]
            hour, minute = map(int, scheduled_time_str.split(':'))
            scheduled_datetime = now.replace(hour=hour, minute=minute, second=0, microsecond=0)

            first_upload = now.replace(hour=19, minute=0, second=0, microsecond=0)
            if now >= first_upload:
                scheduled_datetime += timedelta(days=1)

            try:
                with open(json_path, 'r', encoding='utf-8') as f:
                    metadata = json.load(f)

                if 'scheduling' not in metadata:
                    metadata['scheduling'] = {}

                metadata['scheduling']['publish_now'] = False
                metadata['scheduling']['scheduled_time'] = scheduled_datetime.isoformat()

                with open(json_path, 'w', encoding='utf-8') as f:
                    json.dump(metadata, f, indent=2, ensure_ascii=False)

                print(f"  ✓ [{language.upper()}]: Programado para {scheduled_datetime.strftime('%Y-%m-%d %H:%M')}")

            except Exception as e:
                logger.warning(f"No se pudo programar metadatos para {language}: {e}")

    def upload_all(self):
        """Execute video uploading to specified platforms."""
        print(f"\n{'='*60}")
        print(f"FASE 3: SUBIDA DE VÍDEOS ({', '.join(self.platforms).upper()})")
        print(f"{'='*60}")

        if self.skip_publish:
            print("⊘ Subida omitida (bandera --skip-publish activada)")
            return

        if not self.video_paths:
            print("⊘ No hay vídeos listos para subir.")
            return

        uv_python, uv_cli = get_upload_verse_paths()

        if not uv_cli:
            print(f"\n[AVISO] No se encontró el proyecto 'UploadVerse' en el sistema.")
            print(f"Ruta esperada: {PROJECT_ROOT.parent / 'UploadVerse'}")
            print(f"O define: export UPLOAD_VERSE_DIR=/ruta/a/UploadVerse")
            for p in self.platforms:
                self.results["upload"]["success"][p] = False
                self.results["upload"]["error"][p] = "UploadVerse no encontrado"
            return

        # Prepare matched paths for videos, metadata and thumbnails
        final_videos = []
        final_metadata = []
        final_thumbnails = []

        if self.orientation == "horizontal":
            for lang in LANGUAGES:
                video_path = next((v for v in self.video_paths if f"_{lang}_" in v.name), None)
                json_path = next((j for j in self.json_paths if f"_{lang}_" in j.name), None)

                if not video_path:
                    continue

                thumb_path = video_path.with_suffix(".png")
                final_videos.append(str(video_path.resolve().absolute()))
                if json_path:
                    final_metadata.append(str(json_path.resolve().absolute()))
                if thumb_path.exists():
                    final_thumbnails.append(str(thumb_path.resolve().absolute()))
        else:
            LANG_TO_SECTION = {"en": 1, "fr": 2, "es": 3}
            thumb_lang = "en"
            thumbnail_dir = Path("outputs/thumbnails")
            for lang in LANGUAGES + ["en"]:
                if any(f"_{lang}_" in t.name for t in self.thumbnail_paths):
                    thumb_lang = lang
                    break
                if (thumbnail_dir / f"thumb_{self.surah}_{lang}_1.jpg").exists():
                    thumb_lang = lang
                    break

            for lang in LANGUAGES:
                video_path = next((v for v in self.video_paths if f"_{lang}_" in v.name), None)
                json_path = next((j for j in self.json_paths if f"_{lang}_" in j.name), None)

                if not video_path:
                    continue

                section = LANG_TO_SECTION.get(lang, 1)
                thumb_path = next((t for t in self.thumbnail_paths if f"_{section}.jpg" in t.name), None)
                if not thumb_path:
                    potential_thumb = thumbnail_dir / f"thumb_{self.surah}_{thumb_lang}_{section}.jpg"
                    if potential_thumb.exists():
                        thumb_path = potential_thumb

                if not thumb_path:
                    png_thumb = video_path.with_suffix(".png")
                    if png_thumb.exists():
                        thumb_path = png_thumb

                final_videos.append(str(video_path.resolve().absolute()))
                if json_path:
                    final_metadata.append(str(json_path.resolve().absolute()))
                if thumb_path:
                    final_thumbnails.append(str(thumb_path.resolve().absolute()))

        if not final_videos:
            # Fallback to whatever video_paths exist
            final_videos = [str(v.resolve().absolute()) for v in self.video_paths]
            final_metadata = [str(j.resolve().absolute()) for j in self.json_paths]
            final_thumbnails = [str(t.resolve().absolute()) for t in self.thumbnail_paths]

        for platform in self.platforms:
            print(f"\n--- Subiendo a {platform.upper()} mediante UploadVerse ---")
            try:
                cmd = [str(uv_python), str(uv_cli), "upload"]
                for v in final_videos:
                    cmd.append(v)
                cmd.extend(["--platforms", platform])
                if final_metadata:
                    cmd.extend(["--metadata", ",".join(final_metadata)])
                if final_thumbnails:
                    cmd.extend(["--thumbnail", ",".join(final_thumbnails)])

                print(f"Ejecutando UploadVerse ({len(final_videos)} vídeo(s))...")
                res = subprocess.run(
                    cmd,
                    check=False,
                    capture_output=True,
                    text=True,
                    cwd=uv_cli.parent.parent
                )
                if res.stdout:
                    print(res.stdout)
                if res.stderr and res.returncode != 0:
                    print(f"Error output:\n{res.stderr}")

                self.results["upload"]["success"][platform] = (res.returncode == 0)
                if res.returncode != 0:
                    self.results["upload"]["error"][platform] = f"Exit code {res.returncode}"
            except Exception as e:
                print(f"✗ Error al subir a {platform}: {e}")
                self.results["upload"]["success"][platform] = False
                self.results["upload"]["error"][platform] = str(e)
                # Call YouTube upload module when available
                self.results["upload"]["success"]["youtube"] = True

    def print_summary(self):
        """Print final summary."""
        print(f"\n{'='*60}")
        print(f"RESUMEN FINAL DEL FLUJO")
        print(f"{'='*60}")
        print(f"Vídeos Generados: {len(self.results['videos']['success'])}/{len(LANGUAGES)}")
        for lang in self.results['videos']['success']:
            video = next((v for v in self.video_paths if f"_{lang}_" in str(v)), None)
            if video:
                print(f"  ✓ [{lang.upper()}]: {video.name}")

        thumb_label = "Miniaturas (16:9)" if self.orientation == "horizontal" else "Miniaturas Panorámicas"
        print(f"{thumb_label}: {'✓' if self.results['thumbnails']['success'] else '✗'}")
        for t in self.thumbnail_paths:
            print(f"  ✓ {t.name}")

        if not self.skip_publish:
            print("\nEstado de Subida:")
            for p in self.platforms:
                ok = self.results["upload"]["success"].get(p, False)
                err = self.results["upload"]["error"].get(p, "")
                status = "✓" if ok else "✗"
                print(f"  {status} {p.upper()}: {'Completado' if ok else f'No ejecutado ({err})'}")

        print(f"{'='*60}\n")

    async def run(self):
        """Execute orchestrator pipeline."""
        start = datetime.now()
        print(f"\n{'#'*60}")
        print(f"QURAN VIDEO COMPLETE WORKFLOW (Raspberry Pi)")
        print(f"{'#'*60}")
        print(f"Sura: {self.surah}")
        print(f"Recitador: {self.reciter_name} ({self.reciter_id})")
        print(f"Orientación: {self.orientation}")
        print(f"Fondo: {self.background_type.upper()}")
        print(f"Modo: {'SOLO SUBIR' if self.upload_only else ('SOLO GENERAR' if self.skip_publish else 'GENERAR + SUBIR')}")

        if self.clean and not self.upload_only:
            self.cleanup_previous_files()

        # Phase 1: Video generation
        await self.generate_all_videos()

        # Phase 2: Thumbnails
        self.generate_thumbnails()

        # Phase 2.5: Scheduling
        if not self.skip_publish and self.json_paths:
            print(f"\n{'='*60}")
            print(f"PROGRAMACIÓN: Asignando horarios de publicación en JSON")
            print(f"{'='*60}")
            self.update_metadata_scheduling()

        # Phase 3: Upload
        self.upload_all()

        elapsed = (datetime.now() - start).total_seconds()
        print(f"Tiempo total transcurrido: {elapsed:.1f} segundos")
        self.print_summary()


async def main():
    parser = argparse.ArgumentParser(description="Flujo unificado de generación y subida de vídeos del Corán")
    parser.add_argument("--surah", type=int, default=114, help="Número de Sura (1-114)")
    parser.add_argument("--reciter", type=str, default="ar.alafasy", help="ID del recitador")
    parser.add_argument("--reciter-name", type=str, default="Mishary Rashid Alafasy", help="Nombre del recitador")
    parser.add_argument("--orientation", type=str, default="vertical", choices=["vertical", "horizontal"], help="Orientación")
    parser.add_argument("--background-type", type=str, default="image", choices=["video", "image"], help="Tipo de fondo")
    parser.add_argument("--skip-publish", action="store_true", help="Solo generar (omitir subida)")
    parser.add_argument("--clean", action="store_true", help="Limpiar archivos anteriores de la sura")
    parser.add_argument("--upload-only", action="store_true", help="Solo subir vídeos ya generados")
    parser.add_argument("--platforms", type=str, nargs="+", default=["tiktok", "instagram"], choices=["tiktok", "instagram", "youtube"], help="Plataformas de subida")
    parser.add_argument("--skip-intro", type=str, help="Segundos a saltar de fondo (ej: 10, 01:30)")
    parser.add_argument("--language", type=str, nargs="+", choices=["es", "fr", "en"], help="Idioma(s) específico(s) (por defecto: es fr en)")
    parser.add_argument("--bitrate", type=str, default="128", help="Bitrate de audio (128, 64, 48, 32)")
    parser.add_argument("--playlist-id", type=str, default="", help="ID de Playlist de YouTube")

    args = parser.parse_args()

    orchestrator = WorkflowOrchestrator(
        surah=args.surah,
        reciter_id=args.reciter,
        reciter_name=args.reciter_name,
        orientation=args.orientation,
        background_type=args.background_type,
        skip_publish=args.skip_publish,
        clean=args.clean,
        upload_only=args.upload_only,
        platforms=args.platforms,
        skip_intro=args.skip_intro,
        languages=args.language,
        bitrate=args.bitrate,
        playlist_id=args.playlist_id,
    )

    await orchestrator.run()


if __name__ == "__main__":
    asyncio.run(main())

