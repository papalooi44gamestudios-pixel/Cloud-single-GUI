#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import tempfile
import threading
from tkinter import filedialog, messagebox, ttk
import customtkinter as ctk

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

TEXT_EXTENSIONS = {
    ".txt", ".md", ".rst", ".log", ".csv", ".tsv",
    ".py", ".sh", ".bash", ".c", ".h", ".cpp", ".hpp", ".js", ".ts", ".html", ".css",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".xml", ".sql",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
MAX_TEXT_BYTES = 256 * 1024

BG_APP = "#121417"
BG_SURFACE = "#181b20"
BG_ELEVATED = "#1a1d23"
ROW_ALT = "#1e2229"
BORDER_LINE = "#262b34"
ACCENT = "#2b4c7e"
ACCENT_HOVER = "#355d99"
TEXT_MUTED = "#8b949e"

MONTHS_DE = {
    "jan": "Jan.", "feb": "Feb.", "mar": "März", "apr": "Apr.",
    "may": "Mai", "jun": "Juni", "jul": "Juli", "aug": "Aug.",
    "sep": "Sept.", "oct": "Okt.", "nov": "Nov.", "dec": "Dez.",
}

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
CLI_ROW_RE = re.compile(
    r"(?P<user>\S+@\S+)\s+"
    r"(?P<mon>[A-Za-z]{3})\s+(?P<day>\d{1,2})\s+(?P<year>\d{4})\s+"
    r"(?P<time>\d{1,2}:\d{2})\s+"
    r"(?P<size>-(?:\s+[A-Za-z]+)?|\d+(?:\.\d+)?\s+[A-Za-z]+)\s+"
    r"(?P<name>.+?)\s*$"
)


def format_changed_date(mon: str, day: str, year: str, time_str: str) -> str:
    mon_de = MONTHS_DE.get(mon.lower(), mon)
    return f"{int(day)}. {mon_de} {year}, {time_str}"


class ProtonDriveClient(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Proton Drive")
        self.geometry("1160x680")
        self.minsize(920, 540)
        self.configure(fg_color=BG_APP)

        self.current_path = "/my-files"
        self.download_dir = os.path.expanduser("~/Downloads")
        self.selected_upload_paths: list[str] = []
        self.busy = False
        self.log_visible = False

        self.preview_temp_dir = tempfile.mkdtemp(prefix="proton_preview_")
        self.current_preview_file: str | None = None
        self.source_pil_image = None
        self.current_ctk_image = None
        self.preview_mode: str = "info"  # "info", "text", "image"

        self._init_tree_style()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.refresh_remote()

    def _init_tree_style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "Proton.Treeview",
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
            "Proton.Treeview.Heading",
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
            "Proton.Treeview",
            background=[("selected", ACCENT)],
            foreground=[("selected", "#ffffff")],
        )
        style.map(
            "Proton.Treeview.Heading",
            background=[("active", "#232832")],
        )

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # 1. Kopfzeile: Pfad-Navigation
        nav_bar = ctk.CTkFrame(self, fg_color=BG_SURFACE, corner_radius=10)
        nav_bar.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="ew")
        nav_bar.grid_columnconfigure(2, weight=1)

        self.up_btn = ctk.CTkButton(
            nav_bar, text="↑", width=38, height=32,
            fg_color=BG_ELEVATED, hover_color="#2a2f38", command=self.go_parent
        )
        self.up_btn.grid(row=0, column=0, padx=(10, 6), pady=10)

        self.refresh_btn = ctk.CTkButton(
            nav_bar, text="↻", width=38, height=32,
            fg_color=BG_ELEVATED, hover_color="#2a2f38", command=self.refresh_remote
        )
        self.refresh_btn.grid(row=0, column=1, padx=(0, 8), pady=10)

        self.path_entry = ctk.CTkEntry(
            nav_bar, height=32, fg_color=BG_ELEVATED, border_color=BORDER_LINE,
            placeholder_text="/my-files"
        )
        self.path_entry.grid(row=0, column=2, padx=(0, 8), pady=10, sticky="ew")
        self.path_entry.insert(0, self.current_path)
        self.path_entry.bind("<Return>", lambda _e: self.navigate_to(self.path_entry.get().strip()))

        self.go_btn = ctk.CTkButton(
            nav_bar, text="Wechseln", width=90, height=32,
            fg_color=BG_ELEVATED, hover_color="#2a2f38",
            command=lambda: self.navigate_to(self.path_entry.get().strip())
        )
        self.go_btn.grid(row=0, column=3, padx=(0, 10), pady=10)

        # 2. Kompakte Transfer-Leiste (Upload & Download)
        transfer_bar = ctk.CTkFrame(self, fg_color=BG_SURFACE, corner_radius=10)
        transfer_bar.grid(row=1, column=0, padx=16, pady=(0, 8), sticky="ew")
        transfer_bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(transfer_bar, text="Upload", text_color=TEXT_MUTED, width=68, anchor="w").grid(
            row=0, column=0, padx=(12, 6), pady=(10, 4), sticky="w"
        )

        self.upload_display = ctk.CTkEntry(
            transfer_bar, height=30, fg_color=BG_ELEVATED, border_color=BORDER_LINE,
            placeholder_text="Dateien oder Ordner für aktuellen Cloud-Pfad wählen…",
            state="readonly"
        )
        self.upload_display.grid(row=0, column=1, padx=(0, 6), pady=(10, 4), sticky="ew")

        ctk.CTkButton(
            transfer_bar, text="Dateien", width=78, height=30,
            fg_color=BG_ELEVATED, hover_color="#2a2f38", command=self.choose_upload_files
        ).grid(row=0, column=2, padx=(0, 6), pady=(10, 4))

        ctk.CTkButton(
            transfer_bar, text="Ordner", width=78, height=30,
            fg_color=BG_ELEVATED, hover_color="#2a2f38", command=self.choose_upload_folder
        ).grid(row=0, column=3, padx=(0, 6), pady=(10, 4))

        self.upload_btn = ctk.CTkButton(
            transfer_bar, text="Hochladen", width=100, height=30,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, command=self.start_upload
        )
        self.upload_btn.grid(row=0, column=4, padx=(0, 12), pady=(10, 4))

        sub_row = ctk.CTkFrame(transfer_bar, fg_color="transparent")
        sub_row.grid(row=1, column=0, columnspan=5, padx=12, pady=(2, 10), sticky="ew")
        sub_row.grid_columnconfigure(6, weight=1)

        ctk.CTkLabel(sub_row, text="Datei:", text_color=TEXT_MUTED).grid(row=0, column=0, padx=(0, 4))
        self.file_conflict_var = ctk.StringVar(value="create-new-revision")
        ctk.CTkOptionMenu(
            sub_row, values=["create-new-revision", "replace", "rename", "skip"],
            variable=self.file_conflict_var, width=155, height=28,
            fg_color=BG_ELEVATED, button_color="#2a2f38", button_hover_color="#343a46"
        ).grid(row=0, column=1, padx=(0, 10))

        ctk.CTkLabel(sub_row, text="Ordner:", text_color=TEXT_MUTED).grid(row=0, column=2, padx=(0, 4))
        self.folder_conflict_var = ctk.StringVar(value="merge")
        ctk.CTkOptionMenu(
            sub_row, values=["merge", "replace", "rename", "skip"],
            variable=self.folder_conflict_var, width=105, height=28,
            fg_color=BG_ELEVATED, button_color="#2a2f38", button_hover_color="#343a46"
        ).grid(row=0, column=3, padx=(0, 10))

        self.skip_thumbs_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            sub_row, text="Ohne Thumbnails", variable=self.skip_thumbs_var,
            checkbox_width=18, checkbox_height=18, border_width=2
        ).grid(row=0, column=4, padx=(0, 16))

        ctk.CTkLabel(sub_row, text="Download nach:", text_color=TEXT_MUTED).grid(row=0, column=5, padx=(0, 6))
        self.dl_dir_entry = ctk.CTkEntry(
            sub_row, height=28, fg_color=BG_ELEVATED, border_color=BORDER_LINE
        )
        self.dl_dir_entry.grid(row=0, column=6, padx=(0, 6), sticky="ew")
        self.dl_dir_entry.insert(0, self.download_dir)

        ctk.CTkButton(
            sub_row, text="Ziel", width=56, height=28,
            fg_color=BG_ELEVATED, hover_color="#2a2f38", command=self.choose_download_dir
        ).grid(row=0, column=7, padx=(0, 6))

        self.download_btn = ctk.CTkButton(
            sub_row, text="Herunterladen", width=112, height=28,
            fg_color=BG_ELEVATED, hover_color="#2a2f38", command=self.start_download
        )
        self.download_btn.grid(row=0, column=8)

        # 3. Hauptbereich: Cloud-Tabelle & Vorschau
        workspace = ctk.CTkFrame(self, fg_color="transparent")
        workspace.grid(row=2, column=0, padx=16, pady=(0, 8), sticky="nsew")
        workspace.grid_columnconfigure(0, weight=3)
        workspace.grid_columnconfigure(1, weight=2)
        workspace.grid_rowconfigure(0, weight=1)

        list_card = ctk.CTkFrame(workspace, fg_color=BG_SURFACE, corner_radius=10)
        list_card.grid(row=0, column=0, padx=(0, 8), pady=0, sticky="nsew")
        list_card.grid_columnconfigure(0, weight=1)
        list_card.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            list_card, text="Cloud-Inhalt", font=ctk.CTkFont(size=13, weight="bold")
        ).grid(row=0, column=0, padx=14, pady=(12, 2), sticky="w")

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
            style="Proton.Treeview",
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

        # Vorschau-Bereich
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

        # 4. Fußzeile + optionales Log
        footer = ctk.CTkFrame(self, fg_color=BG_SURFACE, corner_radius=10)
        footer.grid(row=3, column=0, padx=16, pady=(0, 16), sticky="ew")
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
        for btn in (self.up_btn, self.refresh_btn, self.go_btn, self.upload_btn, self.download_btn, self.preview_btn):
            btn.configure(state=state)
        if status_text:
            self.after(0, lambda: self.status_var.set(status_text))

    def _run_cli(self, args: list[str]):
        cmd = ["proton-drive"] + args
        self.log(f"$ {' '.join(cmd)}")
        return subprocess.run(cmd, capture_output=True, text=True)

    def _parse_rows(self, raw_output: str) -> list[tuple[str, str, str]]:
        rows: list[tuple[str, str, str]] = []
        for raw_line in raw_output.splitlines():
            line = ANSI_RE.sub("", raw_line).strip()
            if not line or line.lower().startswith(("name", "type", "---", "===")):
                continue

            match = CLI_ROW_RE.search(line)
            if match:
                changed = format_changed_date(
                    match.group("mon"),
                    match.group("day"),
                    match.group("year"),
                    match.group("time"),
                )
                size_str = match.group("size").strip()
                if size_str == "-":
                    size_str = "—"
                rows.append((match.group("name").strip(), changed, size_str))
            else:
                rows.append((line, "", ""))
        return rows

    def _clear_tree(self):
        for iid in self.cloud_tree.get_children():
            self.cloud_tree.delete(iid)

    def refresh_remote(self):
        if self.busy:
            return
        target_path = self.current_path
        self.set_busy(True, f"Lade {target_path}…")

        def _worker():
            res = self._run_cli(["filesystem", "list", target_path])
            if res.returncode != 0:
                err_msg = res.stderr.strip() or res.stdout.strip() or "Unbekannter Fehler"
                self.log(f"FEHLER: {err_msg}")
                self.after(0, self._clear_tree)
                self.after(0, lambda: self._show_preview_info("Inhalt konnte nicht geladen werden."))
                self.set_busy(False, "Fehler beim Laden")
                return

            rows = self._parse_rows(res.stdout)

            def _update_tree():
                self.path_entry.delete(0, "end")
                self.path_entry.insert(0, target_path)
                self._clear_tree()
                self._show_preview_info("Wähle links eine Datei aus.")
                if not rows:
                    self.cloud_tree.insert("", "end", values=("(Leer)", "", ""), tags=("even",))
                    if res.stdout.strip():
                        self.log(res.stdout.strip())
                else:
                    for idx, row in enumerate(rows):
                        tag = "even" if idx % 2 == 0 else "odd"
                        self.cloud_tree.insert("", "end", values=row, tags=(tag,))

            self.after(0, _update_tree)
            self.set_busy(False, f"{target_path} · {len(rows)} Einträge")

        threading.Thread(target=_worker, daemon=True).start()

    def navigate_to(self, new_path: str):
        new_path = new_path.strip() or "/my-files"
        if not new_path.startswith("/"):
            new_path = "/" + new_path
        self.current_path = new_path.rstrip("/") or "/"
        self.refresh_remote()

    def go_parent(self):
        if self.current_path in ("/", "/my-files"):
            return
        parent = os.path.dirname(self.current_path)
        self.navigate_to(parent if parent else "/my-files")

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

        remote_item_path = f"{self.current_path.rstrip('/')}/{item}"
        item_temp_dir = tempfile.mkdtemp(prefix="item_", dir=self.preview_temp_dir)
        self.set_busy(True, f"Lade Vorschau für {item}…")

        def _worker():
            res = self._run_cli(["filesystem", "download", remote_item_path, item_temp_dir])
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

    def choose_upload_files(self):
        paths = filedialog.askopenfilenames(title="Dateien auswählen")
        if paths:
            self.selected_upload_paths = list(paths)
            self._refresh_upload_display()

    def choose_upload_folder(self):
        folder = filedialog.askdirectory(title="Ordner auswählen")
        if folder:
            self.selected_upload_paths = [folder]
            self._refresh_upload_display()

    def _refresh_upload_display(self):
        self.upload_display.configure(state="normal")
        self.upload_display.delete(0, "end")
        if len(self.selected_upload_paths) == 1:
            self.upload_display.insert(0, self.selected_upload_paths[0])
        elif len(self.selected_upload_paths) > 1:
            self.upload_display.insert(0, f"{len(self.selected_upload_paths)} Elemente ausgewählt")
        self.upload_display.configure(state="readonly")

    def start_upload(self):
        if self.busy:
            return
        if not self.selected_upload_paths:
            messagebox.showwarning("Hinweis", "Bitte zuerst Dateien oder einen Ordner wählen.")
            return

        paths_to_upload = list(self.selected_upload_paths)
        remote_parent = self.current_path
        file_conflict = self.file_conflict_var.get()
        folder_conflict = self.folder_conflict_var.get()
        skip_thumbs = self.skip_thumbs_var.get()

        self.set_busy(True, f"Lade hoch nach {remote_parent}…")

        def _worker():
            args = ["filesystem", "upload", "-f", file_conflict, "-d", folder_conflict]
            if skip_thumbs:
                args.append("-t")
            args.extend(paths_to_upload)
            args.append(remote_parent)

            res = self._run_cli(args)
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
            self.dl_dir_entry.delete(0, "end")
            self.dl_dir_entry.insert(0, chosen)

    def start_download(self):
        if self.busy:
            return
        item = self._get_selected_cloud_item()
        if not item:
            messagebox.showwarning("Hinweis", "Bitte zuerst ein Element aus der Cloud auswählen.")
            return

        target_local = self.dl_dir_entry.get().strip() or self.download_dir
        os.makedirs(target_local, exist_ok=True)
        remote_item_path = f"{self.current_path.rstrip('/')}/{item}"

        self.set_busy(True, f"Lade {item} herunter…")

        def _worker():
            res = self._run_cli(["filesystem", "download", remote_item_path, target_local])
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
    app = ProtonDriveClient()
    app.mainloop()
