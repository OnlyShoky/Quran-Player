#!/usr/bin/env bash
# Generate and verify a small real video (Surah 114) using the live Quran API.
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -x "$PROJECT_DIR/../.venv/bin/python" ]]; then
  PYTHON_BIN="$PROJECT_DIR/../.venv/bin/python"
elif [[ -x "$PROJECT_DIR/.venv/bin/python" ]]; then
  PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"
else
  echo "Environment not found in $PROJECT_DIR/../.venv or $PROJECT_DIR/.venv. Run: bash install.sh" >&2
  exit 1
fi

command -v ffmpeg >/dev/null
command -v ffprobe >/dev/null
ffmpeg -hide_banner -filters 2>/dev/null | grep -E '(^| )ass( |$)' >/dev/null
fc-match "KFGQPC Uthmanic Script HAFS" | grep -Ei "KFGQPC|Noto Naskh Arabic" >/dev/null
"$PYTHON_BIN" -m src.cli.main validate-config

"$PYTHON_BIN" -m src.cli.main generate-video \
  --surah 108 \
  --reciter ar.alafasy \
  --reciter-name "Mishary Rashid Alafasy" \
  --language es \
  --orientation horizontal \
  --background-type image

VIDEO="outputs/ar.alafasy/114_es_vertical.mp4"
test -s "$VIDEO"
ffprobe -v error -show_entries format=duration,size -of default=noprint_wrappers=1 "$VIDEO"
echo "Test passed: $PROJECT_DIR/$VIDEO"
