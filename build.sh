#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv"
VENV_PY="${VENV_DIR}/bin/python3"
VENV_PIP="${VENV_DIR}/bin/pip"
APP_NAME="cloud-client"

if [ ! -x "${VENV_PY}" ]; then
    echo "[build_binary.sh] Fehler: ${VENV_PY} nicht gefunden. Zuerst ./install.sh ausführen." >&2
    exit 1
fi

echo "[build_binary.sh] Installiere/prüfe PyInstaller..."
"${VENV_PIP}" install --upgrade pyinstaller >/dev/null

echo "[build_binary.sh] Baue Binary '${APP_NAME}'..."
"${VENV_PY}" -m PyInstaller \
    --noconfirm \
    --clean \
    --onefile \
    --windowed \
    --name "${APP_NAME}" \
    --collect-all customtkinter \
    --collect-all googleapiclient \
    --collect-all google_auth_oauthlib \
    --hidden-import PIL._tkinter_finder \
    "${SCRIPT_DIR}/main.py"

echo "[build_binary.sh] Fertig! Binary liegt unter: ${SCRIPT_DIR}/dist/${APP_NAME}"