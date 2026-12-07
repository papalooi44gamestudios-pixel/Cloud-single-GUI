import json
import os

CONFIG_DIR = os.path.expanduser("~/.config/cloud-client")
DEFAULT_CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
DEFAULT_CREDENTIALS_PATH = os.path.join(CONFIG_DIR, "credentials.json")
DEFAULT_TOKEN_PATH = os.path.join(CONFIG_DIR, "gdrive_token.json")

DEFAULT_CONFIG = {
    "gdrive_credentials_path": DEFAULT_CREDENTIALS_PATH,
    "gdrive_token_path": DEFAULT_TOKEN_PATH,
    "download_dir": os.path.expanduser("~/Downloads"),
}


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