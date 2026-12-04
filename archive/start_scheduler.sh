#!/usr/bin/env bash
# start_scheduler.sh — Launch the Quran Scheduler daemon + Web Monitor
#
# Usage:
#   bash start_scheduler.sh                    # default: publish at 10:00, all reciters, es+fr+en
#   bash start_scheduler.sh --time 08:00       # publish at 08:00
#   bash start_scheduler.sh --dry-run          # simulate (no real generation/upload)
#   bash start_scheduler.sh --reset            # reset queue to beginning
#
# The monitor UI is available at: http://<pi-ip>:5050
# Stop everything: kill $(cat /tmp/quran_scheduler.pid) $(cat /tmp/quran_monitor.pid)

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$PROJECT_DIR/.venv/bin/python"
LOG_DIR="$PROJECT_DIR/logs"
mkdir -p "$LOG_DIR"

SCHEDULER_PID_FILE="/tmp/quran_scheduler.pid"
MONITOR_PID_FILE="/tmp/quran_monitor.pid"

echo "🕌 Quran Scheduler + Monitor"
echo "   Project: $PROJECT_DIR"
echo "   Python:  $VENV"
echo ""

# Kill existing processes if any
if [[ -f "$SCHEDULER_PID_FILE" ]]; then
  OLD_PID=$(cat "$SCHEDULER_PID_FILE")
  if kill -0 "$OLD_PID" 2>/dev/null; then
    echo "⏹  Stopping existing scheduler (PID $OLD_PID)..."
    kill "$OLD_PID" || true
    sleep 1
  fi
fi
if [[ -f "$MONITOR_PID_FILE" ]]; then
  OLD_PID=$(cat "$MONITOR_PID_FILE")
  if kill -0 "$OLD_PID" 2>/dev/null; then
    echo "⏹  Stopping existing monitor (PID $OLD_PID)..."
    kill "$OLD_PID" || true
    sleep 1
  fi
fi

# Start Web Monitor (background, port 5050)
echo "🌐 Starting web monitor on :5050..."
"$VENV" -m quran_scheduler.monitor \
  --host 0.0.0.0 --port 5050 \
  >> "$LOG_DIR/monitor.log" 2>&1 &
MONITOR_PID=$!
echo "$MONITOR_PID" > "$MONITOR_PID_FILE"
echo "   Monitor PID: $MONITOR_PID  →  http://$(hostname -I | awk '{print $1}'):5050"

sleep 1

# Start Scheduler daemon (foreground so you see output, or use & to background)
echo "⚙️  Starting scheduler daemon..."
echo "   Pass extra args: $*"
echo ""
"$VENV" -m quran_scheduler.scheduler "$@" &
SCHEDULER_PID=$!
echo "$SCHEDULER_PID" > "$SCHEDULER_PID_FILE"
echo "   Scheduler PID: $SCHEDULER_PID"
echo ""
echo "✅ Both services running."
echo "   Web UI  → http://$(hostname -I | awk '{print $1}'):5050"
echo "   Logs    → $LOG_DIR/scheduler.log"
echo ""
echo "To stop: kill \$(cat $SCHEDULER_PID_FILE) \$(cat $MONITOR_PID_FILE)"
echo ""

# Wait for scheduler to finish (or Ctrl+C)
wait $SCHEDULER_PID || true
