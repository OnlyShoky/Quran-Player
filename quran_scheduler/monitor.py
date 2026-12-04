"""
Quran Scheduler — Interactive Web UI Server (Flask).

Provides monitoring + full control over the 24/7 scheduler, test runs,
configuration (reciters, surah range, languages, orientation, background),
and generated outputs browser.
"""

import argparse
import json
import logging
import shutil
import sys
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_from_directory

PROJECT_ROOT = Path(__file__).parent.parent.resolve()
SCHEDULER_DIR = Path(__file__).parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

from quran_scheduler import state as st
from quran_scheduler.scheduler import (
    controller,
    get_reciter_by_id,
    load_reciters_config,
    setup_logging,
)

app = Flask(__name__, template_folder=str(SCHEDULER_DIR / "templates"))
logger = logging.getLogger("quran_monitor")

LOG_FILE = PROJECT_ROOT / "logs" / "scheduler.log"
RECITERS_FILE = SCHEDULER_DIR / "reciters.json"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"

SURAH_NAMES = {
    1: "Al-Fatihah", 2: "Al-Baqarah", 3: "Ali 'Imran", 4: "An-Nisa", 5: "Al-Ma'idah",
    6: "Al-An'am", 7: "Al-A'raf", 8: "Al-Anfal", 9: "At-Tawbah", 10: "Yunus",
    11: "Hud", 12: "Yusuf", 13: "Ar-Ra'd", 14: "Ibrahim", 15: "Al-Hijr",
    16: "An-Nahl", 17: "Al-Isra", 18: "Al-Kahf", 19: "Maryam", 20: "Ta-Ha",
    21: "Al-Anbiya", 22: "Al-Hajj", 23: "Al-Mu'minun", 24: "An-Nur", 25: "Al-Furqan",
    26: "Ash-Shu'ara", 27: "An-Naml", 28: "Al-Qasas", 29: "Al-Ankabut", 30: "Ar-Rum",
    31: "Luqman", 32: "As-Sajdah", 33: "Al-Ahzab", 34: "Saba", 35: "Fatir",
    36: "Ya-Sin", 37: "As-Saffat", 38: "Sad", 39: "Az-Zumar", 40: "Ghafir",
    41: "Fussilat", 42: "Ash-Shura", 43: "Az-Zukhruf", 44: "Ad-Dukhan", 45: "Al-Jathiyah",
    46: "Al-Ahqaf", 47: "Muhammad", 48: "Al-Fath", 49: "Al-Hujurat", 50: "Qaf",
    51: "Adh-Dhariyat", 52: "At-Tur", 53: "An-Najm", 54: "Al-Qamar", 55: "Ar-Rahman",
    56: "Al-Waqi'ah", 57: "Al-Hadid", 58: "Al-Mujadila", 59: "Al-Hashr", 60: "Al-Mumtahanah",
    61: "As-Saf", 62: "Al-Jumu'ah", 63: "Al-Munafiqun", 64: "At-Taghabun", 65: "At-Talaq",
    66: "At-Tahrim", 67: "Al-Mulk", 68: "Al-Qalam", 69: "Al-Haqqah", 70: "Al-Ma'arij",
    71: "Nuh", 72: "Al-Jinn", 73: "Al-Muzzammil", 74: "Al-Muddaththir", 75: "Al-Qiyamah",
    76: "Al-Insan", 77: "Al-Mursalat", 78: "An-Naba", 79: "An-Nazi'at", 80: "Abasa",
    81: "At-Takwir", 82: "Al-Infitar", 83: "Al-Mutaffifin", 84: "Al-Inshiqaq", 85: "Al-Buruj",
    86: "At-Tariq", 87: "Al-A'la", 88: "Al-Ghashiyah", 89: "Al-Fajr", 90: "Al-Balad",
    91: "Ash-Shams", 92: "Al-Layl", 93: "Ad-Duhah", 94: "Ash-Sharh", 95: "At-Tin",
    96: "Al-Alaq", 97: "Al-Qadr", 98: "Al-Bayyinah", 99: "Az-Zalzalah", 100: "Al-Adiyat",
    101: "Al-Qari'ah", 102: "At-Takathur", 103: "Al-Asr", 104: "Al-Humazah", 105: "Al-Fil",
    106: "Quraysh", 107: "Al-Ma'un", 108: "Al-Kawthar", 109: "Al-Kafirun", 110: "An-Nasr",
    111: "Al-Masad", 112: "Al-Ikhlas", 113: "Al-Falaq", 114: "An-Nas",
}


def _scan_outputs() -> list:
    """List generated media/metadata files in outputs/."""
    files = []
    if not OUTPUTS_DIR.exists():
        return files
    for p in sorted(OUTPUTS_DIR.rglob("*"), key=lambda x: x.stat().st_mtime if x.is_file() else 0, reverse=True):
        if p.is_file() and p.suffix.lower() in {".mp4", ".png", ".jpg", ".json"}:
            rel = p.relative_to(OUTPUTS_DIR).as_posix()
            stat = p.stat()
            files.append({
                "name": p.name,
                "rel_path": rel,
                "reciter_dir": p.parent.name,
                "ext": p.suffix.lower(),
                "size_mb": round(stat.st_size / (1024 * 1024), 2),
                "mtime": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
                "url": f"/outputs/{rel}",
            })
    return files


def _enrich_state(raw: dict) -> dict:
    state = dict(raw)

    cur = state.get("current", {})
    surah_num = cur.get("surah", 0)
    if surah_num:
        cur["surah_name"] = SURAH_NAMES.get(surah_num, f"Surah {surah_num}")

    queue = state.get("queue", [])
    state["queue_count"] = len(queue)
    state["queue_preview"] = [
        {**item, "surah_name": SURAH_NAMES.get(item["surah"], f"Surah {item['surah']}")}
        for item in queue[:15]
    ]

    published = state.get("published", [])
    state["published_count"] = len(published)
    state["published_recent"] = [
        {**item, "surah_name": SURAH_NAMES.get(item.get("surah", 0), "")}
        for item in published[:30]
    ]

    next_run = state.get("next_run_at", "")
    if next_run:
        try:
            dt = datetime.fromisoformat(next_run)
            state["next_run_human"] = dt.strftime("%Y-%m-%d %H:%M")
        except Exception:
            state["next_run_human"] = next_run
    else:
        state["next_run_human"] = "—"

    total_in_queue = len(queue)
    total_done = state.get("stats", {}).get("total_published", 0)
    total = total_in_queue + total_done
    state["progress_pct"] = round((total_done / total * 100) if total else 0, 1)
    state["total_items"] = total

    # Runtime flags & disk space
    state["scheduler_running"] = controller.is_scheduler_running
    state["task_running"] = controller.is_task_running
    try:
        usage = shutil.disk_usage(str(PROJECT_ROOT))
        state["disk_free_gb"] = round(usage.free / (1024 ** 3), 1)
    except Exception:
        state["disk_free_gb"] = 0

    return state


def _load_reciters():
    try:
        return json.loads(RECITERS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"reciters": [], "languages": {}}


# ── Pages & Static ───────────────────────────────────────────────────────────

@app.route("/")
def index():
    state = _enrich_state(st.load())
    reciters_cfg = _load_reciters()
    return render_template(
        "index.html",
        state=state,
        reciters=reciters_cfg["reciters"],
        surah_names=SURAH_NAMES,
    )


@app.route("/profile/<path:filename>")
def serve_profile(filename):
    return send_from_directory(str(PROJECT_ROOT / "inputs" / "profile"), filename)


@app.route("/outputs/<path:filename>")
def serve_output(filename):
    return send_from_directory(str(OUTPUTS_DIR), filename)


# ── Read APIs ────────────────────────────────────────────────────────────────

@app.route("/api/state")
def api_state():
    return jsonify(_enrich_state(st.load()))


@app.route("/api/logs")
def api_logs():
    n = 120
    if not LOG_FILE.exists():
        return jsonify({"lines": ["(no log file yet)"]})
    lines = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    return jsonify({"lines": lines[-n:]})


@app.route("/api/outputs")
def api_outputs():
    files = _scan_outputs()
    total_mb = round(sum(f["size_mb"] for f in files), 2)
    return jsonify({"files": files, "count": len(files), "total_mb": total_mb})


@app.route("/api/queue")
def api_queue():
    queue = st.load().get("queue", [])
    return jsonify({
        "count": len(queue),
        "items": [{**item, "surah_name": SURAH_NAMES.get(item["surah"], "")} for item in queue[:100]],
    })


@app.route("/api/published")
def api_published():
    published = st.load().get("published", [])
    return jsonify({
        "count": len(published),
        "items": [{**item, "surah_name": SURAH_NAMES.get(item.get("surah", 0), "")} for item in published],
    })


# ── Control APIs ─────────────────────────────────────────────────────────────

@app.route("/api/config", methods=["POST"])
def api_config():
    body = request.get_json(force=True) or {}
    cfg = st.load().get("config", st.default_config())

    if "daily_time" in body:
        cfg["daily_time"] = str(body["daily_time"]).strip() or "10:00"
    if "reciters" in body and isinstance(body["reciters"], list):
        cfg["reciters"] = body["reciters"]
    if "languages" in body and isinstance(body["languages"], list):
        cfg["languages"] = [l for l in body["languages"] if l in {"es", "fr", "en"}]
    if "surah_from" in body:
        cfg["surah_from"] = max(1, min(114, int(body["surah_from"])))
    if "surah_to" in body:
        cfg["surah_to"] = max(cfg["surah_from"], min(114, int(body["surah_to"])))
    if "orientation" in body and body["orientation"] in {"horizontal", "vertical"}:
        cfg["orientation"] = body["orientation"]
    if "background_type" in body and body["background_type"] in {"image", "video"}:
        cfg["background_type"] = body["background_type"]
    if "skip_intro" in body:
        cfg["skip_intro"] = str(body["skip_intro"]).strip()
    if "platforms" in body and isinstance(body["platforms"], list):
        cfg["platforms"] = [p for p in body["platforms"] if p in {"youtube", "tiktok", "instagram"}]
    if "auto_cleanup" in body:
        cfg["auto_cleanup"] = bool(body["auto_cleanup"])
    if "playlist_id" in body:
        cfg["playlist_id"] = str(body["playlist_id"]).strip()
    if "auto_create_playlist" in body:
        cfg["auto_create_playlist"] = bool(body["auto_create_playlist"])

    updates = {"config": cfg}

    rebuild = bool(body.get("rebuild_queue", False))
    if rebuild:
        all_reciters = load_reciters_config()
        selected_ids = set(cfg["reciters"])
        chosen = [r for r in all_reciters if r["id"] in selected_ids] if selected_ids else all_reciters
        langs = cfg["languages"] or ["es", "fr", "en"]
        queue = st.build_queue(chosen, langs, cfg["surah_from"], cfg["surah_to"])
        updates["queue"] = queue
        updates["last_error"] = ""

    st.patch(updates)
    msg = f"Saved! Queue rebuilt with {len(updates['queue'])} items." if rebuild else "Configuration saved."
    return jsonify({"ok": True, "message": msg, "state": _enrich_state(st.load())})


@app.route("/api/scheduler/start", methods=["POST"])
def api_scheduler_start():
    # Ensure queue exists before starting
    state = st.load()
    if not state.get("queue"):
        cfg = state.get("config", st.default_config())
        all_reciters = load_reciters_config()
        selected_ids = set(cfg.get("reciters", []))
        chosen = [r for r in all_reciters if r["id"] in selected_ids] if selected_ids else all_reciters
        langs = cfg.get("languages") or ["es", "fr", "en"]
        q = st.build_queue(chosen, langs, cfg.get("surah_from", 1), cfg.get("surah_to", 114))
        st.patch({"queue": q})

    body = request.get_json(silent=True) or {}
    ok, msg = controller.start_scheduler(dry_run=bool(body.get("dry_run", False)))
    return jsonify({"ok": ok, "message": msg}), (200 if ok else 409)


@app.route("/api/scheduler/stop", methods=["POST"])
def api_scheduler_stop():
    ok, msg = controller.stop_scheduler()
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/stop-task", methods=["POST"])
def api_stop_task():
    ok, msg = controller.stop_active_task()
    return jsonify({"ok": ok, "message": msg})


@app.route("/api/run-test", methods=["POST"])
def api_run_test():
    """Run a single video test: generate only, OR generate + upload (+ optional delete)."""
    body = request.get_json(force=True) or {}
    cfg = st.load().get("config", st.default_config())

    reciter_id = body.get("reciter_id") or (cfg["reciters"][0] if cfg.get("reciters") else "ar.alafasy")
    reciter = get_reciter_by_id(reciter_id)
    if not reciter:
        return jsonify({"ok": False, "message": f"Unknown reciter: {reciter_id}"}), 400

    surah = max(1, min(114, int(body.get("surah", cfg.get("surah_from", 108)))))
    language = body.get("language") or (cfg["languages"][0] if cfg.get("languages") else "es")
    orientation = body.get("orientation") or cfg.get("orientation", "horizontal")
    background_type = body.get("background_type") or cfg.get("background_type", "image")
    skip_intro = body.get("skip_intro", cfg.get("skip_intro", ""))
    publish = bool(body.get("publish", False))
    cleanup = bool(body.get("cleanup", False)) if publish else False
    platforms = body.get("platforms") or cfg.get("platforms", ["youtube"])
    playlist_id = body.get("playlist_id", cfg.get("playlist_id", ""))
    auto_create_playlist = bool(body.get("auto_create_playlist", cfg.get("auto_create_playlist", True)))

    item = {
        "reciter_id": reciter["id"],
        "reciter_name": reciter["name"],
        "bitrate": reciter.get("bitrate", "128"),
        "language": language,
        "surah": surah,
    }
    ok, msg = controller.run_single_async(
        item,
        publish=publish,
        cleanup=cleanup,
        orientation=orientation,
        background_type=background_type,
        skip_intro=skip_intro,
        platforms=platforms,
        playlist_id=playlist_id,
        auto_create_playlist=auto_create_playlist,
        pop_from_queue=False,
    )
    return jsonify({"ok": ok, "message": msg}), (200 if ok else 409)


@app.route("/api/run-now", methods=["POST"])
def api_run_now():
    """Run next item in queue (or custom item) immediately: Generate + Upload (+ optional cleanup)."""
    state = st.load()
    cfg = state.get("config", st.default_config())
    body = request.get_json(silent=True) or {}

    if body.get("surah") and body.get("reciter_id"):
        reciter = get_reciter_by_id(body["reciter_id"])
        if not reciter:
            return jsonify({"ok": False, "message": "Unknown reciter"}), 400
        item = {
            "reciter_id": reciter["id"],
            "reciter_name": reciter["name"],
            "bitrate": reciter.get("bitrate", "128"),
            "language": body.get("language", "es"),
            "surah": int(body["surah"]),
        }
        pop_queue = False
    else:
        queue = state.get("queue", [])
        if not queue:
            return jsonify({"ok": False, "message": "Queue is empty. Configure & build queue first."}), 400
        item = queue[0]
        pop_queue = True

    ok, msg = controller.run_single_async(
        item,
        publish=True,
        cleanup=bool(cfg.get("auto_cleanup", True)),
        orientation=cfg.get("orientation", "horizontal"),
        background_type=cfg.get("background_type", "image"),
        skip_intro=cfg.get("skip_intro", ""),
        platforms=cfg.get("platforms", ["youtube"]),
        playlist_id=cfg.get("playlist_id", ""),
        auto_create_playlist=bool(cfg.get("auto_create_playlist", True)),
        pop_from_queue=pop_queue,
    )
    return jsonify({"ok": ok, "message": msg}), (200 if ok else 409)


@app.route("/api/playlists/clear", methods=["POST"])
def api_playlists_clear():
    """Clear saved auto-created playlist IDs (all or a single key)."""
    body = request.get_json(silent=True) or {}
    key = body.get("key", "")
    state = st.load()
    playlists = state.get("reciter_playlists", {})
    if key:
        playlists.pop(key, None)
    else:
        playlists.clear()
    state["reciter_playlists"] = playlists
    st.save(state)
    return jsonify({"ok": True, "message": "Saved playlists updated."})


@app.route("/api/outputs/clean", methods=["POST"])
def api_outputs_clean():
    """Remove all generated files in outputs/ and temp/ to free space."""
    if controller.is_task_running:
        return jsonify({"ok": False, "message": "Cannot clean while a task is running"}), 409
    removed = 0
    if OUTPUTS_DIR.exists():
        for p in OUTPUTS_DIR.rglob("*"):
            if p.is_file() and p.suffix.lower() in {".mp4", ".png", ".jpg", ".json"}:
                p.unlink()
                removed += 1
    temp_dir = PROJECT_ROOT / "temp"
    if temp_dir.exists():
        shutil.rmtree(temp_dir, ignore_errors=True)
    return jsonify({"ok": True, "message": f"Removed {removed} file(s)"})


def main():
    parser = argparse.ArgumentParser(description="Quran Scheduler Web UI")
    parser.add_argument("--port", type=int, default=5050)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    setup_logging()
    logger.info(f"Starting monitor on http://{args.host}:{args.port}")
    app.run(host=args.host, port=args.port, debug=args.debug, use_reloader=False)


if __name__ == "__main__":
    main()
