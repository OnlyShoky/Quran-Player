#!/usr/bin/env python3
"""
Quran Video Scheduler & Monitor — Single-Command Launcher.

Usage:
    python app.py
    ./app.py
    python app.py --port 5050 --autostart
"""

import argparse
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.resolve()
VENV_PYTHON = PROJECT_ROOT / ".venv" / "bin" / "python"

# Auto-switch into the project's virtualenv if launched with system python
if VENV_PYTHON.exists() and Path(sys.executable).resolve() != VENV_PYTHON.resolve():
    os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), str(Path(__file__).resolve()), *sys.argv[1:]])

sys.path.insert(0, str(PROJECT_ROOT))

from quran_scheduler.monitor import app
from quran_scheduler.scheduler import controller, setup_logging


def _get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main() -> None:
    parser = argparse.ArgumentParser(description="Quran Video Scheduler & Web UI")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=5050, help="Web UI port (default: 5050)")
    parser.add_argument("--autostart", action="store_true", help="Start 24/7 scheduler automatically")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args()

    setup_logging()

    if args.autostart:
        controller.start_scheduler()

    lan_ip = _get_lan_ip()
    local_url = f"http://127.0.0.1:{args.port}"
    lan_url = f"http://{lan_ip}:{args.port}"

    print("=" * 56)
    print("🕌 Quran Video Scheduler & Web UI")
    print(f"   Local:   {local_url}")
    print(f"   Network: {lan_url}")
    print("=" * 56)

    if not args.no_browser and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        def _open():
            time.sleep(1.2)
            webbrowser.open(local_url)
        threading.Thread(target=_open, daemon=True).start()

    app.run(host=args.host, port=args.port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
