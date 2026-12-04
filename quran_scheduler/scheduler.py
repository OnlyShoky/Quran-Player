"""
Quran Video Scheduler — 24/7 daemon & interactive task controller.

Can be controlled from the Web UI (app.py) or run directly from CLI.
"""

import argparse
import json
import logging
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

PROJECT_ROOT = Path(__file__).parent.parent.resolve()
SCHEDULER_DIR = Path(__file__).parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

from quran_scheduler import state as st

logger = logging.getLogger("quran_scheduler")

RECITERS_FILE = SCHEDULER_DIR / "reciters.json"
LOG_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOG_DIR / "scheduler.log"

VENV_PYTHON = PROJECT_ROOT / ".venv" / "bin" / "python"
if not VENV_PYTHON.exists():
    VENV_PYTHON = Path(sys.executable)

UPLOAD_VERSE_DIR = Path("/home/shoky/dev/projects/UploadVerse")
UPLOAD_CLI = UPLOAD_VERSE_DIR / "cli" / "main.py"


def setup_logging(verbose: bool = False) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    if root.handlers:
        return
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    logging.basicConfig(
        level=level,
        format=fmt,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
        ],
    )


def load_reciters_config() -> list:
    return json.loads(RECITERS_FILE.read_text(encoding="utf-8"))["reciters"]


def get_reciter_by_id(reciter_id: str) -> Optional[dict]:
    for r in load_reciters_config():
        if r["id"] == reciter_id:
            return r
    return None


def seconds_until(target_time: str) -> float:
    """Return seconds until next occurrence of HH:MM (local time)."""
    now = datetime.now()
    h, m = map(int, target_time.split(":"))
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def next_run_datetime(target_time: str) -> datetime:
    now = datetime.now()
    h, m = map(int, target_time.split(":"))
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target


def find_output_video(reciter_id: str, surah: int, language: str, orientation: str = "horizontal") -> Optional[Path]:
    output_dir = PROJECT_ROOT / "outputs" / reciter_id
    candidate = output_dir / f"{surah}_{language}_{orientation}.mp4"
    if candidate.exists():
        return candidate
    if output_dir.exists():
        for f in output_dir.glob(f"{surah}_*.mp4"):
            if language in f.name:
                return f
    return None


def find_metadata_json(reciter_id: str, surah: int, language: str, orientation: str = "horizontal") -> Optional[Path]:
    output_dir = PROJECT_ROOT / "outputs" / reciter_id
    candidate = output_dir / f"{surah}_{language}_{orientation}.json"
    return candidate if candidate.exists() else None


def find_thumbnail(reciter_id: str, surah: int, language: str, orientation: str = "horizontal") -> Optional[Path]:
    output_dir = PROJECT_ROOT / "outputs" / reciter_id
    if orientation == "horizontal":
        candidate = output_dir / f"{surah}_{language}_{orientation}.png"
        return candidate if candidate.exists() else None
    # Vertical panoramic thumbnail
    lang_map = {"en": 1, "fr": 2, "es": 3}
    sec = lang_map.get(language, 1)
    pano = PROJECT_ROOT / "outputs" / "thumbnails" / f"thumb_{surah}_{language}_{sec}.jpg"
    if pano.exists():
        return pano
    candidate = output_dir / f"{surah}_{language}_{orientation}.png"
    return candidate if candidate.exists() else None


def cleanup_outputs(reciter_id: str, surah: int) -> None:
    """Remove generated files for this surah to free disk space."""
    output_dir = PROJECT_ROOT / "outputs" / reciter_id
    removed = []
    if output_dir.exists():
        for f in output_dir.glob(f"{surah}_*"):
            try:
                f.unlink()
                removed.append(f.name)
            except Exception as e:
                logger.warning(f"  Could not delete {f}: {e}")

    temp_dir = PROJECT_ROOT / "temp"
    if temp_dir.exists():
        shutil.rmtree(temp_dir, ignore_errors=True)

    inputs_reciter = PROJECT_ROOT / "inputs" / reciter_id
    if inputs_reciter.exists():
        for pat in ("*.mp3", "*.ass"):
            for f in inputs_reciter.glob(pat):
                try:
                    f.unlink()
                except Exception:
                    pass

    if removed:
        logger.info(f"  Cleaned up: {', '.join(removed)}")


class SchedulerController:
    """Manages the 24/7 scheduler loop and manual/test runs in background threads."""

    def __init__(self):
        self._lock = threading.Lock()
        self._scheduler_thread: Optional[threading.Thread] = None
        self._task_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._cancel_task_event = threading.Event()
        self._active_proc: Optional[subprocess.Popen] = None
        self._scheduler_running = False
        self._task_running = False
        self._last_output_lines: List[str] = []

    @property
    def is_scheduler_running(self) -> bool:
        return self._scheduler_running and self._scheduler_thread is not None and self._scheduler_thread.is_alive()

    @property
    def is_task_running(self) -> bool:
        return self._task_running and self._task_thread is not None and self._task_thread.is_alive()

    def _run_subprocess(self, cmd: List[str], cwd: Path) -> int:
        """Run a subprocess, streaming output to scheduler.log, supporting cancellation."""
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        logger.info(f"  CMD: {' '.join(cmd)}")
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        with self._lock:
            self._active_proc = proc

        self._last_output_lines = []
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                line = line.rstrip()
                if line:
                    logger.info(f"  | {line}")
                    self._last_output_lines.append(line)
                if self._cancel_task_event.is_set() or self._stop_event.is_set():
                    proc.terminate()
                    break
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        finally:
            with self._lock:
                self._active_proc = None

        return proc.returncode

    def _resolve_playlist_id(
        self,
        reciter_id: str,
        reciter_name: str,
        language: str,
        explicit_playlist_id: str,
        auto_create_playlist: bool,
        platforms: List[str],
        publish: bool,
        dry_run: bool,
    ) -> str:
        """
        Resolve YouTube playlist ID:
        1. Explicit playlist ID (or URL) from config/UI if provided.
        2. Saved playlist ID for (reciter_id, language) in scheduler_state.json.
        3. If auto_create_playlist is True and uploading to YouTube, find or create
           a playlist on YouTube and save its ID for all remaining videos of this reciter.
        """
        pid = (explicit_playlist_id or "").strip()
        if "list=" in pid:
            pid = pid.split("list=", 1)[1].split("&", 1)[0].strip()
        if pid:
            return pid

        saved = st.get_playlist_id(reciter_id, language)
        if saved:
            logger.info(f"  Using saved playlist ID for {reciter_id} ({language}): {saved}")
            return saved

        if not (auto_create_playlist and publish and "youtube" in platforms and not dry_run):
            return ""

        lang_titles = {
            "es": f"Corán Completo | {reciter_name} | Español",
            "fr": f"Saint Coran | {reciter_name} | Français",
            "en": f"Holy Quran | {reciter_name} | English",
        }
        title = lang_titles.get(language, f"Holy Quran | {reciter_name}")
        desc = f"Complete Quran recitation by {reciter_name}."

        try:
            uv_src = str(UPLOAD_VERSE_DIR / "src")
            if uv_src not in sys.path:
                sys.path.insert(0, uv_src)
            from video_publisher.platforms.youtube.uploader import YouTubeUploader

            uploader = YouTubeUploader({
                "credentials_file": str(UPLOAD_VERSE_DIR / "client_secrets.json"),
                "token_file": str(UPLOAD_VERSE_DIR / "data" / "sessions" / "youtube_token.pickle"),
            })
            if not uploader.is_authenticated():
                logger.warning("  YouTube not authenticated yet — cannot auto-create playlist")
                return ""
            pid = uploader.ensure_playlist(title=title, description=desc, privacy_status="public")
            if pid:
                st.set_playlist_id(reciter_id, language, pid)
                logger.info(f"  ✓ Playlist ready & saved for {reciter_id} ({language}): {pid}")
            return pid
        except Exception as e:
            logger.warning(f"  ⚠️ Could not auto-create YouTube playlist: {e}")
            return ""

    def _execute_item(
        self,
        item: dict,
        publish: bool = True,
        cleanup: bool = True,
        orientation: str = "horizontal",
        background_type: str = "image",
        skip_intro: str = "",
        platforms: Optional[List[str]] = None,
        playlist_id: str = "",
        auto_create_playlist: bool = True,
        dry_run: bool = False,
    ) -> bool:
        reciter_id = item["reciter_id"]
        reciter_name = item["reciter_name"]
        language = item["language"]
        surah = int(item["surah"])
        bitrate = str(item.get("bitrate", "128"))
        platforms = platforms or ["youtube"]
        mode = "full" if publish else "test"

        self._cancel_task_event.clear()
        st.set_current(reciter_id, reciter_name, language, surah, mode=mode)
        st.patch({"last_error": ""})

        try:
            resolved_playlist_id = self._resolve_playlist_id(
                reciter_id=reciter_id,
                reciter_name=reciter_name,
                language=language,
                explicit_playlist_id=playlist_id,
                auto_create_playlist=auto_create_playlist,
                platforms=platforms,
                publish=publish,
                dry_run=dry_run,
            )

            # 1. Generate video
            label = "Test generating" if not publish else "Generating"
            logger.info(f"▶ {label} Surah {surah} | {reciter_id} ({bitrate}k) | {language} | {orientation} | {background_type}")
            st.set_status(st.STATUS_GENERATING, f"{label} Surah {surah} ({language}, {orientation}) — {reciter_name}")

            if dry_run:
                logger.info("  [DRY RUN] Skipping actual generation")
                time.sleep(2)
            else:
                cmd = [
                    str(VENV_PYTHON),
                    str(PROJECT_ROOT / "run_complete_workflow.py"),
                    "--surah", str(surah),
                    "--reciter", reciter_id,
                    "--reciter-name", reciter_name,
                    "--language", language,
                    "--bitrate", bitrate,
                    "--orientation", orientation,
                    "--background-type", background_type,
                    "--skip-publish",
                    "--clean",
                ]
                if skip_intro:
                    cmd += ["--skip-intro", skip_intro]
                if resolved_playlist_id:
                    cmd += ["--playlist-id", resolved_playlist_id]

                rc = self._run_subprocess(cmd, PROJECT_ROOT)
                if self._cancel_task_event.is_set() or self._stop_event.is_set():
                    logger.warning("  ⏹ Task cancelled by user")
                    st.set_status(st.STATUS_IDLE, "Cancelled by user")
                    st.clear_current()
                    return False
                if rc != 0:
                    msg = f"Generation failed (exit {rc}): Surah {surah} {language} {reciter_id}"
                    logger.error(f"  {msg}")
                    st.set_error(msg)
                    st.clear_current()
                    return False

            logger.info("  ✓ Generation complete")

            # 2. Upload (only if publish=True)
            if publish:
                import re
                uploaded_url = ""
                uploaded_urls = {}
                st.set_status(st.STATUS_UPLOADING, f"Uploading Surah {surah} ({language}) to {', '.join(platforms)}")
                if dry_run:
                    logger.info("  [DRY RUN] Skipping actual upload")
                    time.sleep(2)
                else:
                    video_path = find_output_video(reciter_id, surah, language, orientation)
                    if not video_path:
                        msg = f"Upload failed: video not found for {reciter_id} surah {surah} {language}"
                        logger.error(f"  {msg}")
                        st.set_error(msg)
                        st.clear_current()
                        return False
                    if not UPLOAD_CLI.exists():
                        msg = f"UploadVerse CLI not found at {UPLOAD_CLI}"
                        logger.error(f"  {msg}")
                        st.set_error(msg)
                        st.clear_current()
                        return False

                    metadata_path = find_metadata_json(reciter_id, surah, language, orientation)
                    thumbnail_path = find_thumbnail(reciter_id, surah, language, orientation)

                    cmd = [
                        str(VENV_PYTHON),
                        str(UPLOAD_CLI),
                        "upload",
                        str(video_path),
                        "--platforms", ",".join(platforms),
                        "--publish-now",
                    ]
                    if metadata_path:
                        cmd += ["--metadata", str(metadata_path)]
                    if thumbnail_path:
                        cmd += ["--thumbnail", str(thumbnail_path)]

                    rc = self._run_subprocess(cmd, UPLOAD_VERSE_DIR)
                    if self._cancel_task_event.is_set() or self._stop_event.is_set():
                        logger.warning("  ⏹ Upload cancelled by user")
                        st.set_status(st.STATUS_IDLE, "Cancelled by user")
                        st.clear_current()
                        return False
                    if rc != 0:
                        msg = f"Upload failed (exit {rc}): Surah {surah} {language} {reciter_id}"
                        logger.error(f"  {msg}")
                        st.set_error(msg)
                        st.clear_current()
                        return False

                    for out_line in self._last_output_lines:
                        m_plat = re.search(r"•\s*(\w+):\s*Success\s*-\s*(https?://\S+)", out_line)
                        if m_plat:
                            uploaded_urls[m_plat.group(1).lower()] = m_plat.group(2)
                            if not uploaded_url:
                                uploaded_url = m_plat.group(2)
                        elif "URL:" in out_line:
                            m_url = re.search(r"(https?://\S+)", out_line)
                            if m_url and not uploaded_url:
                                uploaded_url = m_url.group(1)

                logger.info("  ✓ Upload complete")

                # 3. Cleanup
                if cleanup:
                    st.patch({"current_step": f"Cleaning up Surah {surah}"})
                    cleanup_outputs(reciter_id, surah)

                # 4. Record published
                st.add_published({
                    "reciter_id": reciter_id,
                    "reciter_name": reciter_name,
                    "language": language,
                    "surah": surah,
                    "orientation": orientation,
                    "platforms": platforms,
                    "playlist_id": resolved_playlist_id,
                    "url": uploaded_url,
                    "urls": uploaded_urls,
                })
                done_msg = f"Published Surah {surah} ({language}) — {reciter_name}"
                if uploaded_url:
                    done_msg += f" | {uploaded_url}"
                st.set_status(st.STATUS_DONE, done_msg)
            else:
                st.set_status(st.STATUS_DONE, f"Test Run complete: Surah {surah} ({language}) saved in outputs/{reciter_id}/")

            st.clear_current()
            return True

        except Exception as e:
            logger.exception(f"Unexpected error processing {item}: {e}")
            st.set_error(str(e))
            st.clear_current()
            return False

    # ── Public controls ──────────────────────────────────────────────────────

    def start_scheduler(self, dry_run: bool = False) -> tuple[bool, str]:
        with self._lock:
            if self.is_scheduler_running:
                return False, "Scheduler is already running"
            if self.is_task_running:
                return False, "A manual task is currently running"

            self._stop_event.clear()
            self._scheduler_running = True
            self._scheduler_thread = threading.Thread(
                target=self._scheduler_loop,
                args=(dry_run,),
                daemon=True,
                name="quran-scheduler",
            )
            self._scheduler_thread.start()
            return True, "Scheduler started"

    def stop_scheduler(self) -> tuple[bool, str]:
        with self._lock:
            if not self.is_scheduler_running and not self.is_task_running:
                st.set_status(st.STATUS_IDLE, "Stopped")
                st.set_next_run(None)
                return True, "Already stopped"
            self._stop_event.set()
            self._cancel_task_event.set()
            if self._active_proc and self._active_proc.poll() is None:
                try:
                    self._active_proc.terminate()
                except Exception:
                    pass
        self._scheduler_running = False
        self._task_running = False
        self._last_output_lines: List[str] = []
        st.set_status(st.STATUS_IDLE, "Stopped by user")
        st.set_next_run(None)
        st.clear_current()
        logger.info("⏹ Scheduler stopped by user")
        return True, "Scheduler stopped"

    def stop_active_task(self) -> tuple[bool, str]:
        with self._lock:
            self._cancel_task_event.set()
            if self._active_proc and self._active_proc.poll() is None:
                try:
                    self._active_proc.terminate()
                except Exception:
                    pass
        return True, "Cancellation requested"

    def run_single_async(
        self,
        item: dict,
        publish: bool = False,
        cleanup: bool = False,
        orientation: str = "horizontal",
        background_type: str = "image",
        skip_intro: str = "",
        platforms: Optional[List[str]] = None,
        playlist_id: str = "",
        auto_create_playlist: bool = True,
        pop_from_queue: bool = False,
    ) -> tuple[bool, str]:
        with self._lock:
            if self.is_task_running:
                return False, "A task is already running"
            if self.is_scheduler_running:
                return False, "Stop the 24/7 scheduler before starting a manual run"

            self._stop_event.clear()
            self._task_running = True

            def _worker():
                try:
                    ok = self._execute_item(
                        item,
                        publish=publish,
                        cleanup=cleanup,
                        orientation=orientation,
                        background_type=background_type,
                        skip_intro=skip_intro,
                        platforms=platforms,
                        playlist_id=playlist_id,
                        auto_create_playlist=auto_create_playlist,
                    )
                    if ok and pop_from_queue:
                        s = st.load()
                        if s["queue"] and s["queue"][0].get("surah") == item["surah"] and s["queue"][0].get("reciter_id") == item["reciter_id"] and s["queue"][0].get("language") == item["language"]:
                            s["queue"].pop(0)
                            st.save(s)
                finally:
                    self._task_running = False

            self._task_thread = threading.Thread(target=_worker, daemon=True, name="quran-manual-task")
            self._task_thread.start()
            mode_label = "Full Run (generate + upload)" if publish else "Test Run (generate only)"
            return True, f"Started {mode_label} for Surah {item['surah']}"

    def _scheduler_loop(self, dry_run: bool = False) -> None:
        logger.info("🕌 24/7 Scheduler loop started")
        try:
            while not self._stop_event.is_set():
                state = st.load()
                cfg = state.get("config", st.default_config())
                queue = state.get("queue", [])

                if not queue:
                    logger.info("🎉 Queue empty — scheduler waiting")
                    st.set_status(st.STATUS_IDLE, "Queue empty — configure & build queue to continue")
                    st.set_next_run(None)
                    for _ in range(30):
                        if self._stop_event.is_set():
                            return
                        time.sleep(1)
                    continue

                item = queue[0]
                daily_time = cfg.get("daily_time", "10:00")
                secs = seconds_until(daily_time)
                next_dt = next_run_datetime(daily_time)

                logger.info(
                    f"⏳ Sleeping {secs/3600:.1f}h until {next_dt.strftime('%Y-%m-%d %H:%M')} "
                    f"for Surah {item['surah']} | {item['language']} | {item['reciter_id']}"
                )
                st.set_next_run(next_dt)
                st.patch({"current_step": f"Waiting until {next_dt.strftime('%H:%M')} for Surah {item['surah']} ({item['language']})"})

                while secs > 0 and not self._stop_event.is_set():
                    chunk = min(secs, 2)
                    time.sleep(chunk)
                    secs -= chunk

                if self._stop_event.is_set():
                    break

                # Reload config right before executing
                cfg = st.load().get("config", st.default_config())
                self._task_running = True
                try:
                    self._execute_item(
                        item,
                        publish=True,
                        cleanup=bool(cfg.get("auto_cleanup", True)),
                        orientation=cfg.get("orientation", "horizontal"),
                        background_type=cfg.get("background_type", "image"),
                        skip_intro=cfg.get("skip_intro", ""),
                        platforms=cfg.get("platforms", ["youtube"]),
                        playlist_id=cfg.get("playlist_id", ""),
                        auto_create_playlist=bool(cfg.get("auto_create_playlist", True)),
                        dry_run=dry_run,
                    )
                finally:
                    self._task_running = False

                if self._stop_event.is_set():
                    break

                # Pop processed item from queue
                cur_state = st.load()
                if cur_state["queue"] and cur_state["queue"][0] == item:
                    cur_state["queue"].pop(0)
                    st.save(cur_state)

                time.sleep(2)
        finally:
            self._scheduler_running = False
            logger.info("⏹ 24/7 Scheduler loop exited")


# Global controller shared by monitor.py / app.py
controller = SchedulerController()


def main():
    parser = argparse.ArgumentParser(description="Quran Video Scheduler (CLI)")
    parser.add_argument("--time", default="10:00", help="Daily publish time HH:MM")
    parser.add_argument("--dry-run", action="store_true", help="Simulate without generating/uploading")
    parser.add_argument("--reset", action="store_true", help="Reset queue to beginning")
    parser.add_argument("--verbose", action="store_true", help="Debug logging")
    parser.add_argument("--languages", default="es,fr,en", help="Comma-separated languages")
    parser.add_argument("--reciters", default="", help="Comma-separated reciter IDs")
    args = parser.parse_args()

    setup_logging(args.verbose)
    languages = [l.strip() for l in args.languages.split(",") if l.strip()]
    reciter_ids = [r.strip() for r in args.reciters.split(",") if r.strip()] or None

    all_reciters = load_reciters_config()
    if reciter_ids:
        all_reciters = [r for r in all_reciters if r["id"] in reciter_ids]

    if args.reset or not st.load().get("queue"):
        q = st.build_queue(all_reciters, languages)
        st.patch({"queue": q, "config": {"daily_time": args.time, "languages": languages}})
    else:
        st.patch({"config": {"daily_time": args.time}})

    controller._scheduler_loop(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
