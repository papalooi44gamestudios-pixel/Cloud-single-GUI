#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv"
BIN_DIR="${SCRIPT_DIR}/bin"
CONFIG_DIR="${HOME}/.config/cloud-client"
CONFIG_FILE="${CONFIG_DIR}/config.json"

PROTON_URL="https://proton.me/download/drive/cli/0.9.0/linux-x64/proton-drive"
PROTON_LOCAL_BIN="${BIN_DIR}/proton-drive"
PROTON_SYSTEM_LINK="/usr/local/bin/proton-drive"

APT_UPDATED=0

log() {
    echo "[install.sh] $*"
}

warn() {
    echo "[install.sh] WARNUNG: $*" >&2
}

ensure_apt_update() {
    if [ "${APT_UPDATED}" -eq 0 ]; then
        log "Aktualisiere Paketquellen (apt-get update)..."
        sudo DEBIAN_FRONTEND=noninteractive apt-get update
        APT_UPDATED=1
    fi
}

install_system_packages() {
    local missing_pkgs=()

    if ! command -v python3 >/dev/null 2>&1; then
        missing_pkgs+=(python3)
    fi
    if ! python3 -c "import venv" >/dev/null 2>&1; then
        missing_pkgs+=(python3-venv)
    fi
    if ! python3 -c "import tkinter" >/dev/null 2>&1; then
        missing_pkgs+=(python3-tk)
    fi
    if ! command -v curl >/dev/null 2>&1 && ! command -v wget >/dev/null 2>&1; then
        missing_pkgs+=(curl)
    fi
    if ! command -v xdg-open >/dev/null 2>&1; then
        missing_pkgs+=(xdg-utils)
    fi
    if [ ! -f /etc/ssl/certs/ca-certificates.crt ]; then
        missing_pkgs+=(ca-certificates)
    fi

    if [ "${#missing_pkgs[@]}" -gt 0 ]; then
        ensure_apt_update
        log "Installiere Systempakete: ${missing_pkgs[*]}..."
        sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "${missing_pkgs[@]}"
    else
        log "Alle benötigten Systempakete sind bereits vorhanden."
    fi
}

download_file() {
    local url="$1"
    local dest="$2"
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL --retry 3 --connect-timeout 15 "${url}" -o "${dest}"
    elif command -v wget >/dev/null 2>&1; then
        wget -q --tries=3 --timeout=15 "${url}" -O "${dest}"
    else
        return 1
    fi
}

install_proton_cli() {
    if command -v proton-drive >/dev/null 2>&1; then
        log "proton-drive CLI gefunden: $(command -v proton-drive)"
        return 0
    fi

    mkdir -p "${BIN_DIR}"
    local tmp_file
    tmp_file="$(mktemp)"

    log "Lade proton-drive CLI (0.9.0 linux-x64) herunter..."
    if ! download_file "${PROTON_URL}" "${tmp_file}" || [ ! -s "${tmp_file}" ]; then
        rm -f "${tmp_file}"
        warn "Konnte proton-drive nicht herunterladen. Du kannst es später manuell nach ${PROTON_LOCAL_BIN} legen."
        return 0
    fi

    chmod +x "${tmp_file}"
    if ! "${tmp_file}" --help >/dev/null 2>&1 && ! "${tmp_file}" --version >/dev/null 2>&1; then
        rm -f "${tmp_file}"
        warn "Heruntergeladene proton-drive-Datei ist auf dieser Architektur nicht direkt ausführbar."
        return 0
    fi

    mv "${tmp_file}" "${PROTON_LOCAL_BIN}"
    chmod +x "${PROTON_LOCAL_BIN}"

    if [ -d /usr/local/bin ] && sudo -n true >/dev/null 2>&1 || true; then
        sudo ln -sf "${PROTON_LOCAL_BIN}" "${PROTON_SYSTEM_LINK}" 2>/dev/null || true
    fi
    log "proton-drive installiert unter ${PROTON_LOCAL_BIN}."
}

setup_venv_and_deps() {
    if [ ! -d "${VENV_DIR}" ] || [ ! -x "${VENV_DIR}/bin/python3" ]; then
        log "Erstelle virtuelle Python-Umgebung in ${VENV_DIR}..."
        rm -rf "${VENV_DIR}"
        python3 -m venv "${VENV_DIR}"
    fi

    log "Aktualisiere pip und installiere Python-Pakete..."
    "${VENV_DIR}/bin/pip" install --upgrade pip wheel setuptools >/dev/null
    "${VENV_DIR}/bin/pip" install --upgrade \
        customtkinter \
        pillow \
        google-api-python-client \
        google-auth-httplib2 \
        google-auth-oauthlib
}

init_config_and_permissions() {
    mkdir -p "${CONFIG_DIR}"
    if [ ! -f "${CONFIG_FILE}" ]; then
        cat > "${CONFIG_FILE}" <<EOF
{
  "gdrive_credentials_path": "${CONFIG_DIR}/credentials.json",
  "gdrive_token_path": "${CONFIG_DIR}/gdrive_token.json",
  "download_dir": "${HOME}/Downloads"
}
EOF
        log "Standard-Konfiguration erstellt: ${CONFIG_FILE}"
    fi

    for script_name in "starter.sh" "setup_cloud.sh" "install.sh"; do
        if [ -f "${SCRIPT_DIR}/${script_name}" ]; then
            chmod +x "${SCRIPT_DIR}/${script_name}"
        fi
    done
}

main() {
    log "Starte Voll-Setup für Cloud Client auf $(uname -s -m)..."
    install_system_packages
    install_proton_cli
    setup_venv_and_deps
    init_config_and_permissions
    log "Setup erfolgreich abgeschlossen! Starten mit: ./starter.sh"
}

main "$@"