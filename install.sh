#!/usr/bin/env bash
# Install the standalone generator on Raspberry Pi OS 64-bit (Bookworm or later).
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "This installer is for Raspberry Pi OS/Linux." >&2
  exit 1
fi

if ! command -v apt-get >/dev/null 2>&1; then
  echo "apt-get was not found. Install Python 3, venv, FFmpeg, Noto Naskh Arabic and DejaVu Sans manually." >&2
  exit 1
fi

sudo apt-get update
# fonts-sil-scheherazade: full Quranic Unicode coverage (Arabic text)
# KFGQPC Uthmanic Script HAFS is downloaded separately (Ayah number circle ligatures)
sudo apt-get install -y python3 python3-venv python3-pip ffmpeg fonts-noto-core fonts-dejavu-core fonts-sil-scheherazade curl

# Install Quranic Uthmanic font (KFGQPC) for the Ayah number circle rendering
mkdir -p "$HOME/.local/share/fonts"
if ! fc-list : family | grep -qi "KFGQPC Uthmanic Script HAFS"; then
  echo "Downloading and installing KFGQPC Uthmanic Script HAFS font..."
  curl -sL "https://raw.githubusercontent.com/raflyfahrezi/KFGQPC-Uthmanic-Script-HAFS-Regular/master/arabic.otf" \
    -o "$HOME/.local/share/fonts/KFGQPC_Uthmanic_Script_HAFS.otf"
  fc-cache -f "$HOME/.local/share/fonts"
fi

SHARED_VENV="$PROJECT_DIR/../.venv"
if [[ ! -d "$SHARED_VENV" ]]; then
  python3 -m venv "$SHARED_VENV"
fi
ln -sfn "$SHARED_VENV" "$PROJECT_DIR/.venv"

"$PROJECT_DIR/.venv/bin/python" -m pip install --upgrade pip
"$PROJECT_DIR/.venv/bin/python" -m pip install -r requirements.txt

if [[ -d "$PROJECT_DIR/../UploadVerse" ]]; then
  ln -sfn "$SHARED_VENV" "$PROJECT_DIR/../UploadVerse/.venv"
  "$PROJECT_DIR/.venv/bin/python" -m pip install -e "$PROJECT_DIR/../UploadVerse"
fi

echo
echo "Verifying FFmpeg and the Arabic fonts..."
ffmpeg -hide_banner -filters 2>/dev/null | grep -E '(^| )ass( |$)' >/dev/null || {
  echo "FFmpeg was installed but does not include the required libass filter." >&2
  exit 1
}
fc-match "KFGQPC Uthmanic Script HAFS" | grep -Ei "KFGQPC" >/dev/null || {
  echo "KFGQPC Uthmanic Script HAFS could not be resolved after installation." >&2
  exit 1
}
fc-match "Scheherazade" | grep -Ei "Scheherazade" >/dev/null || {
  echo "Scheherazade font could not be resolved after installation." >&2
  exit 1
}

chmod +x app.py QuranScheduler.desktop
echo "Installation complete. Next: python3 app.py"
