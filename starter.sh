#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv"
VENV_PYTHON="${VENV_DIR}/bin/python3"
BIN_DIR="${SCRIPT_DIR}/bin"
INSTALL_SCRIPT="${SCRIPT_DIR}/install.sh"
MAIN_SCRIPT="${SCRIPT_DIR}/main.py"

export PATH="${BIN_DIR}:/usr/local/bin:${PATH}"

check_ready() {
    [ -x "${VENV_PYTHON}" ] || return 1
    "${VENV_PYTHON}" -c "import tkinter, customtkinter, PIL, googleapiclient.discovery, google_auth_oauthlib.flow" >/dev/null 2>&1 || return 1
    command -v proton-drive >/dev/null 2>&1 || return 1
    return 0
}

if ! check_ready; then
    echo "[starter.sh] Abhängigkeiten fehlen oder sind unvollständig – starte install.sh..."
    if [ ! -f "${INSTALL_SCRIPT}" ]; then
        echo "[starter.sh] Fehler: ${INSTALL_SCRIPT} nicht gefunden." >&2
        exit 1
    fi
    chmod +x "${INSTALL_SCRIPT}"
    "${INSTALL_SCRIPT}"
fi

exec "${VENV_PYTHON}" "${MAIN_SCRIPT}" "$@" 2> >(grep -v "does not contain a key named 'antialiasing'" >&2)