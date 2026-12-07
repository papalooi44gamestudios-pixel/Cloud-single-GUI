#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv"
VENV_PY="${VENV_DIR}/bin/python3"
VENV_PIP="${VENV_DIR}/bin/pip"
APP_NAME="cloud-client"

if [ ! -x "${VENV_PY}" ]; then
    echo "[build.sh] Fehler: ${VENV_PY} nicht gefunden. Zuerst ./install.sh ausführen." >&2
    exit 1
fi

echo "[build.sh] Installiere/prüfe PyInstaller..."
"${VENV_PIP}" install --upgrade pyinstaller >/dev/null

ADD_DATA_ARGS=()
if [ -f "${SCRIPT_DIR}/install.sh" ]; then
    ADD_DATA_ARGS+=(--add-data "${SCRIPT_DIR}/install.sh:.")
fi
if [ -f "${SCRIPT_DIR}/setup_cloud.sh" ]; then
    ADD_DATA_ARGS+=(--add-data "${SCRIPT_DIR}/setup_cloud.sh:.")
fi

echo "[build.sh] Baue Binary '${APP_NAME}' inklusive Setup-Skripte..."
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
    "${ADD_DATA_ARGS[@]}" \
    "${SCRIPT_DIR}/main.py"

echo "[build.sh] Fertig! Binary liegt unter: ${SCRIPT_DIR}/dist/${APP_NAME}"