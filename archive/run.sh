#!/usr/bin/env bash
# Run any Quran Video Generator CLI command from this standalone directory.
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

cd "$PROJECT_DIR"

if [[ "${1:-}" =~ \.py$ ]]; then
  exec "$PYTHON_BIN" "$@"
else
  exec "$PYTHON_BIN" -m src.cli.main "$@"
fi
