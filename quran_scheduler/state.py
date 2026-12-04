"""
Persistent state manager for the Quran Video Scheduler.

State is stored in a single JSON file (scheduler_state.json) so it
survives process restarts and can be read/updated by the web UI.
"""

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

STATE_FILE = Path(__file__).parent / "scheduler_state.json"

# -- Status constants ---------------------------------------------------------
STATUS_IDLE       = "idle"
STATUS_GENERATING = "generating"
STATUS_UPLOADING  = "uploading"
STATUS_DONE       = "done"
STATUS_ERROR      = "error"
STATUS_WAITING    = "waiting"   # sleeping until next scheduled run

_lock = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_config() -> dict:
    return {
        "daily_time": "10:00",
        "reciters": ["ar.alafasy"],
        "languages": ["es", "fr", "en"],
        "surah_from": 1,
        "surah_to": 114,
        "orientation": "horizontal",
        "background_type": "image",
        "skip_intro": "",
        "platforms": ["youtube"],
        "auto_cleanup": True,
        "playlist_id": "",
        "auto_create_playlist": True,
    }


def _default_state() -> dict:
    return {
        "version": 2,
        "status": STATUS_IDLE,
        "current_step": "Stopped",
        "config": default_config(),
        "reciter_playlists": {},
        "current": {
            "reciter_id": "",
            "reciter_name": "",
            "language": "",
            "surah": 0,
            "surah_name": "",
            "started_at": "",
            "mode": "",
        },
        "queue": [],
        "published": [],
        "next_run_at": "",
        "last_error": "",
        "stats": {
            "total_published": 0,
            "total_errors": 0,
        },
        "updated_at": _now_iso(),
    }


def load() -> dict:
    """Load state from disk, returning defaults if file missing or corrupt."""
    with _lock:
        if not STATE_FILE.exists():
            return _default_state()
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            # Ensure config key exists for older state files
            if "config" not in data:
                data["config"] = default_config()
            else:
                cfg = default_config()
                cfg.update(data["config"])
                data["config"] = cfg
            if "reciter_playlists" not in data or not isinstance(data["reciter_playlists"], dict):
                data["reciter_playlists"] = {}
            return data
        except Exception:
            return _default_state()


def save(state: dict) -> None:
    """Atomically write state to disk."""
    state["updated_at"] = _now_iso()
    with _lock:
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(STATE_FILE)


def patch(updates: dict) -> dict:
    """Load, merge updates, save, return new state."""
    state = load()
    _deep_merge(state, updates)
    save(state)
    return state


def set_status(status: str, step: str = "") -> None:
    patch({"status": status, "current_step": step})


def set_current(
    reciter_id: str,
    reciter_name: str,
    language: str,
    surah: int,
    surah_name: str = "",
    mode: str = "full",
) -> None:
    patch({
        "status": STATUS_GENERATING,
        "current": {
            "reciter_id": reciter_id,
            "reciter_name": reciter_name,
            "language": language,
            "surah": surah,
            "surah_name": surah_name,
            "started_at": _now_iso(),
            "mode": mode,
        },
    })


def clear_current() -> None:
    patch({
        "current": {
            "reciter_id": "",
            "reciter_name": "",
            "language": "",
            "surah": 0,
            "surah_name": "",
            "started_at": "",
            "mode": "",
        }
    })


def add_published(entry: dict) -> None:
    state = load()
    state["published"].insert(0, {**entry, "published_at": _now_iso()})
    state["published"] = state["published"][:500]
    state["stats"]["total_published"] += 1
    save(state)


def set_error(msg: str) -> None:
    state = load()
    state["status"] = STATUS_ERROR
    state["last_error"] = msg
    state["stats"]["total_errors"] += 1
    save(state)


def set_next_run(dt: Optional[datetime]) -> None:
    if dt is None:
        patch({"next_run_at": ""})
    else:
        patch({"next_run_at": dt.isoformat(), "status": STATUS_WAITING})


def build_queue(
    reciters: List[dict],
    languages: List[str],
    surah_from: int = 1,
    surah_to: int = 114,
) -> list:
    """
    Build an ordered queue: for each reciter × language, surahs surah_from..surah_to.
    """
    s_from = max(1, min(114, int(surah_from)))
    s_to = max(s_from, min(114, int(surah_to)))
    queue = []
    for r in reciters:
        for lang in languages:
            if lang not in r.get("languages", []):
                continue
            for surah in range(s_from, s_to + 1):
                queue.append({
                    "reciter_id": r["id"],
                    "reciter_name": r["name"],
                    "bitrate": r.get("bitrate", "128"),
                    "language": lang,
                    "surah": surah,
                })
    return queue


def get_playlist_id(reciter_id: str, language: str) -> str:
    """Return saved playlist ID for (reciter_id, language), or empty string."""
    state = load()
    playlists = state.get("reciter_playlists", {})
    return playlists.get(f"{reciter_id}:{language}", "") or playlists.get(reciter_id, "")


def set_playlist_id(reciter_id: str, language: str, playlist_id: str) -> None:
    """Persist playlist ID for (reciter_id, language)."""
    state = load()
    playlists = state.setdefault("reciter_playlists", {})
    if playlist_id:
        playlists[f"{reciter_id}:{language}"] = playlist_id
    else:
        playlists.pop(f"{reciter_id}:{language}", None)
    save(state)


def _deep_merge(base: dict, overrides: dict) -> None:
    for k, v in overrides.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
