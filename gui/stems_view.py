"""
ConductorSBN – YT → Stems View

Three-tab layout:
  [Download]  — single URL or local file → stem separation
  [Batch]     — textarea of URLs, processed in sequence
  [Models]    — pre-download Demucs model weights (important for packaged .exe)

Processing runs on a background thread; all GUI updates use root.after().
stdout is redirected to a queue so every print() from yt_to_stems.py appears
in the log box in real time.
"""

import io
import os
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from core.model_manager import DEMUCS_MODELS, is_model_cached, download_model
from core.dependency_manager import (
    STEMS_DEPS, FFMPEG_DEP,
    check_stems_deps, get_missing_stems_deps,
    install_packages, ensure_static_ffmpeg,
)
from gui.theme_manager import get_theme_manager


# ── Constants ─────────────────────────────────────────────────────────────────

_MODEL_CHOICES = ["auto", "htdemucs", "htdemucs_ft", "htdemucs_6s", "mdx_extra_q"]
_DEVICE_CHOICES = ["auto", "cpu", "cuda"]

_RATE_LIMIT_KEYWORDS = ("429", "Too Many Requests", "rate limit", "HTTP Error 429")
_UNAVAIL_KEYWORDS    = ("Video unavailable", "This video is not available",
                        "Private video", "has been removed")


# ── QueueWriter — redirect print() to a queue ────────────────────────────────

class _QueueWriter(io.TextIOBase):
    """Captures all writes and enqueues them as ('log', text) tuples."""

    def __init__(self, q: queue.Queue):
        self._q = q
        self._buf = ""

    def write(self, text: str) -> int:
        self._buf += text
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            stripped = line.rstrip()
            if stripped:
                self._q.put(("log", stripped))
        return len(text)

    def flush(self):
        if self._buf.strip():
            self._q.put(("log", self._buf.rstrip()))
            self._buf = ""

    def isatty(self):
        return False


# ── Main view class ───────────────────────────────────────────────────────────

class StemsView(ctk.CTkFrame):
    """YT → Stems download-and-separate view."""

    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")
        self._tm = get_theme_manager()

        # ── Shared settings vars (used by both Download and Batch tabs) ───
        self._model_var      = tk.StringVar(value="htdemucs_ft")
        self._device_var     = tk.StringVar(value="auto")
        self._output_var     = tk.StringVar(value="")
        self._scene_json_var = tk.BooleanVar(value=True)
        self._keep_orig_var  = tk.BooleanVar(value=False)
        self._verbose_var    = tk.BooleanVar(value=False)
        self._no_prune_var   = tk.BooleanVar(value=False)
        self._silence_var    = tk.DoubleVar(value=-40.0)
        self._gp_thresh_var  = tk.DoubleVar(value=0.25)

        # ── Worker state ──────────────────────────────────────────────────
        self._worker: threading.Thread | None = None
        self._cancel_event = threading.Event()
        self._log_queue: queue.Queue = queue.Queue()
        self._poll_job = None

        # ── Model-manager download threads (one per model) ────────────────
        self._model_threads: dict[str, threading.Thread] = {}
        self._model_log_queue: queue.Queue = queue.Queue()
        self._model_poll_job = None

        # ── Dep-installer state ───────────────────────────────────────────
        self._install_thread: threading.Thread | None = None
        self._install_poll_job = None
        self._install_log_box: ctk.CTkTextbox | None = None
        self._deps_ok: bool = False  # set True once all deps confirmed present

        # ── Build UI ──────────────────────────────────────────────────────
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)  # row 0=header, 1=dep-banner, 2=tabs
        self._build_header()
        self._dep_banner_frame: ctk.CTkFrame | None = None
        self._check_deps_and_build()

    # ── Header ────────────────────────────────────────────────────────────

    def _build_header(self):
        tm = self._tm
        bar = ctk.CTkFrame(self, corner_radius=10)
        bar.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 0))
        bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            bar,
            text="YT → Stems",
            font=tm.display_font or ctk.CTkFont(size=17, weight="bold"),
            text_color=tm.get_color("fg_primary", "#E8D5A3"),
        ).grid(row=0, column=0, padx=14, pady=10, sticky="w")

        ctk.CTkLabel(
            bar,
            text="Download audio from YouTube and separate into instrument stems",
            font=tm.small_font or ctk.CTkFont(size=11),
            text_color=tm.get_color("fg_secondary", "gray60"),
        ).grid(row=0, column=1, padx=6, pady=10, sticky="w")

    # ── Dependency check & banner ─────────────────────────────────────────

    def _check_deps_and_build(self):
        """Check deps, show banner if anything is missing, then build tabs."""
        missing = get_missing_stems_deps()
        if missing:
            self._build_dep_banner(missing)
        else:
            self._deps_ok = True
        self._build_tabs()

    def _build_dep_banner(self, missing: list):
        """
        Yellow warning banner that lists missing packages and offers a one-click
        install.  Collapses automatically once everything is installed.
        """
        frame = ctk.CTkFrame(self, corner_radius=8, fg_color=("#fff3cd", "#3a2e00"),
                             border_width=1, border_color=("#ffc107", "#856404"))
        frame.grid(row=1, column=0, sticky="ew", padx=8, pady=(4, 0))
        frame.grid_columnconfigure(0, weight=1)
        self._dep_banner_frame = frame

        # ── Title row ──
        title_row = ctk.CTkFrame(frame, fg_color="transparent")
        title_row.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))
        title_row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            title_row,
            text="⚠  Missing Dependencies",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=("#856404", "#ffc107"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            title_row,
            text="These packages are required for YT → Stems and will be installed automatically.",
            font=ctk.CTkFont(size=11),
            text_color=("#664d03", "#d4a017"),
        ).grid(row=0, column=1, padx=12, sticky="w")

        # ── Package list ──
        pkg_row = ctk.CTkFrame(frame, fg_color="transparent")
        pkg_row.grid(row=1, column=0, sticky="w", padx=20, pady=(0, 4))

        self._dep_status_labels: dict[str, ctk.CTkLabel] = {}
        for i, dep in enumerate(missing):
            pip_name = dep.pip_name
            lbl = ctk.CTkLabel(
                pkg_row,
                text=f"○  {pip_name}  —  {dep.description}",
                font=ctk.CTkFont(family="Courier New", size=11),
                text_color=("#664d03", "#d4a017"),
                anchor="w",
            )
            lbl.grid(row=i, column=0, padx=0, pady=1, sticky="w")
            self._dep_status_labels[pip_name] = lbl

        # ── Install button + progress ──
        ctrl_row = ctk.CTkFrame(frame, fg_color="transparent")
        ctrl_row.grid(row=2, column=0, sticky="ew", padx=12, pady=(4, 6))
        ctrl_row.grid_columnconfigure(1, weight=1)

        self._dep_install_btn = ctk.CTkButton(
            ctrl_row,
            text="⬇  Install All",
            width=140, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=("#ffc107", "#ffc107"),
            text_color=("#212529", "#212529"),
            hover_color=("#e0a800", "#e0a800"),
            command=lambda: self._start_dep_install(missing),
        )
        self._dep_install_btn.grid(row=0, column=0, padx=(0, 10))

        self._dep_install_status = ctk.CTkLabel(
            ctrl_row, text="",
            font=ctk.CTkFont(size=11),
            text_color=("#664d03", "#d4a017"),
        )
        self._dep_install_status.grid(row=0, column=1, sticky="w")

        # ── Collapsible install log (hidden until install starts) ──
        self._dep_log_outer = ctk.CTkFrame(frame, fg_color="transparent")
        self._dep_log_outer.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 8))
        self._dep_log_outer.grid_columnconfigure(0, weight=1)
        self._dep_log_outer.grid_forget()  # hidden initially

        self._install_log_box = ctk.CTkTextbox(
            self._dep_log_outer,
            font=ctk.CTkFont(family="Courier New", size=10),
            fg_color=("gray95", "gray10"),
            height=130,
            corner_radius=4,
            wrap="word",
            state="disabled",
        )
        self._install_log_box.grid(row=0, column=0, sticky="ew")

    def _start_dep_install(self, missing: list):
        """Kick off pip install for all missing packages."""
        if self._install_thread and self._install_thread.is_alive():
            return

        self._dep_install_btn.configure(state="disabled", text="Installing…")
        self._dep_install_status.configure(text="Running pip — this may take a few minutes…")

        # Show the log box
        self._dep_log_outer.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 8))

        pip_names = [dep.pip_name for dep in missing]

        self._install_thread = install_packages(
            pip_names,
            done_callback=lambda ok: self.after(0, lambda: self._on_install_done(ok, missing)),
        )
        self._poll_install_log()

    def _poll_install_log(self):
        """Drain the installer log queue and write lines to the log box."""
        if not self._install_thread:
            return
        q = self._install_thread._log_queue  # type: ignore[attr-defined]
        try:
            while True:
                item = q.get_nowait()
                if item is None:
                    return  # sentinel — done_callback will handle the rest
                if self._install_log_box:
                    self._log_append(self._install_log_box, item)
        except queue.Empty:
            pass

        if self._install_thread.is_alive():
            self._install_poll_job = self.after(120, self._poll_install_log)

    def _on_install_done(self, success: bool, missing: list):
        """Called on main thread after the install worker finishes."""
        if self._install_poll_job:
            try:
                self.after_cancel(self._install_poll_job)
            except Exception:
                pass

        # Drain any remaining log lines
        if self._install_thread:
            q = self._install_thread._log_queue  # type: ignore[attr-defined]
            try:
                while True:
                    item = q.get_nowait()
                    if item is None:
                        break
                    if self._install_log_box:
                        self._log_append(self._install_log_box, item)
            except queue.Empty:
                pass

        if success:
            # Re-register static-ffmpeg path in this process too
            ensure_static_ffmpeg()

            # Update package status dots in the banner
            for dep in missing:
                lbl = self._dep_status_labels.get(dep.pip_name)
                if lbl:
                    lbl.configure(text=f"✓  {dep.pip_name}  —  installed",
                                  text_color=("#1a6b2e", "#4caf50"))

            self._dep_install_status.configure(
                text="✓ All installed — ready to use!",
                text_color=("#1a6b2e", "#4caf50"),
            )
            self._dep_install_btn.configure(
                text="✓ Done", state="disabled",
                fg_color=("#28a745", "#28a745"),
            )
            self._deps_ok = True

            # Enable Start buttons (they may have been disabled while deps were missing)
            self._set_start_buttons_state("normal")

            # Collapse the banner after a short delay
            self.after(3000, self._collapse_dep_banner)
        else:
            self._dep_install_status.configure(
                text="✗ Installation failed — see log below",
                text_color=("#721c24", "#f44336"),
            )
            self._dep_install_btn.configure(state="normal", text="⬇  Retry")

    def _collapse_dep_banner(self):
        if self._dep_banner_frame:
            self._dep_banner_frame.grid_forget()

    def _set_start_buttons_state(self, state: str):
        """Enable or disable the Start buttons on Download and Batch tabs."""
        for attr in ("_dl_start_btn", "_batch_start_btn"):
            btn = getattr(self, attr, None)
            if btn:
                try:
                    btn.configure(state=state)
                except Exception:
                    pass

    # ── Tab view ──────────────────────────────────────────────────────────

    def _build_tabs(self):
        self._tabs = ctk.CTkTabview(self, corner_radius=8)
        self._tabs.grid(row=2, column=0, sticky="nsew", padx=8, pady=(4, 8))

        self._tabs.add("Download")
        self._tabs.add("Batch")
        self._tabs.add("Models")

        self._tabs.tab("Download").grid_columnconfigure(0, weight=1)
        self._tabs.tab("Download").grid_rowconfigure(4, weight=1)

        self._tabs.tab("Batch").grid_columnconfigure(0, weight=1)
        self._tabs.tab("Batch").grid_rowconfigure(2, weight=1)

        self._tabs.tab("Models").grid_columnconfigure(0, weight=1)
        self._tabs.tab("Models").grid_rowconfigure(2, weight=1)

        self._build_download_tab()
        self._build_batch_tab()
        self._build_models_tab()

    # ── Download tab ──────────────────────────────────────────────────────

    def _build_download_tab(self):
        tab = self._tabs.tab("Download")

        # ── URL / file input ──
        url_frame = ctk.CTkFrame(tab, corner_radius=8)
        url_frame.grid(row=0, column=0, sticky="ew", padx=4, pady=(6, 2))
        url_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(url_frame, text="URL:", width=40,
                     font=ctk.CTkFont(size=12, weight="bold")
                     ).grid(row=0, column=0, padx=(10, 4), pady=8)

        self._url_entry = ctk.CTkEntry(
            url_frame,
            placeholder_text="https://www.youtube.com/watch?v=…  or paste any yt-dlp-supported URL",
            height=34,
        )
        self._url_entry.grid(row=0, column=1, padx=4, pady=8, sticky="ew")

        ctk.CTkButton(
            url_frame, text="Browse File", width=100,
            command=self._browse_input_file,
        ).grid(row=0, column=2, padx=(4, 10), pady=8)

        # ── Settings panel ──
        self._build_settings_panel(tab, row=1)

        # ── Controls ──
        self._build_download_controls(tab, row=2)

        # ── Progress ──
        self._build_progress_section(tab, row=3, prefix="dl")

        # ── Log output ──
        self._dl_log = self._build_log_box(tab, row=4)

    def _build_settings_panel(self, parent, row: int):
        sf = ctk.CTkFrame(parent, corner_radius=8)
        sf.grid(row=row, column=0, sticky="ew", padx=4, pady=2)
        sf.grid_columnconfigure((1, 3, 5), weight=1)

        # Row 0 — Model, Device, Output dir
        ctk.CTkLabel(sf, text="Model:", font=ctk.CTkFont(size=11, weight="bold")
                     ).grid(row=0, column=0, padx=(10, 4), pady=(8, 4), sticky="w")
        ctk.CTkOptionMenu(sf, values=_MODEL_CHOICES, variable=self._model_var,
                          width=140).grid(row=0, column=1, padx=4, pady=(8, 4), sticky="w")

        ctk.CTkLabel(sf, text="Device:", font=ctk.CTkFont(size=11, weight="bold")
                     ).grid(row=0, column=2, padx=(10, 4), pady=(8, 4), sticky="w")
        ctk.CTkOptionMenu(sf, values=_DEVICE_CHOICES, variable=self._device_var,
                          width=90).grid(row=0, column=3, padx=4, pady=(8, 4), sticky="w")

        ctk.CTkLabel(sf, text="Output:", font=ctk.CTkFont(size=11, weight="bold")
                     ).grid(row=0, column=4, padx=(10, 4), pady=(8, 4), sticky="w")
        out_row = ctk.CTkFrame(sf, fg_color="transparent")
        out_row.grid(row=0, column=5, padx=4, pady=(8, 4), sticky="ew")
        out_row.grid_columnconfigure(0, weight=1)
        ctk.CTkEntry(out_row, textvariable=self._output_var,
                     placeholder_text="auto (video title)",
                     height=30).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        ctk.CTkButton(out_row, text="…", width=32,
                      command=self._browse_output_dir).grid(row=0, column=1)

        # Row 1 — checkboxes
        cb_row = ctk.CTkFrame(sf, fg_color="transparent")
        cb_row.grid(row=1, column=0, columnspan=6, padx=10, pady=(2, 4), sticky="w")
        for i, (var, label) in enumerate([
            (self._scene_json_var, "Generate scene.json"),
            (self._keep_orig_var,  "Keep original WAV"),
            (self._no_prune_var,   "Keep silent stems"),
            (self._verbose_var,    "Verbose output"),
        ]):
            ctk.CTkCheckBox(cb_row, text=label, variable=var,
                            font=ctk.CTkFont(size=11)
                            ).grid(row=0, column=i, padx=(0, 16), sticky="w")

        # Row 2 — threshold sliders
        sl_row = ctk.CTkFrame(sf, fg_color="transparent")
        sl_row.grid(row=2, column=0, columnspan=6, padx=10, pady=(0, 8), sticky="ew")
        sl_row.grid_columnconfigure((1, 4), weight=1)

        ctk.CTkLabel(sl_row, text="Silence threshold (dBFS):",
                     font=ctk.CTkFont(size=11)).grid(row=0, column=0, padx=(0, 6), sticky="w")
        self._silence_lbl = ctk.CTkLabel(sl_row, text=f"{self._silence_var.get():.0f}",
                                          font=ctk.CTkFont(size=11), width=34)
        self._silence_lbl.grid(row=0, column=2, padx=(4, 20), sticky="w")
        ctk.CTkSlider(
            sl_row, from_=-80, to=0, variable=self._silence_var, width=160,
            command=lambda v: self._silence_lbl.configure(text=f"{v:.0f}"),
        ).grid(row=0, column=1, padx=4, sticky="ew")

        ctk.CTkLabel(sl_row, text="Guitar/piano threshold:",
                     font=ctk.CTkFont(size=11)).grid(row=0, column=3, padx=(0, 6), sticky="w")
        self._gp_lbl = ctk.CTkLabel(sl_row, text=f"{self._gp_thresh_var.get():.2f}",
                                     font=ctk.CTkFont(size=11), width=34)
        self._gp_lbl.grid(row=0, column=5, padx=(4, 10), sticky="w")
        ctk.CTkSlider(
            sl_row, from_=0.0, to=1.0, variable=self._gp_thresh_var, width=160,
            command=lambda v: self._gp_lbl.configure(text=f"{v:.2f}"),
        ).grid(row=0, column=4, padx=4, sticky="ew")

    def _build_download_controls(self, parent, row: int):
        ctrl = ctk.CTkFrame(parent, fg_color="transparent")
        ctrl.grid(row=row, column=0, sticky="ew", padx=4, pady=(2, 0))

        self._dl_start_btn = ctk.CTkButton(
            ctrl, text="▶  Start", width=120, height=36,
            font=ctk.CTkFont(size=13, weight="bold"),
            state="normal" if self._deps_ok else "disabled",
            command=self._start_single,
        )
        self._dl_start_btn.pack(side="left", padx=(0, 8))

        self._dl_cancel_btn = ctk.CTkButton(
            ctrl, text="⏹  Cancel", width=100, height=36,
            fg_color="gray30", hover_color="gray20",
            state="disabled",
            command=self._cancel_job,
        )
        self._dl_cancel_btn.pack(side="left")

        self._dl_status_lbl = ctk.CTkLabel(
            ctrl, text="", font=ctk.CTkFont(size=11), text_color="gray60",
        )
        self._dl_status_lbl.pack(side="left", padx=14)

    def _build_progress_section(self, parent, row: int, prefix: str):
        pf = ctk.CTkFrame(parent, fg_color="transparent")
        pf.grid(row=row, column=0, sticky="ew", padx=4, pady=(2, 0))
        pf.grid_columnconfigure(1, weight=1)

        phase_lbl = ctk.CTkLabel(pf, text="", font=ctk.CTkFont(size=11),
                                  text_color="gray60", width=160, anchor="w")
        phase_lbl.grid(row=0, column=0, padx=(0, 8), sticky="w")

        progress_bar = ctk.CTkProgressBar(pf, height=10, corner_radius=4)
        progress_bar.set(0)
        progress_bar.grid(row=0, column=1, sticky="ew", padx=(0, 8))

        pct_lbl = ctk.CTkLabel(pf, text="", font=ctk.CTkFont(size=10),
                                text_color="gray60", width=40)
        pct_lbl.grid(row=0, column=2)

        # Store references on self by prefix
        setattr(self, f"_{prefix}_phase_lbl",    phase_lbl)
        setattr(self, f"_{prefix}_progress_bar", progress_bar)
        setattr(self, f"_{prefix}_pct_lbl",      pct_lbl)

    def _build_log_box(self, parent, row: int) -> ctk.CTkTextbox:
        log = ctk.CTkTextbox(
            parent,
            font=ctk.CTkFont(family="Courier New", size=11),
            fg_color=("gray92", "gray14"),
            corner_radius=6,
            wrap="word",
            state="disabled",
        )
        log.grid(row=row, column=0, sticky="nsew", padx=4, pady=(4, 0))
        return log

    # ── Batch tab ─────────────────────────────────────────────────────────

    def _build_batch_tab(self):
        tab = self._tabs.tab("Batch")

        # URL textarea
        url_frame = ctk.CTkFrame(tab, corner_radius=8)
        url_frame.grid(row=0, column=0, sticky="ew", padx=4, pady=(6, 2))
        url_frame.grid_columnconfigure(0, weight=1)
        url_frame.grid_rowconfigure(1, weight=0)

        ctk.CTkLabel(
            url_frame,
            text="YouTube URLs  (one per line — lines starting with # are ignored)",
            font=ctk.CTkFont(size=11),
            text_color="gray60",
        ).grid(row=0, column=0, padx=10, pady=(6, 0), sticky="w")

        self._batch_url_box = ctk.CTkTextbox(
            url_frame,
            font=ctk.CTkFont(family="Courier New", size=11),
            height=120,
            corner_radius=4,
            wrap="none",
        )
        self._batch_url_box.grid(row=1, column=0, padx=8, pady=(4, 8), sticky="ew")

        # Controls
        ctrl = ctk.CTkFrame(tab, fg_color="transparent")
        ctrl.grid(row=1, column=0, sticky="ew", padx=4, pady=2)

        self._batch_start_btn = ctk.CTkButton(
            ctrl, text="▶  Start Batch", width=140, height=36,
            font=ctk.CTkFont(size=13, weight="bold"),
            state="normal" if self._deps_ok else "disabled",
            command=self._start_batch,
        )
        self._batch_start_btn.pack(side="left", padx=(0, 8))

        self._batch_cancel_btn = ctk.CTkButton(
            ctrl, text="⏹  Cancel", width=100, height=36,
            fg_color="gray30", hover_color="gray20",
            state="disabled",
            command=self._cancel_job,
        )
        self._batch_cancel_btn.pack(side="left")

        self._batch_status_lbl = ctk.CTkLabel(
            ctrl, text="", font=ctk.CTkFont(size=11), text_color="gray60",
        )
        self._batch_status_lbl.pack(side="left", padx=14)

        # Progress
        self._build_progress_section(tab, row=2, prefix="bt")

        # Log
        self._bt_log = self._build_log_box(tab, row=3)
        tab.grid_rowconfigure(3, weight=1)

    # ── Models tab ────────────────────────────────────────────────────────

    def _build_models_tab(self):
        tab = self._tabs.tab("Models")
        tm = self._tm

        # Intro text
        intro = ctk.CTkFrame(tab, corner_radius=8)
        intro.grid(row=0, column=0, sticky="ew", padx=4, pady=(6, 2))
        intro.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            intro,
            text="Model Manager — Pre-download Demucs Weights",
            font=tm.body_bold_font or ctk.CTkFont(size=13, weight="bold"),
            text_color=tm.get_color("fg_primary", "#E8D5A3"),
        ).grid(row=0, column=0, padx=12, pady=(8, 2), sticky="w")

        ctk.CTkLabel(
            intro,
            text=(
                "Demucs models are downloaded from HuggingFace Hub on first use (~130–520 MB each).\n"
                "Click 'Download / Verify' to pre-fetch a model so the first separation is instant.\n"
                "This is especially important when running from a packaged .exe."
            ),
            font=ctk.CTkFont(size=11),
            text_color="gray60",
            justify="left",
        ).grid(row=1, column=0, padx=12, pady=(0, 8), sticky="w")

        # Model list
        list_frame = ctk.CTkScrollableFrame(tab, corner_radius=8, height=200)
        list_frame.grid(row=1, column=0, sticky="ew", padx=4, pady=2)
        list_frame.grid_columnconfigure(1, weight=1)

        self._model_status_labels: dict[str, ctk.CTkLabel] = {}
        self._model_dl_buttons:    dict[str, ctk.CTkButton] = {}

        for i, (model_id, info) in enumerate(DEMUCS_MODELS.items()):
            cached = is_model_cached(model_id)

            # Status dot
            status_text  = "● Cached" if cached else ("● Unknown" if cached is None else "○ Not downloaded")
            status_color = "#4caf50" if cached else ("gray60" if cached is None else "#ff9800")

            ctk.CTkLabel(
                list_frame,
                text=model_id,
                font=ctk.CTkFont(size=12, weight="bold"),
                width=130, anchor="w",
            ).grid(row=i, column=0, padx=(8, 6), pady=6, sticky="w")

            ctk.CTkLabel(
                list_frame,
                text=f"{info['description']}  ({info['size_hint']})",
                font=ctk.CTkFont(size=11),
                text_color="gray60",
                anchor="w",
            ).grid(row=i, column=1, padx=4, pady=6, sticky="w")

            status_lbl = ctk.CTkLabel(
                list_frame,
                text=status_text,
                font=ctk.CTkFont(size=11),
                text_color=status_color,
                width=120,
                anchor="w",
            )
            status_lbl.grid(row=i, column=2, padx=8, pady=6, sticky="w")
            self._model_status_labels[model_id] = status_lbl

            dl_btn = ctk.CTkButton(
                list_frame,
                text="Download / Verify",
                width=150,
                height=28,
                font=ctk.CTkFont(size=11),
                command=lambda mid=model_id: self._start_model_download(mid),
            )
            dl_btn.grid(row=i, column=3, padx=(8, 10), pady=6)
            self._model_dl_buttons[model_id] = dl_btn

        # Model log
        ctk.CTkLabel(tab, text="Download log:",
                     font=ctk.CTkFont(size=11), text_color="gray60"
                     ).grid(row=2, column=0, padx=10, pady=(4, 0), sticky="w")
        self._model_log = self._build_log_box(tab, row=3)
        tab.grid_rowconfigure(3, weight=1)

    # ── Start / Cancel ────────────────────────────────────────────────────

    def _start_single(self):
        url = self._url_entry.get().strip()
        if not url:
            self._log_append(self._dl_log, "⚠  Please enter a YouTube URL or browse for a local file.")
            return
        self._run_job(
            mode="single",
            urls=[url],
            log_box=self._dl_log,
            start_btn=self._dl_start_btn,
            cancel_btn=self._dl_cancel_btn,
            status_lbl=self._dl_status_lbl,
            phase_lbl=self._dl_phase_lbl,
            progress_bar=self._dl_progress_bar,
            pct_lbl=self._dl_pct_lbl,
        )

    def _start_batch(self):
        raw = self._batch_url_box.get("1.0", "end")
        urls = [
            line.strip()
            for line in raw.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        if not urls:
            self._log_append(self._bt_log, "⚠  No URLs found. Add one YouTube URL per line.")
            return
        self._run_job(
            mode="batch",
            urls=urls,
            log_box=self._bt_log,
            start_btn=self._batch_start_btn,
            cancel_btn=self._batch_cancel_btn,
            status_lbl=self._batch_status_lbl,
            phase_lbl=self._bt_phase_lbl,
            progress_bar=self._bt_progress_bar,
            pct_lbl=self._bt_pct_lbl,
        )

    def _run_job(
        self,
        mode: str,
        urls: list[str],
        log_box,
        start_btn,
        cancel_btn,
        status_lbl,
        phase_lbl,
        progress_bar,
        pct_lbl,
    ):
        if self._worker and self._worker.is_alive():
            return  # already running

        self._cancel_event.clear()
        self._log_queue = queue.Queue()
        self._clear_log(log_box)

        # Snapshot settings
        settings = {
            "model":             self._model_var.get(),
            "device":            self._device_var.get(),
            "output_dir":        self._output_var.get().strip() or None,
            "scene_json":        self._scene_json_var.get(),
            "keep_original":     self._keep_orig_var.get(),
            "verbose":           self._verbose_var.get(),
            "no_prune":          self._no_prune_var.get(),
            "silence_threshold": self._silence_var.get(),
            "gp_threshold":      self._gp_thresh_var.get(),
        }

        start_btn.configure(state="disabled")
        cancel_btn.configure(state="normal")
        status_lbl.configure(text="Running…", text_color="gray60")
        progress_bar.set(0)
        phase_lbl.configure(text="Starting…")

        self._worker = threading.Thread(
            target=self._worker_fn,
            args=(mode, urls, settings),
            daemon=True,
        )
        self._worker.start()

        # Start polling — store refs needed by the poller
        self._active_log_box    = log_box
        self._active_start_btn  = start_btn
        self._active_cancel_btn = cancel_btn
        self._active_status_lbl = status_lbl
        self._active_phase_lbl  = phase_lbl
        self._active_progress   = progress_bar
        self._active_pct_lbl    = pct_lbl

        self._schedule_poll()

    def _cancel_job(self):
        self._cancel_event.set()
        if self._active_status_lbl:
            self._active_status_lbl.configure(text="Cancelling…", text_color="orange")

    # ── Worker function (runs on background thread) ───────────────────────

    def _worker_fn(self, mode: str, urls: list[str], settings: dict):
        old_stdout = sys.stdout
        old_stderr = sys.stderr
        writer = _QueueWriter(self._log_queue)
        sys.stdout = writer
        sys.stderr = writer

        try:
            if mode == "single":
                self._process_one(urls[0], settings, 1, 1)
            else:  # batch
                total = len(urls)
                succeeded, failed = [], []
                for i, url in enumerate(urls, start=1):
                    if self._cancel_event.is_set():
                        break
                    self._log_queue.put(("phase", f"URL {i}/{total}"))
                    self._log_queue.put(("progress", (i - 1) / total))
                    ok = self._process_one(url, settings, i, total)
                    (succeeded if ok else failed).append(url)

                print(f"\n{'='*55}")
                print(f"BATCH COMPLETE  —  {len(succeeded)}/{total} succeeded")
                if failed:
                    print(f"Failed ({len(failed)}):")
                    for u in failed:
                        print(f"  • {u}")
                self._log_queue.put(("progress", 1.0))
        except Exception as exc:
            print(f"\n✗ Unexpected error: {exc}")
        finally:
            sys.stdout = old_stdout
            sys.stderr = old_stderr
            self._log_queue.put(("done", None))

    def _process_one(
        self, url_or_path: str, settings: dict, index: int, total: int
    ) -> bool:
        """Process a single URL or local file. Returns True on success."""
        import shutil
        import sys as _sys
        from pathlib import Path as _Path

        def _stems_base() -> _Path:
            """Return a user-writable base directory for stems output.

            When running as a frozen exe the install folder may be read-only
            (e.g. Program Files), so we use the user's home directory instead.
            In dev mode the relative ``stems_output/`` folder is used as before.
            """
            if getattr(_sys, "frozen", False):
                return _Path.home() / "ConductorSBN" / "stems_output"
            return _Path("stems_output")

        # Import yt_to_stems functions.
        # In a frozen exe the module is bundled and importable directly.
        # The old spec_from_file_location fallback is intentionally removed
        # because __file__ paths inside a PyInstaller bundle do not point to
        # real .py files on disk — the import would always fail there.
        try:
            from core import yt_to_stems as _yts
        except ImportError as e:
            print(
                f"✗ Could not import yt_to_stems: {e}\n"
                "  If you are running as a packaged .exe, make sure the\n"
                "  dependencies are installed via the 'Install All' button\n"
                "  in the YT → Stems panel, then try again."
            )
            return False

        model     = settings["model"]
        device    = settings["device"]
        scene_json = settings["scene_json"]
        verbose   = settings["verbose"]
        no_prune  = settings["no_prune"]
        sil_thresh = settings["silence_threshold"]
        gp_thresh  = settings["gp_threshold"]

        # Determine if this is a local file or a URL
        is_local = _Path(url_or_path).exists()

        # Determine output directory
        raw_out = settings["output_dir"]
        if raw_out:
            output_dir = raw_out
            if total > 1:
                output_dir = str(_Path(raw_out) / f"track_{index:02d}")
        else:
            output_dir = None  # will be set after we know the title

        try:
            # ── Step 1: Download (or use local file) ──────────────────
            if is_local:
                audio_path = url_or_path
                title = _Path(url_or_path).stem
                if output_dir is None:
                    output_dir = str(_Path(url_or_path).parent / title)
                self._log_queue.put(("phase", "Using local file…"))
                self._log_queue.put(("progress_add", 0.25))
            else:
                if output_dir is None:
                    tmp_dir = str(_stems_base() / "_tmp_download")
                else:
                    tmp_dir = str(_Path(output_dir) / "_tmp_download")

                self._log_queue.put(("phase", "Downloading audio…"))

                # Inject a yt-dlp progress hook
                ydl_queue = self._log_queue

                def _ydl_hook(d):
                    if d.get("status") == "downloading":
                        pct_str = d.get("_percent_str", "").replace("%", "").strip()
                        try:
                            pct = float(pct_str) / 100.0
                            ydl_queue.put(("progress", pct * 0.25))
                        except (ValueError, TypeError):
                            pass
                    elif d.get("status") == "finished":
                        ydl_queue.put(("progress", 0.25))
                        ydl_queue.put(("phase", "Converting to WAV…"))

                import yt_dlp  # type: ignore

                os.makedirs(tmp_dir, exist_ok=True)
                ydl_opts = {
                    "format": "bestaudio/best",
                    "outtmpl": os.path.join(tmp_dir, "%(title)s.%(ext)s"),
                    "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "wav"}],
                    "quiet": not verbose,
                    "no_warnings": not verbose,
                    "progress_hooks": [_ydl_hook],
                }

                if self._cancel_event.is_set():
                    return False

                try:
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        info = ydl.extract_info(url_or_path, download=True)
                        title = info.get("title", "audio")
                except yt_dlp.utils.DownloadError as exc:
                    msg = str(exc)
                    if any(kw in msg for kw in _RATE_LIMIT_KEYWORDS):
                        self._log_queue.put(("error_rate_limit", msg))
                    elif any(kw in msg for kw in _UNAVAIL_KEYWORDS):
                        self._log_queue.put(("error_unavail", msg))
                    else:
                        self._log_queue.put(("error_generic", msg))
                    return False

                # Find downloaded WAV
                wav_files = list(_Path(tmp_dir).glob("*.wav"))
                if not wav_files:
                    print("✗ No WAV file found after download. Check that ffmpeg is on PATH.")
                    return False
                audio_path = str(max(wav_files, key=lambda p: p.stat().st_mtime))

                # Set output dir from title if not specified
                if output_dir is None or "_tmp_download" in output_dir:
                    safe_title = "".join(c for c in title if c.isalnum() or c in " -_")[:60].strip()
                    output_dir = str(_stems_base() / safe_title)

            os.makedirs(output_dir, exist_ok=True)

            if self._cancel_event.is_set():
                return False

            # ── Step 2: Stem separation ───────────────────────────────
            self._log_queue.put(("phase", "Separating stems…"))
            self._log_queue.put(("progress", 0.30))

            model_used = model
            if model == "auto":
                stem_paths, model_used = _yts.separate_with_auto_model(
                    audio_path=audio_path,
                    output_dir=output_dir,
                    device=device,
                    guitar_piano_threshold=gp_thresh,
                    verbose=verbose,
                    cancel_event=self._cancel_event,
                )
            else:
                stem_paths = _yts.separate_stems(
                    audio_path=audio_path,
                    output_dir=output_dir,
                    model=model,
                    device=device,
                    verbose=verbose,
                    cancel_event=self._cancel_event,
                )

            if self._cancel_event.is_set():
                return False

            self._log_queue.put(("progress", 0.80))

            # ── Step 3: Normalize ─────────────────────────────────────
            self._log_queue.put(("phase", "Normalizing…"))
            _yts.normalize_stems(stem_paths)
            self._log_queue.put(("progress", 0.88))

            # ── Step 4: Prune silent stems ────────────────────────────
            if not no_prune:
                self._log_queue.put(("phase", "Pruning silent stems…"))
                stem_paths, _ = _yts.prune_silent_stems(
                    stem_paths,
                    silence_threshold_db=sil_thresh,
                    verbose=verbose,
                )
            self._log_queue.put(("progress", 0.93))

            # ── Step 5: Scene JSON ────────────────────────────────────
            if scene_json:
                self._log_queue.put(("phase", "Generating scene.json…"))
                safe = "".join(c for c in title if c.isalnum() or c in " -_")[:60]
                _yts.generate_scene_json(stem_paths, output_dir, scene_name=safe)

            self._log_queue.put(("progress", 1.0))
            self._log_queue.put(("phase", "Complete ✓"))

            # ── Summary ───────────────────────────────────────────────
            _yts.print_summary(stem_paths, output_dir, scene_json, model_used)

            # Move original audio if keep_original is set
            if settings["keep_original"] and not is_local:
                dest = str(_Path(output_dir) / _Path(audio_path).name)
                if audio_path != dest:
                    shutil.copy2(audio_path, dest)

            # Clean up tmp download dir
            if not is_local and "_tmp_download" in str(tmp_dir):
                shutil.rmtree(tmp_dir, ignore_errors=True)

            return True

        except Exception as exc:
            print(f"\n✗ Error processing '{url_or_path}':\n  {exc}")
            import traceback
            if settings["verbose"]:
                traceback.print_exc()
            return False

    # ── Queue polling (main thread) ───────────────────────────────────────

    def _schedule_poll(self):
        self._poll_job = self.after(80, self._poll_queue)

    def _poll_queue(self):
        try:
            while True:
                msg_type, payload = self._log_queue.get_nowait()

                if msg_type == "log":
                    self._log_append(self._active_log_box, payload)

                elif msg_type == "phase":
                    self._active_phase_lbl.configure(text=payload)

                elif msg_type == "progress":
                    self._active_progress.set(float(payload))
                    self._active_pct_lbl.configure(text=f"{int(float(payload)*100)}%")

                elif msg_type == "progress_add":
                    # not used currently but kept for future use
                    pass

                elif msg_type == "error_rate_limit":
                    self._show_error(
                        self._active_log_box,
                        title="Rate Limited by YouTube (HTTP 429)",
                        body=(
                            "YouTube is throttling downloads from this IP.\n\n"
                            "Suggestions:\n"
                            "  • Wait 15–30 minutes before retrying\n"
                            "  • Use a VPN or switch to a different network\n"
                            "  • Add cookies via yt-dlp (--cookies-from-browser)\n"
                            "  • Reduce batch size or add delays between downloads\n\n"
                            f"Detail: {payload[:300]}"
                        ),
                        color="#ff5722",
                    )

                elif msg_type == "error_unavail":
                    self._show_error(
                        self._active_log_box,
                        title="Video Unavailable",
                        body=(
                            "The video could not be accessed.\n\n"
                            "Possible reasons:\n"
                            "  • The video is private, deleted, or age-restricted\n"
                            "  • The URL is incorrect or has expired\n"
                            "  • Geographic restriction\n\n"
                            f"Detail: {payload[:300]}"
                        ),
                        color="#f44336",
                    )

                elif msg_type == "error_generic":
                    self._show_error(
                        self._active_log_box,
                        title="Download Failed",
                        body=str(payload)[:600],
                        color="#f44336",
                    )

                elif msg_type == "done":
                    self._on_job_done()
                    return  # stop polling

        except queue.Empty:
            pass

        # Check if worker is still alive
        if self._worker and self._worker.is_alive():
            self._schedule_poll()
        else:
            self._on_job_done()

    def _on_job_done(self):
        if self._poll_job:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None

        if hasattr(self, "_active_start_btn") and self._active_start_btn:
            self._active_start_btn.configure(state="normal")
        if hasattr(self, "_active_cancel_btn") and self._active_cancel_btn:
            self._active_cancel_btn.configure(state="disabled")

        cancelled = self._cancel_event.is_set()
        if hasattr(self, "_active_status_lbl") and self._active_status_lbl:
            if cancelled:
                self._active_status_lbl.configure(text="Cancelled", text_color="orange")
            else:
                self._active_status_lbl.configure(text="Done", text_color="#4caf50")

        # Drain any remaining log messages
        if hasattr(self, "_active_log_box") and self._active_log_box:
            try:
                while True:
                    msg_type, payload = self._log_queue.get_nowait()
                    if msg_type == "log":
                        self._log_append(self._active_log_box, payload)
            except queue.Empty:
                pass

    # ── Model Manager ─────────────────────────────────────────────────────

    def _start_model_download(self, model_id: str):
        if model_id in self._model_threads and self._model_threads[model_id].is_alive():
            return  # already running

        btn = self._model_dl_buttons.get(model_id)
        lbl = self._model_status_labels.get(model_id)
        if btn:
            btn.configure(state="disabled", text="Downloading…")
        if lbl:
            lbl.configure(text="● Downloading…", text_color="#2196F3")

        self._log_append(self._model_log, f"\n[{model_id}] Starting download / verify…")

        self._model_log_queue = queue.Queue()

        def _done(success, mid):
            # Schedule GUI update on main thread
            self.after(0, lambda: self._on_model_done(mid, success))

        t = download_model(
            model_id,
            log_callback=None,  # we use the queue approach below
            done_callback=_done,
        )
        self._model_threads[model_id] = t

        # Start polling the model log queue
        self._model_log_queue = t._log_queue  # type: ignore[attr-defined]
        self._schedule_model_poll(model_id)

    def _schedule_model_poll(self, model_id: str):
        self._model_poll_job = self.after(
            100, lambda: self._poll_model_queue(model_id)
        )

    def _poll_model_queue(self, model_id: str):
        try:
            while True:
                item = self._model_log_queue.get_nowait()
                if item is None:
                    return  # sentinel — done_callback will handle cleanup
                self._log_append(self._model_log, f"  {item}")
        except queue.Empty:
            pass

        t = self._model_threads.get(model_id)
        if t and t.is_alive():
            self._schedule_model_poll(model_id)

    def _on_model_done(self, model_id: str, success: bool):
        btn = self._model_dl_buttons.get(model_id)
        lbl = self._model_status_labels.get(model_id)
        if success:
            if lbl:
                lbl.configure(text="● Cached", text_color="#4caf50")
            if btn:
                btn.configure(state="normal", text="Download / Verify")
            self._log_append(self._model_log, f"✓ [{model_id}] Ready.")
        else:
            if lbl:
                lbl.configure(text="✗ Failed", text_color="#f44336")
            if btn:
                btn.configure(state="normal", text="Retry")
            self._log_append(self._model_log, f"✗ [{model_id}] Download failed.")

    # ── Log helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _log_append(log_box: ctk.CTkTextbox, text: str):
        log_box.configure(state="normal")
        log_box.insert("end", text + "\n")
        log_box.see("end")
        log_box.configure(state="disabled")

    @staticmethod
    def _clear_log(log_box: ctk.CTkTextbox):
        log_box.configure(state="normal")
        log_box.delete("1.0", "end")
        log_box.configure(state="disabled")

    def _show_error(self, log_box: ctk.CTkTextbox, title: str, body: str, color: str = "#f44336"):
        sep = "─" * 50
        self._log_append(log_box, f"\n{sep}")
        self._log_append(log_box, f"⚠  {title}")
        self._log_append(log_box, sep)
        self._log_append(log_box, body)
        self._log_append(log_box, sep + "\n")

    # ── File/dir dialogs ──────────────────────────────────────────────────

    def _browse_input_file(self):
        path = filedialog.askopenfilename(
            title="Select audio file",
            filetypes=[
                ("Audio files", "*.mp3 *.wav *.flac *.ogg *.m4a *.aac *.opus"),
                ("All files", "*.*"),
            ],
        )
        if path:
            self._url_entry.delete(0, "end")
            self._url_entry.insert(0, path)

    def _browse_output_dir(self):
        path = filedialog.askdirectory(title="Select output directory")
        if path:
            self._output_var.set(path)

    # ── activate / deactivate (called by app.py) ──────────────────────────

    def activate(self):
        pass

    def deactivate(self):
        # Don't cancel any running job — it can continue in the background
        pass
