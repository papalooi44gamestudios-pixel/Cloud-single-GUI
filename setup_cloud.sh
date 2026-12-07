#!/usr/bin/env bash
set -u

PROVIDER="${1:-proton}"
REMOTE_NAME="${2:-gdrive}"

clear
echo "=================================================="
echo "  Cloud-Verbindung einrichten"
echo "=================================================="
echo ""

if [ "${PROVIDER}" = "proton" ]; then
    echo "Dienst: Proton Drive"
    echo "1. Melde dich mit deinem Proton-Konto an."
    echo "2. Folge den Eingabeaufforderungen im Terminal."
    echo "3. Danach wird /my-files getestet."
    echo ""
    echo "$ proton-drive login"
    proton-drive login
    echo ""
    echo "$ proton-drive filesystem list /my-files"
    proton-drive filesystem list /my-files
elif [ "${PROVIDER}" = "gdrive" ]; then
    echo "Dienst: Google Drive (rclone)"
    echo "Remote-Name: ${REMOTE_NAME}"
    echo "1. In 'rclone config' ein neues Remote anlegen (n) -> Namen '${REMOTE_NAME}' vergeben -> Typ 'drive' wählen."
    echo "2. OAuth im Browser abschließen oder bei bestehendem Remote neu verbinden."
    echo ""
    echo "$ rclone config"
    rclone config
    echo ""
    echo "$ rclone lsd ${REMOTE_NAME}:"
    rclone lsd "${REMOTE_NAME}:"
else
    echo "Unbekannter Dienst: ${PROVIDER}"
fi

echo ""
echo "=================================================="
read -rp "Fertig. Enter drücken, um dieses Fenster zu schließen..." _