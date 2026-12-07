import io
import mimetypes
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
PROTON_ROW_RE = re.compile(
    r"(?P<user>\S+@\S+)\s+"
    r"(?P<mon>[A-Za-z]{3})\s+(?P<day>\d{1,2})\s+(?P<year>\d{4})\s+"
    r"(?P<time>\d{1,2}:\d{2})\s+"
    r"(?P<size>-(?:\s+[A-Za-z]+)?|\d+(?:\.\d+)?\s+[A-Za-z]+)\s+"
    r"(?P<name>.+?)\s*$"
)

MONTHS_DE = {
    "jan": "Jan.", "feb": "Feb.", "mar": "März", "apr": "Apr.",
    "may": "Mai", "jun": "Juni", "jul": "Juli", "aug": "Aug.",
    "sep": "Sept.", "oct": "Okt.", "nov": "Nov.", "dec": "Dez.",
}

FOLDER_MIME = "application/vnd.google-apps.folder"
GOOGLE_EXPORT_MAP = {
    "application/vnd.google-apps.document": ("application/pdf", ".pdf"),
    "application/vnd.google-apps.spreadsheet": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xlsx",
    ),
    "application/vnd.google-apps.presentation": ("application/pdf", ".pdf"),
}
GDRIVE_SCOPES = ["https://www.googleapis.com/auth/drive"]

try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
    HAS_GDRIVE_API = True
except ImportError:
    HAS_GDRIVE_API = False


def format_human_size(num_bytes: int | None) -> str:
    if num_bytes is None or num_bytes < 0:
        return "—"
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    val = float(num_bytes)
    for unit in units:
        if val < 1024 or unit == units[-1]:
            return f"{int(val)} B" if unit == "B" else f"{val:.2f} {unit}"
        val /= 1024.0
    return f"{num_bytes} B"


def _format_iso_date(iso_str: str | None) -> str:
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone()
        return dt.strftime("%Y-%m-%d, %H:%M")
    except Exception:
        return iso_str[:16]


def _escape_drive_query_value(val: str) -> str:
    return val.replace("\\", "\\\\").replace("'", "\\'")


@dataclass
class CloudEntry:
    name: str
    changed: str
    size: str


@dataclass
class CommandResult:
    args: list[str]
    returncode: int
    stdout: str = ""
    stderr: str = ""


class CloudProvider:
    key: str = "cloud"
    label: str = "Cloud"
    root_path: str = "/"

    def normalize_path(self, path: str) -> str:
        p = (path or self.root_path).strip()
        if not p.startswith("/"):
            p = "/" + p
        return p.rstrip("/") or "/"

    def parent_path(self, path: str) -> str:
        norm = self.normalize_path(path)
        if norm in ("/", self.root_path):
            return self.root_path
        parent = os.path.dirname(norm)
        return parent if parent else self.root_path

    def check_connection(self) -> tuple[bool, str, str]:
        raise NotImplementedError

    def list_entries(self, remote_path: str) -> tuple[list[CloudEntry], str, str]:
        raise NotImplementedError

    def download(self, remote_path: str, local_dir: str) -> CommandResult:
        raise NotImplementedError

    def upload(self, local_paths: list[str], remote_parent: str, options: dict) -> CommandResult:
        raise NotImplementedError


class ProtonDriveProvider(CloudProvider):
    key = "proton"
    label = "Proton Drive"
    root_path = "/my-files"

    def check_connection(self) -> tuple[bool, str, str]:
        cmd = ["proton-drive", "filesystem", "list", self.root_path]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            return True, " ".join(cmd), "Verbunden"
        err = res.stderr.strip() or res.stdout.strip() or "Nicht verbunden"
        return False, " ".join(cmd), err

    def list_entries(self, remote_path: str) -> tuple[list[CloudEntry], str, str]:
        target = self.normalize_path(remote_path)
        cmd = ["proton-drive", "filesystem", "list", target]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            err = res.stderr.strip() or res.stdout.strip() or "Unbekannter Fehler"
            return [], " ".join(cmd), err

        entries: list[CloudEntry] = []
        for raw_line in res.stdout.splitlines():
            line = ANSI_RE.sub("", raw_line).strip()
            if not line or line.lower().startswith(("name", "type", "---", "===")):
                continue
            m = PROTON_ROW_RE.search(line)
            if m:
                mon_de = MONTHS_DE.get(m.group("mon").lower(), m.group("mon"))
                changed = f"{int(m.group('day'))}. {mon_de} {m.group('year')}, {m.group('time')}"
                size = "—" if m.group("size").strip() == "-" else m.group("size").strip()
                entries.append(CloudEntry(name=m.group("name").strip(), changed=changed, size=size))
            else:
                entries.append(CloudEntry(name=line, changed="", size=""))
        return entries, " ".join(cmd), ""

    def download(self, remote_path: str, local_dir: str) -> CommandResult:
        cmd = ["proton-drive", "filesystem", "download", self.normalize_path(remote_path), local_dir]
        res = subprocess.run(cmd, capture_output=True, text=True)
        return CommandResult(cmd, res.returncode, res.stdout, res.stderr)

    def upload(self, local_paths: list[str], remote_parent: str, options: dict) -> CommandResult:
        cmd = [
            "proton-drive", "filesystem", "upload",
            "-f", options.get("file_conflict", "create-new-revision"),
            "-d", options.get("folder_conflict", "merge"),
        ]
        if options.get("skip_thumbnails"):
            cmd.append("-t")
        cmd.extend(local_paths)
        cmd.append(self.normalize_path(remote_parent))
        res = subprocess.run(cmd, capture_output=True, text=True)
        return CommandResult(cmd, res.returncode, res.stdout, res.stderr)


class GoogleDriveApiProvider(CloudProvider):
    """Direktes Google-Drive-Backend über die offizielle Google Drive API."""

    key = "gdrive_api"
    label = "Google Drive"
    root_path = "/"

    def __init__(self, credentials_path: str, token_path: str):
        self.credentials_path = os.path.expanduser(credentials_path)
        self.token_path = os.path.expanduser(token_path)

    def configure_paths(self, credentials_path: str, token_path: str) -> None:
        self.credentials_path = os.path.expanduser(credentials_path.strip())
        self.token_path = os.path.expanduser(token_path.strip())

    def _load_credentials(self, interactive: bool = False):
        if not HAS_GDRIVE_API:
            raise RuntimeError(
                "Google-API-Pakete fehlen. Bitte install.sh ausführen oder "
                "google-api-python-client google-auth-httplib2 google-auth-oauthlib installieren."
            )

        creds = None
        if os.path.isfile(self.token_path):
            creds = Credentials.from_authorized_user_file(self.token_path, GDRIVE_SCOPES)

        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            os.makedirs(os.path.dirname(self.token_path), exist_ok=True)
            with open(self.token_path, "w", encoding="utf-8") as f:
                f.write(creds.to_json())

        if not creds or not creds.valid:
            if not interactive:
                raise RuntimeError(
                    f"Nicht authentifiziert. Bitte in den Einstellungen 'credentials.json' prüfen "
                    f"({self.credentials_path}) und 'Mit Google verbinden' klicken."
                )
            if not os.path.isfile(self.credentials_path):
                raise FileNotFoundError(
                    f"credentials.json nicht gefunden unter: {self.credentials_path}"
                )
            flow = InstalledAppFlow.from_client_secrets_file(self.credentials_path, GDRIVE_SCOPES)
            creds = flow.run_local_server(port=0, open_browser=True)
            os.makedirs(os.path.dirname(self.token_path), exist_ok=True)
            with open(self.token_path, "w", encoding="utf-8") as f:
                f.write(creds.to_json())

        return creds

    def authenticate_interactive(self) -> tuple[bool, str]:
        try:
            creds = self._load_credentials(interactive=True)
            service = build("drive", "v3", credentials=creds, cache_discovery=False)
            about = service.about().get(fields="user(emailAddress,displayName)").execute()
            user = about.get("user", {})
            who = user.get("emailAddress") or user.get("displayName") or "Google-Konto"
            return True, f"Verbunden als {who}"
        except Exception as exc:
            return False, str(exc)

    def _build_service(self):
        creds = self._load_credentials(interactive=False)
        return build("drive", "v3", credentials=creds, cache_discovery=False)

    def _resolve_folder_id(self, service, remote_path: str) -> str:
        norm = self.normalize_path(remote_path)
        if norm == "/":
            return "root"

        parent_id = "root"
        for part in [p for p in norm.split("/") if p]:
            q = (
                f"'{parent_id}' in parents and trashed = false "
                f"and mimeType = '{FOLDER_MIME}' "
                f"and name = '{_escape_drive_query_value(part)}'"
            )
            resp = service.files().list(
                q=q,
                spaces="drive",
                fields="files(id, name)",
                pageSize=10,
            ).execute()
            matches = resp.get("files", [])
            if not matches:
                raise FileNotFoundError(f"Ordner '{part}' in '{norm}' nicht gefunden.")
            parent_id = matches[0]["id"]
        return parent_id

    def _find_item_in_folder(self, service, parent_id: str, name: str) -> dict | None:
        q = (
            f"'{parent_id}' in parents and trashed = false "
            f"and name = '{_escape_drive_query_value(name)}'"
        )
        resp = service.files().list(
            q=q,
            spaces="drive",
            fields="files(id, name, mimeType, size, modifiedTime)",
            pageSize=10,
        ).execute()
        files = resp.get("files", [])
        return files[0] if files else None

    def check_connection(self) -> tuple[bool, str, str]:
        desc = f"gdrive_api.about.get(token={self.token_path})"
        try:
            service = self._build_service()
            about = service.about().get(fields="user(emailAddress)").execute()
            email = about.get("user", {}).get("emailAddress") or "verbunden"
            return True, desc, f"Verbunden ({email})"
        except Exception as exc:
            return False, desc, str(exc)

    def list_entries(self, remote_path: str) -> tuple[list[CloudEntry], str, str]:
        target = self.normalize_path(remote_path)
        desc = f"gdrive_api.files.list(path={target})"
        try:
            service = self._build_service()
            folder_id = self._resolve_folder_id(service, target)
            q = f"'{folder_id}' in parents and trashed = false"

            items: list[dict] = []
            page_token = None
            while True:
                resp = service.files().list(
                    q=q,
                    spaces="drive",
                    orderBy="folder,name_natural",
                    fields="nextPageToken, files(id, name, mimeType, size, modifiedTime)",
                    pageSize=200,
                    pageToken=page_token,
                ).execute()
                items.extend(resp.get("files", []))
                page_token = resp.get("nextPageToken")
                if not page_token:
                    break

            entries: list[CloudEntry] = []
            for f in items:
                mime = f.get("mimeType", "")
                is_folder = mime == FOLDER_MIME
                raw_size = f.get("size")
                size_str = "—" if is_folder or raw_size is None else format_human_size(int(raw_size))
                entries.append(
                    CloudEntry(
                        name=f.get("name", ""),
                        changed=_format_iso_date(f.get("modifiedTime")),
                        size=size_str,
                    )
                )
            return entries, desc, ""
        except Exception as exc:
            return [], desc, str(exc)

    def _download_file_obj(self, service, file_meta: dict, local_dir: str) -> str:
        name = file_meta["name"]
        file_id = file_meta["id"]
        mime = file_meta.get("mimeType", "")
        os.makedirs(local_dir, exist_ok=True)

        if mime in GOOGLE_EXPORT_MAP:
            export_mime, ext = GOOGLE_EXPORT_MAP[mime]
            out_name = name if name.lower().endswith(ext) else f"{name}{ext}"
            out_path = os.path.join(local_dir, out_name)
            request = service.files().export_media(fileId=file_id, mimeType=export_mime)
        else:
            out_path = os.path.join(local_dir, name)
            request = service.files().get_media(fileId=file_id)

        buf = io.FileIO(out_path, "wb")
        downloader = MediaIoBaseDownload(buf, request)
        done = False
        while not done:
            _status, done = downloader.next_chunk()
        buf.close()
        return out_path

    def _download_folder_recursive(self, service, folder_id: str, local_target_dir: str) -> None:
        os.makedirs(local_target_dir, exist_ok=True)
        q = f"'{folder_id}' in parents and trashed = false"
        page_token = None
        while True:
            resp = service.files().list(
                q=q,
                spaces="drive",
                fields="nextPageToken, files(id, name, mimeType)",
                pageSize=200,
                pageToken=page_token,
            ).execute()
            for f in resp.get("files", []):
                if f.get("mimeType") == FOLDER_MIME:
                    self._download_folder_recursive(
                        service, f["id"], os.path.join(local_target_dir, f["name"])
                    )
                else:
                    self._download_file_obj(service, f, local_target_dir)
            page_token = resp.get("nextPageToken")
            if not page_token:
                break

    def download(self, remote_path: str, local_dir: str) -> CommandResult:
        norm = self.normalize_path(remote_path)
        desc = ["gdrive_api", "download", norm, local_dir]
        try:
            service = self._build_service()
            parent_path = self.parent_path(norm)
            parent_id = self._resolve_folder_id(service, parent_path)
            item_name = os.path.basename(norm)
            meta = self._find_item_in_folder(service, parent_id, item_name)
            if not meta:
                return CommandResult(desc, 1, "", f"Element '{item_name}' nicht gefunden.")

            if meta.get("mimeType") == FOLDER_MIME:
                self._download_folder_recursive(service, meta["id"], os.path.join(local_dir, meta["name"]))
            else:
                self._download_file_obj(service, meta, local_dir)
            return CommandResult(desc, 0, f"Heruntergeladen nach {local_dir}", "")
        except Exception as exc:
            return CommandResult(desc, 1, "", str(exc))

    def _upload_file(self, service, local_file: str, parent_id: str) -> None:
        name = os.path.basename(local_file)
        existing = self._find_item_in_folder(service, parent_id, name)
        mime_type, _ = mimetypes.guess_type(local_file)
        media = MediaFileUpload(local_file, mimetype=mime_type or "application/octet-stream", resumable=True)

        if existing and existing.get("mimeType") != FOLDER_MIME:
            service.files().update(fileId=existing["id"], media_body=media).execute()
        else:
            metadata = {"name": name, "parents": [parent_id]}
            service.files().create(body=metadata, media_body=media, fields="id").execute()

    def _upload_folder_recursive(self, service, local_folder: str, parent_id: str) -> None:
        folder_name = os.path.basename(os.path.abspath(local_folder))
        existing = self._find_item_in_folder(service, parent_id, folder_name)
        if existing and existing.get("mimeType") == FOLDER_MIME:
            target_folder_id = existing["id"]
        else:
            created = service.files().create(
                body={"name": folder_name, "mimeType": FOLDER_MIME, "parents": [parent_id]},
                fields="id",
            ).execute()
            target_folder_id = created["id"]

        for entry in sorted(os.listdir(local_folder)):
            full = os.path.join(local_folder, entry)
            if os.path.isdir(full):
                self._upload_folder_recursive(service, full, target_folder_id)
            elif os.path.isfile(full):
                self._upload_file(service, full, target_folder_id)

    def upload(self, local_paths: list[str], remote_parent: str, options: dict) -> CommandResult:
        norm_parent = self.normalize_path(remote_parent)
        desc = ["gdrive_api", "upload", *local_paths, norm_parent]
        try:
            service = self._build_service()
            parent_id = self._resolve_folder_id(service, norm_parent)
            for p in local_paths:
                if os.path.isdir(p):
                    self._upload_folder_recursive(service, p, parent_id)
                elif os.path.isfile(p):
                    self._upload_file(service, p, parent_id)
            return CommandResult(desc, 0, "Upload abgeschlossen.", "")
        except Exception as exc:
            return CommandResult(desc, 1, "", str(exc))