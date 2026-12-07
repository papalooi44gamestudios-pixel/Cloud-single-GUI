#!/usr/bin/env bash
set -euo pipefail

# Absolutes Projektverzeichnis ermitteln, egal von wo das Skript gestartet wird
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_PYTHON="$SCRIPT_DIR/.venv/bin/python"
MAIN_SCRIPT="$SCRIPT_DIR/main.py"

if [ ! -x "$VENV_PYTHON" ]; then
  echo "FEHLER: Virtuelle Umgebung nicht gefunden unter: $SCRIPT_DIR/.venv" >&2
  echo "Bitte zuerst mit 'python3 -m venv .venv' anlegen und Abhängigkeiten installieren." >&2
  exit 1
fi

if [ ! -f "$MAIN_SCRIPT" ]; then
  echo "FEHLER: Startdatei nicht gefunden unter: $MAIN_SCRIPT" >&2
  exit 1
fi

# Optional: .venv aktivieren, falls Kindprozesse VIRTUAL_ENV erwarten
if [ -f "$SCRIPT_DIR/.venv/bin/activate" ]; then
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/.venv/bin/activate"
fi

exec "$VENV_PYTHON" "$MAIN_SCRIPT" "$@"
