import json
import os
import shutil
import subprocess
import sys

CONFIG_DIR = os.path.expanduser("~/.config/cloud-client")
DEFAULT_CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
DEFAULT_CREDENTIALS_PATH = os.path.join(CONFIG_DIR, "credentials.json")
DEFAULT_TOKEN_PATH = os.path.join(CONFIG_DIR, "gdrive_token.json")
LOCAL_BIN_DIR = os.path.join(CONFIG_DIR, "bin")
LOCAL_PROTON_BIN = os.path.join(LOCAL_BIN_DIR, "proton-drive")
PROTON_CLI_URL = "https://proton.me/download/drive/cli/0.9.0/linux-x64/proton-drive"

DEFAULT_CONFIG = {
    "gdrive_credentials_path": DEFAULT_CREDENTIALS_PATH,
    "gdrive_token_path": DEFAULT_TOKEN_PATH,
    "download_dir": os.path.expanduser("~/Downloads"),
}


def get_bundled_dir() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def load_config(path: str = DEFAULT_CONFIG_PATH) -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                if isinstance(data.get("gdrive_credentials_path"), str) and data["gdrive_credentials_path"].strip():
                    cfg["gdrive_credentials_path"] = os.path.expanduser(data["gdrive_credentials_path"].strip())
                if isinstance(data.get("gdrive_token_path"), str) and data["gdrive_token_path"].strip():
                    cfg["gdrive_token_path"] = os.path.expanduser(data["gdrive_token_path"].strip())
                if isinstance(data.get("download_dir"), str) and data["download_dir"].strip():
                    cfg["download_dir"] = os.path.expanduser(data["download_dir"].strip())
        except Exception:
            pass
    return cfg


def save_config(cfg: dict, path: str = DEFAULT_CONFIG_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    clean = {
        "gdrive_credentials_path": os.path.expanduser(
            str(cfg.get("gdrive_credentials_path", DEFAULT_CREDENTIALS_PATH)).strip()
        ),
        "gdrive_token_path": os.path.expanduser(
            str(cfg.get("gdrive_token_path", DEFAULT_TOKEN_PATH)).strip()
        ),
        "download_dir": os.path.expanduser(
            str(cfg.get("download_dir", os.path.expanduser("~/Downloads"))).strip()
        ),
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)


def _download_proton_cli(target_path: str) -> bool:
    os.makedirs(os.path.dirname(target_path), exist_ok=True)
    tmp_path = f"{target_path}.tmp"
    try:
        if shutil.which("curl"):
            subprocess.run(
                ["curl", "-fsSL", "--retry", "2", "--connect-timeout", "10", PROTON_CLI_URL, "-o", tmp_path],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        elif shutil.which("wget"):
            subprocess.run(
                ["wget", "-q", "--tries=2", "--timeout=10", PROTON_CLI_URL, "-O", tmp_path],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            return False

        if not os.path.isfile(tmp_path) or os.path.getsize(tmp_path) == 0:
            return False
        os.chmod(tmp_path, 0o755)

        chk = subprocess.run([tmp_path, "--help"], capture_output=True, text=True)
        if chk.returncode not in (0, 1, 2) and not chk.stdout and not chk.stderr:
            return False

        os.replace(tmp_path, target_path)
        os.chmod(target_path, 0o755)
        return True
    except Exception:
        return False
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def ensure_runtime_setup(download_proton_if_missing: bool = True) -> tuple[dict, list[str]]:
    """Bereitet Konfigurationsordner, config.json und ggf. proton-drive automatisch vor."""
    messages: list[str] = []
    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(LOCAL_BIN_DIR, exist_ok=True)

    cfg = load_config(DEFAULT_CONFIG_PATH)
    if not os.path.isfile(DEFAULT_CONFIG_PATH):
        save_config(cfg, DEFAULT_CONFIG_PATH)
        messages.append(f"Konfiguration angelegt: {DEFAULT_CONFIG_PATH}")

    os.makedirs(cfg["download_dir"], exist_ok=True)

    current_path = os.environ.get("PATH", "")
    path_parts = current_path.split(":") if current_path else []
    for extra_dir in (LOCAL_BIN_DIR, os.path.expanduser("~/.local/bin")):
        if os.path.isdir(extra_dir) and extra_dir not in path_parts:
            path_parts.insert(0, extra_dir)
    os.environ["PATH"] = ":".join(path_parts)

    if not shutil.which("proton-drive") and not os.path.isfile(LOCAL_PROTON_BIN):
        if download_proton_if_missing:
            messages.append("proton-drive nicht gefunden – lade CLI herunter…")
            if _download_proton_cli(LOCAL_PROTON_BIN):
                messages.append(f"proton-drive bereitgestellt unter: {LOCAL_PROTON_BIN}")
            else:
                messages.append("proton-drive konnte nicht automatisch heruntergeladen werden.")

    return cfg, messages