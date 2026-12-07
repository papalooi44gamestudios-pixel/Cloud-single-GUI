#!/usr/bin/env python3
import os
import shlex
import shutil
import subprocess
import tempfile
import threading
import webbrowser
from tkinter import filedialog, messagebox, ttk
import customtkinter as ctk

from config import load_config, save_config
from providers import CloudProvider, GoogleDriveApiProvider, ProtonDriveProvider

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

GOOGLE_CREDENTIALS_URL = "https://console.cloud.google.com/apis/credentials"

TEXT_EXTENSIONS = {
    ".txt", ".md", ".rst", ".log", ".csv", ".tsv",
    ".py", ".sh", ".bash", ".c", ".h", ".cpp", ".hpp", ".js", ".ts", ".html", ".css",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".xml", ".sql",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
MAX_TEXT_BYTES = 256 * 1024

BG_APP = "#121417"
BG_SIDEBAR = "#15181e"
BG_SURFACE = "#181b20"
BG_ELEVATED = "#1a1d23"
ROW_ALT = "#1e2229"
BORDER_LINE = "#262b34"
ACCENT = "#6d4aff"
ACCENT_HOVER = "#7c5cff"
SELECTION_BG = "#252934"
TEXT_MUTED = "#8b949e"


class SettingsWindow(ctk.CTkToplevel):
    def __init__(self, parent: "CloudClientApp"):
        super().__init__(parent)
        self.app = parent
        self.title("Einstellungen · Cloud-Verbindungen")
        self.geometry("660x530")
        self.minsize(560, 460)
        self.configure(fg_color=BG_APP)
        self.transient(parent)
        self.grab_set()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            self,
            text="Verbindungen & Einrichtung",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, padx=18, pady=(16, 8), sticky="w")

        card = ctk.CTkFrame(self, fg_color=BG_SURFACE, corner_radius=10)
        card.grid(row=1, column=0, padx=18, pady=(0, 12), sticky="nsew")
        card.grid_columnconfigure(1, weight=1)

        # Zeile 0: Proton Drive
        ctk.CTkLabel(card, text="Proton Drive:", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, padx=(14, 8), pady=(16, 8), sticky="w"
        )
        self.proton_status_var = ctk.StringVar(value="Ungeprüft")
        ctk.CTkLabel(card, textvariable=self.proton_status_var, text_color=TEXT_MUTED, anchor="w").grid(
            row=0, column=1, padx=8, pady=(16, 8), sticky="ew"
        )
        self.setup_proton_btn = ctk.CTkButton(
            card,
            text="Proton einrichten",
            width=180,
            height=30,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            command=self.launch_proton_setup,
        )
        self.setup_proton_btn.grid(row=0, column=2, padx=(8, 14), pady=(16, 8))

        # Zeile 1: Google Drive credentials.json + Seite öffnen
        ctk.CTkLabel(card, text="Google credentials.json:", font=ctk.CTkFont(weight="bold")).grid(
            row=1, column=0, padx=(14, 8), pady=8, sticky="w"
        )
        self.creds_entry = ctk.CTkEntry(
            card, height=30, fg_color=BG_ELEVATED, border_color=BORDER_LINE
        )
        self.creds_entry.grid(row=1, column=1, padx=8, pady=8, sticky="ew")
        self.creds_entry.insert(0, self.app.cfg["gdrive_credentials_path"])

        creds_actions = ctk.CTkFrame(card, fg_color="transparent")
        creds_actions.grid(row=1, column=2, padx=(8, 14), pady=8)

        ctk.CTkButton(
            creds_actions,
            text="Datei wählen",
            width=95,
            height=30,
            fg_color=BG_ELEVATED,
            hover_color="#2a2f38",
            command=self.choose_credentials_file,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            creds_actions,
            text="Seite öffnen",
            width=95,
            height=30,
            fg_color=BG_ELEVATED,
            hover_color="#2a2f38",
            command=self.open_credentials_page,
        ).pack(side="left")

        # Zeile 2: Google Drive API Status + Verbinden-Button
        ctk.CTkLabel(card, text="Google Drive API:", font=ctk.CTkFont(weight="bold")).grid(
            row=2, column=0, padx=(14, 8), pady=8, sticky="w"
        )
        self.gdrive_status_var = ctk.StringVar(value="Ungeprüft")
        ctk.CTkLabel(card, textvariable=self.gdrive_status_var, text_color=TEXT_MUTED, anchor="w").grid(
            row=2, column=1, padx=8, pady=8, sticky="ew"
        )
        self.connect_gdrive_btn = ctk.CTkButton(
            card,
            text="Google API verbinden",
            width=180,
            height=30,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            command=self.connect_google_api,
        )
        self.connect_gdrive_btn.grid(row=2, column=2, padx=(8, 14), pady=8)

        # Zeile 3: Verbindungen prüfen
        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.grid(row=3, column=0, columnspan=3, padx=14, pady=(10, 6), sticky="ew")

        self.check_btn = ctk.CTkButton(
            btn_row,
            text="Verbindungen prüfen",
            height=32,
            fg_color=BG_ELEVATED,
            hover_color="#2a2f38",
            command=self.check_connections,
        )
        self.check_btn.pack(side="left")

        # Zeile 4: Erklärung
        self.guide_box = ctk.CTkTextbox(
            card,
            height=155,
            fg_color=BG_ELEVATED,
            font=ctk.CTkFont(size=11),
            wrap="word",
        )
        self.guide_box.grid(row=4, column=0, columnspan=3, padx=14, pady=(8, 14), sticky="nsew")
        self.guide_box.insert(
            "1.0",
            "Einrichtung:\n"
            "1. Mit „Seite öffnen“ die Google Cloud Credentials-Seite öffnen, Google Drive API aktivieren und einen "
            "OAuth-Client (Desktop-App) als credentials.json herunterladen.\n"
            "2. Mit „Datei wählen“ die credentials.json auswählen und danach „Google API verbinden“ klicken.\n"
            "3. Proton Drive: „Proton einrichten“ öffnet ein Terminal und führt 'proton-drive login' aus.",
        )
        self.guide_box.configure(state="disabled")

        # Unten: Speichern & Schließen
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=2, column=0, padx=18, pady=(0, 16), sticky="ew")

        ctk.CTkButton(
            bottom,
            text="Schließen",
            width=100,
            height=32,
            fg_color=BG_ELEVATED,
            hover_color="#2a2f38",
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            bottom,
            text="Speichern",
            width=110,
            height=32,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            command=self.save_settings,
        ).pack(side="right")

        self.check_connections()

    def open_credentials_page(self):
        opened = False
        try:
            opened = bool(webbrowser.open(GOOGLE_CREDENTIALS_URL, new=2))
        except Exception:
            opened = False

        if not opened and shutil.which("xdg-open"):
            try:
                subprocess.Popen(
                    ["xdg-open", GOOGLE_CREDENTIALS_URL],
                    start_new_session=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                opened = True
            except Exception as exc:
                self.app.log(f"Konnte Browser nicht öffnen: {exc}")

        if opened:
            self.app.log(f"Credentials-Seite geöffnet: {GOOGLE_CREDENTIALS_URL}")
        else:
            messagebox.showinfo(
                "Google Cloud Credentials",
                f"Bitte öffne im Browser:\n{GOOGLE_CREDENTIALS_URL}",
            )

    def choose_credentials_file(self):
        chosen = filedialog.askopenfilename(
            title="Google credentials.json auswählen",
            filetypes=[("JSON-Dateien", "*.json"), ("Alle Dateien", "*.*")],
        )
        if chosen:
            self.creds_entry.delete(0, "end")
            self.creds_entry.insert(0, chosen)
            self._apply_gdrive_paths()

    def _apply_gdrive_paths(self) -> str:
        creds_path = os.path.expanduser(self.creds_entry.get().strip())
        token_path = self.app.cfg["gdrive_token_path"]
        gdrive_prov = self.app.providers.get("Google Drive")
        if isinstance(gdrive_prov, GoogleDriveApiProvider):
            gdrive_prov.configure_paths(creds_path, token_path)
        return creds_path

    def save_settings(self):
        creds_path = self._apply_gdrive_paths()
        self.app.cfg["gdrive_credentials_path"] = creds_path
        save_config(self.app.cfg)
        self.app.log(f"Einstellungen gespeichert (credentials.json: {creds_path}).")
        if self.app.active_provider_name == "Google Drive":
            self.app.refresh_remote()
        self.destroy()

    def check_connections(self):
        self._apply_gdrive_paths()
        self.proton_status_var.set("Prüfe…")
        self.gdrive_status_var.set("Prüfe…")
        self.check_btn.configure(state="disabled")

        def _worker():
            p_prov = self.app.providers["Proton Drive"]
            p_ok, p_cmd, p_msg = p_prov.check_connection()
            self.app.log(f"$ {p_cmd} -> {p_msg}")

            g_prov = self.app.providers["Google Drive"]
            g_ok, g_cmd, g_msg = g_prov.check_connection()
            self.app.log(f"$ {g_cmd} -> {g_msg}")

            def _update():
                if not self.winfo_exists():
                    return
                self.proton_status_var.set(f"OK · {p_msg}" if p_ok else f"Fehler · {p_msg}")
                self.gdrive_status_var.set(f"OK · {g_msg}" if g_ok else f"Nicht verbunden · {g_msg}")
                self.check_btn.configure(state="normal")

            self.after(0, _update)

        threading.Thread(target=_worker, daemon=True).start()

    def connect_google_api(self):
        self._apply_gdrive_paths()
        gdrive_prov = self.app.providers.get("Google Drive")
        if not isinstance(gdrive_prov, GoogleDriveApiProvider):
            return

        self.gdrive_status_var.set("Öffne Browser-Login…")
        self.connect_gdrive_btn.configure(state="disabled")
        self.app.cfg["gdrive_credentials_path"] = gdrive_prov.credentials_path
        save_config(self.app.cfg)

        def _worker():
            ok, msg = gdrive_prov.authenticate_interactive()
            self.app.log(f"Google Drive API Login: {msg}")

            def _update():
                if not self.winfo_exists():
                    return
                self.connect_gdrive_btn.configure(state="normal")
                if ok:
                    self.gdrive_status_var.set(f"OK · {msg}")
                    messagebox.showinfo("Google Drive API", msg)
                    if self.app.active_provider_name == "Google Drive":
                        self.app.refresh_remote()
                else:
                    self.gdrive_status_var.set("Fehler beim Login")
                    messagebox.showerror("Google Drive API", msg)

            self.after(0, _update)

        threading.Thread(target=_worker, daemon=True).start()

    def launch_proton_setup(self):
        script_dir = os.path.dirname(os.path.abspath(__file__))
        setup_script = os.path.join(script_dir, "setup_cloud.sh")
        if os.path.isfile(setup_script):
            os.chmod(setup_script, 0o755)
            inner_cmd = f"{shlex.quote(setup_script)} proton"
        else:
            inner_cmd = (
                "clear; echo '=== Proton Drive Login ==='; "
                "proton-drive login; proton-drive filesystem list /my-files; "
                "read -rp 'Fertig. Enter drücken...'"
            )

        candidates = [
            ("gnome-terminal", ["--", "bash", "-lc", inner_cmd]),
            ("xfce4-terminal", ["--command", f"bash -lc {shlex.quote(inner_cmd)}"]),
            ("konsole", ["-e", "bash", "-lc", inner_cmd]),
            ("tilix", ["-e", f"bash -lc {shlex.quote(inner_cmd)}"]),
            ("alacritty", ["-e", "bash", "-lc", inner_cmd]),
            ("kitty", ["bash", "-lc", inner_cmd]),
            ("xterm", ["-e", "bash", "-lc", inner_cmd]),
            ("x-terminal-emulator", ["-e", "bash", "-lc", inner_cmd]),
        ]

        clean_env = os.environ.copy()
        for var in ("LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH"):
            clean_env.pop(var, None)

        for term_name, args in candidates:
            term_path = shutil.which(term_name)
            if not term_path:
                continue
            try:
                subprocess.Popen([term_path, *args], env=clean_env, start_new_session=True)
                self.app.log(f"Terminal ({term_name}) für Proton Drive gestartet.")
                return
            except Exception as exc:
                self.app.log(f"{term_name} fehlgeschlagen: {exc}")

        messagebox.showinfo("Proton Drive Login", f"Bitte im Terminal ausführen:\n\n{inner_cmd}")


class CloudClientApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.cfg = load_config()
        self.title("Cloud Client")
        self.geometry("1220x700")
        self.minsize(980, 560)
        self.configure(fg_color=BG_APP)

        self.providers: dict[str, CloudProvider] = {
            "Proton Drive": ProtonDriveProvider(),
            "Google Drive": GoogleDriveApiProvider(
                self.cfg["gdrive_credentials_path"],
                self.cfg["gdrive_token_path"],
            ),
        }
        self.active_provider_name = "Proton Drive"
        self.current_path = self.provider.root_path

        self.download_dir = self.cfg["download_dir"]
        self.busy = False
        self.log_visible = False

        self.file_conflict_var = ctk.StringVar(value="create-new-revision")
        self.folder_conflict_var = ctk.StringVar(value="merge")
        self.skip_thumbs_var = ctk.BooleanVar(value=False)

        self.preview_temp_dir = tempfile.mkdtemp(prefix="cloud_preview_")
        self.current_preview_file: str | None = None
        self.source_pil_image = None
        self.current_ctk_image = None
        self.preview_mode: str = "info"

        self._init_tree_style()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.refresh_remote()

    @property
    def provider(self) -> CloudProvider:
        return self.providers[self.active_provider_name]

    def _init_tree_style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "Cloud.Treeview",
            background=BG_ELEVATED,
            foreground="#e6edf3",
            fieldbackground=BG_ELEVATED,
            bordercolor=BORDER_LINE,
            lightcolor=BORDER_LINE,
            darkcolor=BORDER_LINE,
            borderwidth=0,
            rowheight=32,
            font=("Sans", 10),
        )
        style.configure(
            "Cloud.Treeview.Heading",
            background=BG_SURFACE,
            foreground="#cfd6de",
            bordercolor=BORDER_LINE,
            lightcolor=BORDER_LINE,
            darkcolor=BORDER_LINE,
            borderwidth=1,
            relief="flat",
            font=("Sans", 10, "bold"),
        )
        style.map(
            "Cloud.Treeview",
            background=[("selected", "#2e3646")],
            foreground=[("selected", "#ffffff")],
        )
        style.map(
            "Cloud.Treeview.Heading",
            background=[("active", "#232832")],
        )

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(self, width=210, fg_color=BG_SIDEBAR, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(2, weight=1)

        self.new_btn = ctk.CTkButton(
            sidebar,
            text="+ Neu",
            height=38,
            corner_radius=10,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.open_new_upload_dialog,
        )
        self.new_btn.grid(row=0, column=0, padx=14, pady=(16, 14), sticky="ew")

        self.root_nav_btn = ctk.CTkButton(
            sidebar,
            text="Meine Dateien",
            height=36,
            corner_radius=8,
            anchor="w",
            fg_color=SELECTION_BG,
            hover_color="#1f232c",
            text_color="#ffffff",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self.navigate_to(self.provider.root_path),
        )
        self.root_nav_btn.grid(row=1, column=0, padx=10, pady=2, sticky="ew")

        self.settings_btn = ctk.CTkButton(
            sidebar,
            text="Einstellungen",
            height=36,
            corner_radius=8,
            anchor="w",
            fg_color="transparent",
            hover_color="#1f232c",
            text_color="#c5cdd6",
            font=ctk.CTkFont(size=12),
            command=self.open_settings,
        )
        self.settings_btn.grid(row=3, column=0, padx=10, pady=(2, 16), sticky="ew")

        right_area = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        right_area.grid(row=0, column=1, sticky="nsew")
        right_area.grid_columnconfigure(0, weight=1)
        right_area.grid_rowconfigure(1, weight=1)

        top_bar = ctk.CTkFrame(right_area, fg_color=BG_SURFACE, corner_radius=10)
        top_bar.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="ew")
        top_bar.grid_columnconfigure(3, weight=1)

        self.provider_menu = ctk.CTkOptionMenu(
            top_bar,
            values=list(self.providers.keys()),
            width=145,
            height=30,
            fg_color=BG_ELEVATED,
            button_color="#2a2f38",
            button_hover_color="#343a46",
            command=self.on_provider_change,
        )
        self.provider_menu.set(self.active_provider_name)
        self.provider_menu.grid(row=0, column=0, padx=(10, 6), pady=8)

        self.up_btn = ctk.CTkButton(
            top_bar, text="↑", width=34, height=30,
            fg_color=BG_ELEVATED, hover_color="#2a2f38", command=self.go_parent
        )
        self.up_btn.grid(row=0, column=1, padx=(0, 6), pady=8)

        self.refresh_btn = ctk.CTkButton(
            top_bar, text="↻", width=34, height=30,
            fg_color=BG_ELEVATED, hover_color="#2a2f38", command=self.refresh_remote
        )
        self.refresh_btn.grid(row=0, column=2, padx=(0, 8), pady=8)

        self.path_entry = ctk.CTkEntry(
            top_bar, height=30, fg_color=BG_ELEVATED, border_color=BORDER_LINE,
            placeholder_text="/my-files"
        )
        self.path_entry.grid(row=0, column=3, padx=(0, 8), pady=8, sticky="ew")
        self.path_entry.insert(0, self.current_path)
        self.path_entry.bind("<Return>", lambda _e: self.navigate_to(self.path_entry.get().strip()))

        self.download_btn = ctk.CTkButton(
            top_bar, text="Herunterladen", width=114, height=30,
            fg_color=BG_ELEVATED, hover_color="#2a2f38", command=self.start_download
        )
        self.download_btn.grid(row=0, column=4, padx=(0, 6), pady=8)

        self.dl_dir_btn = ctk.CTkButton(
            top_bar, text="Ordner", width=68, height=30,
            fg_color=BG_ELEVATED, hover_color="#2a2f38", command=self.choose_download_dir
        )
        self.dl_dir_btn.grid(row=0, column=5, padx=(0, 10), pady=8)

        workspace = ctk.CTkFrame(right_area, fg_color="transparent")
        workspace.grid(row=1, column=0, padx=16, pady=(0, 8), sticky="nsew")
        workspace.grid_columnconfigure(0, weight=3)
        workspace.grid_columnconfigure(1, weight=2)
        workspace.grid_rowconfigure(0, weight=1)

        list_card = ctk.CTkFrame(workspace, fg_color=BG_SURFACE, corner_radius=10)
        list_card.grid(row=0, column=0, padx=(0, 8), pady=0, sticky="nsew")
        list_card.grid_columnconfigure(0, weight=1)
        list_card.grid_rowconfigure(1, weight=1)

        self.list_title_label = ctk.CTkLabel(
            list_card, text="Cloud-Inhalt", font=ctk.CTkFont(size=13, weight="bold")
        )
        self.list_title_label.grid(row=0, column=0, padx=14, pady=(12, 2), sticky="w")

        ctk.CTkLabel(
            list_card, text="Klick: Vorschau  ·  Doppelklick: Öffnen",
            text_color=TEXT_MUTED, font=ctk.CTkFont(size=11)
        ).grid(row=0, column=0, padx=14, pady=(12, 2), sticky="e")

        tree_frame = ctk.CTkFrame(list_card, fg_color=BG_ELEVATED, corner_radius=8)
        tree_frame.grid(row=1, column=0, padx=12, pady=(8, 12), sticky="nsew")
        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)

        columns = ("name", "changed", "size")
        self.cloud_tree = ttk.Treeview(
            tree_frame,
            columns=columns,
            show="headings",
            selectmode="browse",
            style="Cloud.Treeview",
        )
        self.cloud_tree.heading("name", text="Name", anchor="w")
        self.cloud_tree.heading("changed", text="Geändert", anchor="w")
        self.cloud_tree.heading("size", text="Größe", anchor="w")

        self.cloud_tree.column("name", width=340, minwidth=180, stretch=True, anchor="w")
        self.cloud_tree.column("changed", width=155, minwidth=130, stretch=False, anchor="w")
        self.cloud_tree.column("size", width=95, minwidth=75, stretch=False, anchor="w")

        self.cloud_tree.tag_configure("even", background=BG_ELEVATED)
        self.cloud_tree.tag_configure("odd", background=ROW_ALT)

        self.cloud_tree.grid(row=0, column=0, padx=(4, 0), pady=4, sticky="nsew")

        tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.cloud_tree.yview)
        tree_scroll.grid(row=0, column=1, padx=(0, 4), pady=4, sticky="ns")
        self.cloud_tree.configure(yscrollcommand=tree_scroll.set)

        self.cloud_tree.bind("<<TreeviewSelect>>", self.on_item_select)
        self.cloud_tree.bind("<Double-1>", self.on_item_double_click)

        preview_card = ctk.CTkFrame(workspace, fg_color=BG_SURFACE, corner_radius=10)
        preview_card.grid(row=0, column=1, padx=(8, 0), pady=0, sticky="nsew")
        preview_card.grid_columnconfigure(0, weight=1)
        preview_card.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(preview_card, fg_color="transparent")
        header.grid(row=0, column=0, padx=14, pady=(12, 2), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        self.preview_title_var = ctk.StringVar(value="Vorschau")
        ctk.CTkLabel(
            header, textvariable=self.preview_title_var, font=ctk.CTkFont(size=13, weight="bold")
        ).grid(row=0, column=0, sticky="w")

        self.preview_btn = ctk.CTkButton(
            header, text="Laden", width=72, height=26,
            fg_color=BG_ELEVATED, hover_color="#2a2f38", command=self.load_preview_for_selected
        )
        self.preview_btn.grid(row=0, column=1)

        self.preview_meta_var = ctk.StringVar(value="Keine Datei ausgewählt")
        ctk.CTkLabel(
            preview_card, textvariable=self.preview_meta_var,
            text_color=TEXT_MUTED, font=ctk.CTkFont(size=11), anchor="w"
        ).grid(row=1, column=0, padx=14, pady=(0, 8), sticky="ew")

        self.preview_container = ctk.CTkFrame(preview_card, fg_color=BG_ELEVATED, corner_radius=8)
        self.preview_container.grid(row=2, column=0, padx=12, pady=(0, 10), sticky="nsew")
        self.preview_container.grid_columnconfigure(0, weight=1)
        self.preview_container.grid_rowconfigure(0, weight=1)
        self.preview_container.bind("<Configure>", self._on_preview_resize)

        self.preview_text = ctk.CTkTextbox(
            self.preview_container, fg_color="transparent", font=("Monospace", 10), state="disabled"
        )
        self.preview_image_label = ctk.CTkLabel(self.preview_container, text="")
        self.preview_info_label = ctk.CTkLabel(
            self.preview_container, text="", text_color=TEXT_MUTED, justify="center"
        )

        self.open_ext_btn = ctk.CTkButton(
            preview_card, text="Extern öffnen", height=30,
            fg_color=BG_ELEVATED, hover_color="#2a2f38",
            command=self.open_preview_externally, state="disabled"
        )
        self.open_ext_btn.grid(row=3, column=0, padx=12, pady=(0, 12), sticky="ew")

        self._show_preview_info("Wähle links eine Datei aus.")

        footer = ctk.CTkFrame(right_area, fg_color=BG_SURFACE, corner_radius=10)
        footer.grid(row=2, column=0, padx=16, pady=(0, 16), sticky="ew")
        footer.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(footer, fg_color="transparent")
        bar.grid(row=0, column=0, padx=12, pady=6, sticky="ew")
        bar.grid_columnconfigure(0, weight=1)

        self.status_var = ctk.StringVar(value="Bereit")
        ctk.CTkLabel(bar, textvariable=self.status_var, text_color=TEXT_MUTED, font=ctk.CTkFont(size=12)).grid(
            row=0, column=0, sticky="w"
        )

        self.toggle_log_btn = ctk.CTkButton(
            bar, text="Protokoll", width=84, height=24,
            fg_color="transparent", hover_color=BG_ELEVATED, text_color=TEXT_MUTED,
            command=self.toggle_log
        )
        self.toggle_log_btn.grid(row=0, column=1)

        self.log_box = ctk.CTkTextbox(
            footer, height=110, fg_color=BG_ELEVATED, font=("Monospace", 10), state="disabled"
        )

    def open_settings(self):
        if self.busy:
            return
        SettingsWindow(self)

    def on_provider_change(self, selected_name: str):
        if selected_name not in self.providers or self.busy:
            self.provider_menu.set(self.active_provider_name)
            return
        self.active_provider_name = selected_name
        self.current_path = self.provider.root_path
        self.log(f"Dienst gewechselt: {self.provider.label}")
        self.refresh_remote()

    def open_new_upload_dialog(self):
        if self.busy:
            return
        choice = messagebox.askyesnocancel(
            "+ Neu · Upload",
            f"Dienst: {self.provider.label}\nZiel: {self.current_path}\n\n"
            "„Ja“ = Dateien hochladen\n"
            "„Nein“ = Ordner hochladen\n"
            "„Abbrechen“ = Schließen",
        )
        if choice is None:
            return
        if choice:
            paths = filedialog.askopenfilenames(title="Dateien hochladen")
            if paths:
                self.start_upload(list(paths))
        else:
            folder = filedialog.askdirectory(title="Ordner hochladen")
            if folder:
                self.start_upload([folder])

    def toggle_log(self):
        self.log_visible = not self.log_visible
        if self.log_visible:
            self.log_box.grid(row=1, column=0, padx=12, pady=(0, 10), sticky="ew")
            self.toggle_log_btn.configure(text="Ausblenden")
        else:
            self.log_box.grid_forget()
            self.toggle_log_btn.configure(text="Protokoll")

    def _clear_preview_widgets(self):
        for w in (self.preview_text, self.preview_image_label, self.preview_info_label):
            w.grid_forget()
        self.current_preview_file = None
        self.source_pil_image = None
        self.current_ctk_image = None
        self.preview_mode = "info"
        self.open_ext_btn.configure(state="disabled")

    def _show_preview_info(self, text: str):
        self._clear_preview_widgets()
        self.preview_mode = "info"
        self.preview_info_label.configure(text=text)
        self.preview_info_label.grid(row=0, column=0, padx=16, pady=16, sticky="nsew")

    def _show_preview_text(self, content: str, truncated: bool = False):
        self._clear_preview_widgets()
        self.preview_mode = "text"
        if truncated:
            content += "\n\n--- Vorschau auf die ersten 256 KB begrenzt ---"
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("1.0", content)
        self.preview_text.configure(state="disabled")
        self.preview_text.grid(row=0, column=0, padx=6, pady=6, sticky="nsew")
        self.open_ext_btn.configure(state="normal")

    def _render_scaled_image(self):
        if self.source_pil_image is None or not HAS_PIL:
            return
        avail_w = max(120, self.preview_container.winfo_width() - 24)
        avail_h = max(120, self.preview_container.winfo_height() - 24)
        orig_w, orig_h = self.source_pil_image.size
        scale = min(avail_w / orig_w, avail_h / orig_h, 1.0)
        target_w = max(1, int(orig_w * scale))
        target_h = max(1, int(orig_h * scale))

        self.current_ctk_image = ctk.CTkImage(
            light_image=self.source_pil_image,
            dark_image=self.source_pil_image,
            size=(target_w, target_h),
        )
        self.preview_image_label.configure(image=self.current_ctk_image, text="", compound="none")

    def _on_preview_resize(self, _event):
        if self.preview_mode == "image" and self.source_pil_image is not None:
            self._render_scaled_image()

    def _show_preview_image(self, local_path: str):
        if not HAS_PIL:
            self._show_preview_info("Pillow ist nicht installiert (.venv/bin/pip install pillow).")
            self.open_ext_btn.configure(state="normal")
            return
        self._clear_preview_widgets()
        self.preview_mode = "image"
        with Image.open(local_path) as img:
            rgba_img = img.convert("RGBA")
            width, height = rgba_img.size
        self.source_pil_image = rgba_img
        self.preview_image_label.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        self.update_idletasks()
        self._render_scaled_image()
        self.preview_meta_var.set(f"{os.path.basename(local_path)} · {width}×{height} px")
        self.open_ext_btn.configure(state="normal")

    def log(self, message: str):
        def _append():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", message.rstrip() + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.after(0, _append)

    def set_busy(self, busy: bool, status_text: str = ""):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for btn in (
            self.new_btn, self.root_nav_btn, self.settings_btn,
            self.up_btn, self.refresh_btn, self.download_btn,
            self.dl_dir_btn, self.preview_btn,
        ):
            btn.configure(state=state)
        self.provider_menu.configure(state=state)
        if status_text:
            self.after(0, lambda: self.status_var.set(status_text))

    def _clear_tree(self):
        for iid in self.cloud_tree.get_children():
            self.cloud_tree.delete(iid)

    def refresh_remote(self):
        if self.busy:
            return
        active_prov = self.provider
        target_path = active_prov.normalize_path(self.current_path)
        self.current_path = target_path
        self.set_busy(True, f"{active_prov.label}: Lade {target_path}…")

        def _worker():
            entries, cmd_str, err_msg = active_prov.list_entries(target_path)
            self.log(f"$ {cmd_str}")
            if err_msg:
                self.log(f"FEHLER: {err_msg}")
                self.after(0, self._clear_tree)
                self.after(0, lambda: self._show_preview_info(f"Konnte Inhalt nicht laden:\n{err_msg}"))
                self.set_busy(False, f"{active_prov.label} · Fehler")
                return

            def _update_tree():
                self.list_title_label.configure(text=f"Cloud-Inhalt · {active_prov.label}")
                self.path_entry.delete(0, "end")
                self.path_entry.insert(0, target_path)
                self._clear_tree()
                self._show_preview_info("Wähle links eine Datei aus.")
                if not entries:
                    self.cloud_tree.insert("", "end", values=("(Leer)", "", ""), tags=("even",))
                else:
                    for idx, e in enumerate(entries):
                        tag = "even" if idx % 2 == 0 else "odd"
                        self.cloud_tree.insert("", "end", values=(e.name, e.changed, e.size), tags=(tag,))

            self.after(0, _update_tree)
            self.set_busy(False, f"{active_prov.label}: {target_path} · {len(entries)} Einträge")

        threading.Thread(target=_worker, daemon=True).start()

    def navigate_to(self, new_path: str):
        self.current_path = self.provider.normalize_path(new_path)
        self.refresh_remote()

    def go_parent(self):
        self.current_path = self.provider.parent_path(self.current_path)
        self.refresh_remote()

    def _get_selected_cloud_item(self) -> str | None:
        sel = self.cloud_tree.selection()
        if not sel:
            return None
        vals = self.cloud_tree.item(sel[0], "values")
        if not vals:
            return None
        name = str(vals[0]).strip()
        if not name or name.startswith("("):
            return None
        return name

    def on_item_select(self, _event):
        item = self._get_selected_cloud_item()
        if not item:
            return
        ext = os.path.splitext(item)[1].lower()
        if ext in IMAGE_EXTENSIONS:
            self.preview_title_var.set(item)
            self._show_preview_info("Lade Bildvorschau…")
            self.load_preview_for_selected()
        elif ext in TEXT_EXTENSIONS:
            self.preview_title_var.set(item)
            self._show_preview_info("Lade Textvorschau…")
            self.load_preview_for_selected()
        else:
            self.preview_title_var.set(item)
            self.preview_meta_var.set(f"Typ: {ext or 'Ordner / unbekannt'}")
            self._show_preview_info("Direkte Vorschau nicht aktiv.\nMit „Laden“ temporär abrufen.")

    def load_preview_for_selected(self):
        if self.busy:
            return
        item = self._get_selected_cloud_item()
        if not item:
            messagebox.showwarning("Hinweis", "Bitte zuerst eine Datei auswählen.")
            return

        active_prov = self.provider
        remote_item_path = f"{self.current_path.rstrip('/')}/{item}"
        item_temp_dir = tempfile.mkdtemp(prefix="item_", dir=self.preview_temp_dir)
        self.set_busy(True, f"Lade Vorschau für {item}…")

        def _worker():
            res = active_prov.download(remote_item_path, item_temp_dir)
            self.log(f"$ {' '.join(res.args)}")
            if res.returncode != 0:
                err_msg = res.stderr.strip() or res.stdout.strip() or "Vorschau fehlgeschlagen"
                self.log(f"FEHLER: {err_msg}")
                self.after(0, lambda: self._show_preview_info(err_msg))
                self.set_busy(False, "Vorschau fehlgeschlagen")
                return

            candidate_path = os.path.join(item_temp_dir, item)
            if not os.path.exists(candidate_path):
                for root, _dirs, files in os.walk(item_temp_dir):
                    if files:
                        candidate_path = os.path.join(root, files[0])
                        break

            if not os.path.isfile(candidate_path):
                self.after(0, lambda: self._show_preview_info("Kein einzelnes Dateiobjekt."))
                self.set_busy(False, "Bereit")
                return

            size_bytes = os.path.getsize(candidate_path)
            size_kb = size_bytes / 1024
            ext = os.path.splitext(candidate_path)[1].lower()

            def _render():
                self.current_preview_file = candidate_path
                self.preview_title_var.set(os.path.basename(candidate_path))
                self.preview_meta_var.set(f"{size_kb:.1f} KB · {ext or 'ohne Endung'}")

                if ext in IMAGE_EXTENSIONS:
                    try:
                        self._show_preview_image(candidate_path)
                    except Exception as exc:
                        self.log(f"BILDVORSCHAU-FEHLER: {exc}")
                        self._show_preview_info(f"Bildvorschau fehlgeschlagen:\n{exc}")
                        self.open_ext_btn.configure(state="normal")
                    return

                if ext in TEXT_EXTENSIONS or size_bytes <= MAX_TEXT_BYTES:
                    try:
                        with open(candidate_path, "rb") as f:
                            raw = f.read(MAX_TEXT_BYTES + 1)
                        if b"\x00" in raw[:4096]:
                            self._show_preview_info("Binärdatei – nutze „Extern öffnen“.")
                            self.open_ext_btn.configure(state="normal")
                            return
                        truncated = len(raw) > MAX_TEXT_BYTES
                        text = raw[:MAX_TEXT_BYTES].decode("utf-8", errors="replace")
                        self._show_preview_text(text, truncated=truncated)
                        return
                    except Exception as exc:
                        self._show_preview_info(str(exc))
                        self.open_ext_btn.configure(state="normal")
                        return

                self._show_preview_info(f"{os.path.basename(candidate_path)} ({size_kb:.1f} KB)")
                self.open_ext_btn.configure(state="normal")

            self.after(0, _render)
            self.set_busy(False, f"Vorschau: {item}")

        threading.Thread(target=_worker, daemon=True).start()

    def open_preview_externally(self):
        if not self.current_preview_file or not os.path.exists(self.current_preview_file):
            return
        subprocess.Popen(
            ["xdg-open", self.current_preview_file],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def on_item_double_click(self, _event):
        item = self._get_selected_cloud_item()
        if not item:
            return
        self.navigate_to(f"{self.current_path.rstrip('/')}/{item}")

    def start_upload(self, paths_to_upload: list[str]):
        if self.busy or not paths_to_upload:
            return

        active_prov = self.provider
        remote_parent = self.current_path
        options = {
            "file_conflict": self.file_conflict_var.get(),
            "folder_conflict": self.folder_conflict_var.get(),
            "skip_thumbnails": self.skip_thumbs_var.get(),
        }

        self.set_busy(True, f"{active_prov.label}: Lade hoch nach {remote_parent}…")

        def _worker():
            res = active_prov.upload(paths_to_upload, remote_parent, options)
            if res.stdout.strip():
                self.log(res.stdout.strip())
            if res.returncode != 0:
                err_msg = res.stderr.strip() or "Upload fehlgeschlagen"
                self.log(f"FEHLER: {err_msg}")
                self.set_busy(False, "Upload fehlgeschlagen")
                return

            self.log("Upload abgeschlossen.")
            self.set_busy(False, "Upload abgeschlossen")
            self.refresh_remote()

        threading.Thread(target=_worker, daemon=True).start()

    def choose_download_dir(self):
        chosen = filedialog.askdirectory(initialdir=self.download_dir, title="Download-Ordner wählen")
        if chosen:
            self.download_dir = chosen
            self.cfg["download_dir"] = chosen
            save_config(self.cfg)
            self.log(f"Download-Ziel: {self.download_dir}")
            self.status_var.set(f"Download-Ziel: {self.download_dir}")

    def start_download(self):
        if self.busy:
            return
        item = self._get_selected_cloud_item()
        if not item:
            messagebox.showwarning("Hinweis", "Bitte zuerst ein Element aus der Cloud auswählen.")
            return

        active_prov = self.provider
        target_local = self.download_dir
        os.makedirs(target_local, exist_ok=True)
        remote_item_path = f"{self.current_path.rstrip('/')}/{item}"

        self.set_busy(True, f"{active_prov.label}: Lade {item} herunter…")

        def _worker():
            res = active_prov.download(remote_item_path, target_local)
            if res.stdout.strip():
                self.log(res.stdout.strip())
            if res.returncode != 0:
                err_msg = res.stderr.strip() or res.stdout.strip() or "Download fehlgeschlagen"
                self.log(f"FEHLER: {err_msg}")
                self.set_busy(False, "Download fehlgeschlagen")
                return

            self.log(f"Gespeichert in: {target_local}")
            self.set_busy(False, f"Heruntergeladen: {item}")

        threading.Thread(target=_worker, daemon=True).start()

    def on_close(self):
        try:
            if os.path.isdir(self.preview_temp_dir):
                shutil.rmtree(self.preview_temp_dir, ignore_errors=True)
        finally:
            self.destroy()


if __name__ == "__main__":
    app = CloudClientApp()
    app.mainloop()