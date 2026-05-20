"""
ConductorSBN – Setup View

First-run setup panel that combines:
  1. Python package installation (via dependency_manager)
  2. App asset downloads (via asset_manager)

Both sections follow the same log-queue pattern established in stems_view.py:
  • Background thread with ._log_queue
  • root.after() polling to drain the queue into a CTkTextbox
  • Status icons: ✓ present/installed  ○ missing  ⟳ in progress
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk

import customtkinter as ctk

from core.asset_manager import (
    APP_ASSETS, AssetSpec,
    check_assets, get_missing_assets, download_asset,
)
from core.dependency_manager import (
    STEMS_DEPS, FFMPEG_DEP,
    check_stems_deps, get_missing_stems_deps, install_packages,
)
from gui.theme_manager import get_theme_manager


# ── Helpers ───────────────────────────────────────────────────────────────────

def _icon(present: bool) -> str:
    return "✓" if present else "○"


# ── Main view class ───────────────────────────────────────────────────────────

class SetupView(ctk.CTkFrame):
    """Unified first-run setup: Python packages + app asset downloads."""

    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")
        self._tm = get_theme_manager()

        # (no shared queue needed — each thread gets its own polling loop)

        # ── Thread tracking ───────────────────────────────────────────
        self._install_thread: threading.Thread | None = None
        self._asset_threads: dict[str, threading.Thread] = {}

        # ── Row config ────────────────────────────────────────────────
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)  # log box expands

        self._build_header()
        self._build_packages_section()
        self._build_ffmpeg_path_section()
        self._build_assets_section()
        self._build_log_section()
        self._refresh_all_status()

    # ── Header ────────────────────────────────────────────────────────

    def _build_header(self):
        tm = self._tm
        bar = ctk.CTkFrame(self, corner_radius=10)
        bar.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 0))
        bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            bar,
            text="Setup & Downloads",
            font=tm.display_font or ctk.CTkFont(size=17, weight="bold"),
            text_color=tm.get_color("fg_primary", "#E8D5A3"),
        ).grid(row=0, column=0, padx=14, pady=10, sticky="w")

        ctk.CTkLabel(
            bar,
            text="Install required packages and download app assets",
            font=tm.small_font or ctk.CTkFont(size=11),
            text_color=tm.get_color("fg_secondary", "gray60"),
        ).grid(row=0, column=1, padx=6, pady=10, sticky="w")

    # ── Packages section ──────────────────────────────────────────────

    def _build_packages_section(self):
        tm = self._tm
        frame = ctk.CTkFrame(self, corner_radius=8)
        frame.grid(row=1, column=0, sticky="ew", padx=8, pady=(8, 0))
        frame.grid_columnconfigure(0, weight=1)

        # Section title
        title_row = ctk.CTkFrame(frame, fg_color="transparent")
        title_row.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))
        title_row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            title_row,
            text="Python Packages",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=tm.get_color("fg_primary", "#E8D5A3"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            title_row,
            text="Required for YT → Stems (yt-dlp, demucs, etc.)",
            font=ctk.CTkFont(size=11),
            text_color=tm.get_color("fg_secondary", "gray60"),
        ).grid(row=0, column=1, padx=12, sticky="w")

        # Package status labels
        pkg_grid = ctk.CTkFrame(frame, fg_color="transparent")
        pkg_grid.grid(row=1, column=0, sticky="w", padx=20, pady=(0, 4))

        self._pkg_labels: dict[str, ctk.CTkLabel] = {}
        all_deps = list(STEMS_DEPS) + [FFMPEG_DEP]
        for i, dep in enumerate(all_deps):
            lbl = ctk.CTkLabel(
                pkg_grid,
                text=f"○  {dep.pip_name}  —  {dep.description}",
                font=ctk.CTkFont(family="Courier New", size=11),
                text_color=tm.get_color("fg_secondary", "gray60"),
                anchor="w",
            )
            lbl.grid(row=i, column=0, padx=0, pady=1, sticky="w")
            self._pkg_labels[dep.pip_name] = lbl

        # Controls
        ctrl = ctk.CTkFrame(frame, fg_color="transparent")
        ctrl.grid(row=2, column=0, sticky="ew", padx=12, pady=(4, 10))
        ctrl.grid_columnconfigure(1, weight=1)

        self._pkg_install_btn = ctk.CTkButton(
            ctrl,
            text="Install All Packages",
            width=180, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._start_pkg_install,
        )
        self._pkg_install_btn.grid(row=0, column=0, padx=(0, 10))

        self._pkg_status_lbl = ctk.CTkLabel(
            ctrl, text="",
            font=ctk.CTkFont(size=11),
            text_color=tm.get_color("fg_secondary", "gray60"),
        )
        self._pkg_status_lbl.grid(row=0, column=1, sticky="w")

    # ── FFmpeg PATH instructions ──────────────────────────────────────

    _FFMPEG_PATH = r"C:\Program Files\ConductorSBN\ffmpeg"

    def _build_ffmpeg_path_section(self):
        tm = self._tm
        frame = ctk.CTkFrame(self, corner_radius=8)
        frame.grid(row=2, column=0, sticky="ew", padx=8, pady=(8, 0))
        frame.grid_columnconfigure(0, weight=1)

        # Section title row
        title_row = ctk.CTkFrame(frame, fg_color="transparent")
        title_row.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))
        title_row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            title_row,
            text="Add FFmpeg to Windows PATH  (optional)",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=tm.get_color("fg_primary", "#E8D5A3"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            title_row,
            text="Only needed if antivirus blocks the bundled binary",
            font=ctk.CTkFont(size=11),
            text_color=tm.get_color("fg_secondary", "gray60"),
        ).grid(row=0, column=1, padx=12, sticky="w")

        # Path display + copy button
        path_row = ctk.CTkFrame(frame, fg_color="transparent")
        path_row.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 6))
        path_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            path_row,
            text=f"FFmpeg location:  {self._FFMPEG_PATH}",
            font=ctk.CTkFont(family="Courier New", size=11),
            text_color=tm.get_color("fg_secondary", "gray60"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        self._copy_path_btn = ctk.CTkButton(
            path_row,
            text="Copy Path",
            width=90, height=26,
            font=ctk.CTkFont(size=11),
            command=self._copy_ffmpeg_path,
        )
        self._copy_path_btn.grid(row=0, column=1, padx=(10, 0))

        # Step-by-step instructions
        steps = (
            "1.  Press  Win + S,  type  \"environment variables\",  open\n"
            "    Edit the system environment variables.\n"
            "2.  Click  Environment Variables…  (bottom of the dialog).\n"
            "3.  In the  System variables  list, select  Path  → Edit…\n"
            "4.  Click  New  and paste the path shown above.\n"
            "5.  Click  OK  on every open dialog to save.\n"
            "6.  Restart ConductorSBN."
        )
        ctk.CTkLabel(
            frame,
            text=steps,
            font=ctk.CTkFont(family="Courier New", size=11),
            text_color=tm.get_color("fg_secondary", "gray60"),
            justify="left",
            anchor="w",
        ).grid(row=2, column=0, sticky="w", padx=24, pady=(0, 10))

    def _copy_ffmpeg_path(self):
        self.clipboard_clear()
        self.clipboard_append(self._FFMPEG_PATH)
        self._copy_path_btn.configure(text="Copied ✓")
        self.after(2000, lambda: self._copy_path_btn.configure(text="Copy Path"))

    # ── Assets section ────────────────────────────────────────────────

    def _build_assets_section(self):
        tm = self._tm
        frame = ctk.CTkFrame(self, corner_radius=8)
        frame.grid(row=3, column=0, sticky="ew", padx=8, pady=(8, 0))
        frame.grid_columnconfigure(0, weight=1)

        # Section title
        title_row = ctk.CTkFrame(frame, fg_color="transparent")
        title_row.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))
        title_row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            title_row,
            text="App Assets",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=tm.get_color("fg_primary", "#E8D5A3"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            title_row,
            text="Vosk speech model, sound effects, and music library",
            font=ctk.CTkFont(size=11),
            text_color=tm.get_color("fg_secondary", "gray60"),
        ).grid(row=0, column=1, padx=12, sticky="w")

        # Asset rows (one row per asset: icon label + per-asset download btn)
        asset_grid = ctk.CTkFrame(frame, fg_color="transparent")
        asset_grid.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 4))
        asset_grid.grid_columnconfigure(1, weight=1)

        self._asset_labels: dict[str, ctk.CTkLabel] = {}
        self._asset_btns: dict[str, ctk.CTkButton] = {}

        for i, asset in enumerate(APP_ASSETS):
            lbl = ctk.CTkLabel(
                asset_grid,
                text=f"○  {asset.label}  ({asset.size_hint})  —  {asset.description}",
                font=ctk.CTkFont(family="Courier New", size=11),
                text_color=tm.get_color("fg_secondary", "gray60"),
                anchor="w",
            )
            lbl.grid(row=i, column=0, padx=(8, 6), pady=2, sticky="w")
            self._asset_labels[asset.key] = lbl

            btn_text = "Download" if asset.download_url else "No URL"
            btn = ctk.CTkButton(
                asset_grid,
                text=btn_text,
                width=100, height=26,
                font=ctk.CTkFont(size=11),
                state="normal" if asset.download_url else "disabled",
                command=lambda a=asset: self._start_asset_download(a),
            )
            btn.grid(row=i, column=1, padx=(0, 8), pady=2, sticky="e")
            self._asset_btns[asset.key] = btn

        # Bulk download button
        ctrl = ctk.CTkFrame(frame, fg_color="transparent")
        ctrl.grid(row=2, column=0, sticky="ew", padx=12, pady=(4, 10))
        ctrl.grid_columnconfigure(1, weight=1)

        self._assets_download_all_btn = ctk.CTkButton(
            ctrl,
            text="Download All Missing",
            width=180, height=32,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._start_all_asset_downloads,
        )
        self._assets_download_all_btn.grid(row=0, column=0, padx=(0, 10))

        self._assets_status_lbl = ctk.CTkLabel(
            ctrl, text="",
            font=ctk.CTkFont(size=11),
            text_color=tm.get_color("fg_secondary", "gray60"),
        )
        self._assets_status_lbl.grid(row=0, column=1, sticky="w")

    # ── Log section ───────────────────────────────────────────────────

    def _build_log_section(self):
        tm = self._tm
        log_frame = ctk.CTkFrame(self, corner_radius=8)
        log_frame.grid(row=4, column=0, sticky="nsew", padx=8, pady=8)
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            log_frame,
            text="Log",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=tm.get_color("fg_secondary", "gray60"),
        ).grid(row=0, column=0, padx=12, pady=(6, 2), sticky="w")

        self._log_box = ctk.CTkTextbox(
            log_frame,
            font=ctk.CTkFont(family="Courier New", size=10),
            fg_color=("gray95", "gray10"),
            corner_radius=4,
            wrap="word",
            state="disabled",
        )
        self._log_box.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))

    # ── Status refresh ────────────────────────────────────────────────

    def _refresh_all_status(self):
        """Update all status icons to reflect current install state."""
        deps_status = check_stems_deps()
        all_deps = list(STEMS_DEPS) + [FFMPEG_DEP]
        all_ok = True
        for dep in all_deps:
            key = dep.import_name if dep.pip_name != "static-ffmpeg" else "_ffmpeg"
            present = deps_status.get(key, False)
            if not present:
                all_ok = False
            if dep.pip_name in self._pkg_labels:
                icon = _icon(present)
                color = ("#2d7a2d", "#4caf50") if present else ("gray50", "gray50")
                self._pkg_labels[dep.pip_name].configure(
                    text=f"{icon}  {dep.pip_name}  —  {dep.description}",
                    text_color=color,
                )

        missing_pkgs = get_missing_stems_deps()
        if missing_pkgs:
            self._pkg_install_btn.configure(state="normal", text="Install All Packages")
            self._pkg_status_lbl.configure(text="")
        else:
            self._pkg_install_btn.configure(state="disabled", text="All Installed ✓")
            self._pkg_status_lbl.configure(
                text="All packages present",
                text_color=("#2d7a2d", "#4caf50"),
            )

        assets_status = check_assets()
        has_missing_assets = False
        for asset in APP_ASSETS:
            present = assets_status.get(asset.key, False)
            if not present:
                has_missing_assets = True
            if asset.key in self._asset_labels:
                icon = _icon(present)
                color = ("#2d7a2d", "#4caf50") if present else ("gray50", "gray50")
                self._asset_labels[asset.key].configure(
                    text=f"{icon}  {asset.label}  ({asset.size_hint})  —  {asset.description}",
                    text_color=color,
                )
            if asset.key in self._asset_btns and present:
                self._asset_btns[asset.key].configure(
                    state="disabled", text="Present ✓"
                )

        missing_assets = get_missing_assets()
        if not missing_assets:
            self._assets_download_all_btn.configure(
                state="disabled", text="All Present ✓"
            )
            self._assets_status_lbl.configure(
                text="All assets present",
                text_color=("#2d7a2d", "#4caf50"),
            )
        else:
            self._assets_download_all_btn.configure(
                state="normal", text="Download All Missing"
            )
            self._assets_status_lbl.configure(text="")

    # ── Package install ───────────────────────────────────────────────

    def _start_pkg_install(self):
        if self._install_thread and self._install_thread.is_alive():
            return

        missing = get_missing_stems_deps()
        if not missing:
            self._pkg_status_lbl.configure(
                text="All packages already installed.",
                text_color=("#2d7a2d", "#4caf50"),
            )
            return

        self._pkg_install_btn.configure(state="disabled", text="Installing…")
        self._pkg_status_lbl.configure(
            text="Running pip — this may take a few minutes…",
            text_color=("gray50", "gray50"),
        )

        pip_names = [dep.pip_name for dep in missing]

        def _done(success: bool):
            self.after(0, lambda: self._on_pkg_install_done(success))

        self._install_thread = install_packages(pip_names, done_callback=_done)
        # Redirect install thread's log queue into our shared queue
        self._start_polling(self._install_thread._log_queue)

    def _on_pkg_install_done(self, success: bool):
        if success:
            self._pkg_install_btn.configure(state="disabled", text="All Installed ✓")
            self._pkg_status_lbl.configure(
                text="Installation complete!",
                text_color=("#2d7a2d", "#4caf50"),
            )
        else:
            self._pkg_install_btn.configure(state="normal", text="Install All Packages")
            self._pkg_status_lbl.configure(
                text="Install failed — see log below.",
                text_color=("red", "#ff6b6b"),
            )
        self._refresh_all_status()

    # ── Asset download ────────────────────────────────────────────────

    def _start_asset_download(self, asset: AssetSpec):
        if asset.key in self._asset_threads and self._asset_threads[asset.key].is_alive():
            return

        if asset.key in self._asset_btns:
            self._asset_btns[asset.key].configure(state="disabled", text="⟳ Downloading…")
        if asset.key in self._asset_labels:
            tm = self._tm
            self._asset_labels[asset.key].configure(
                text=f"⟳  {asset.label}  ({asset.size_hint})  —  {asset.description}",
                text_color=("gray60", "gray60"),
            )

        def _done(success: bool):
            self.after(0, lambda: self._on_asset_done(asset, success))

        t = download_asset(asset, done_callback=_done)
        self._asset_threads[asset.key] = t
        self._start_polling(t._log_queue)

    def _on_asset_done(self, asset: AssetSpec, success: bool):
        if success:
            if asset.key in self._asset_btns:
                self._asset_btns[asset.key].configure(state="disabled", text="Present ✓")
            if asset.key in self._asset_labels:
                self._asset_labels[asset.key].configure(
                    text=f"✓  {asset.label}  ({asset.size_hint})  —  {asset.description}",
                    text_color=("#2d7a2d", "#4caf50"),
                )
        else:
            if asset.key in self._asset_btns:
                self._asset_btns[asset.key].configure(state="normal", text="Retry")
        self._refresh_all_status()

    def _start_all_asset_downloads(self):
        missing = get_missing_assets()
        if not missing:
            return
        self._assets_download_all_btn.configure(
            state="disabled", text="Downloading…"
        )
        self._assets_status_lbl.configure(
            text=f"Downloading {len(missing)} asset(s)…",
            text_color=("gray50", "gray50"),
        )
        for asset in missing:
            self._start_asset_download(asset)

    # ── Log polling ───────────────────────────────────────────────────

    def _start_polling(self, source_queue: queue.Queue):
        """
        Start an independent polling loop for *source_queue*.
        Each call starts its own loop — multiple sources can poll concurrently.
        """
        def _poll():
            batch: list[str] = []
            done = False
            while True:
                try:
                    item = source_queue.get_nowait()
                except queue.Empty:
                    break
                if item is None:
                    done = True
                    break
                batch.append(item)

            if batch:
                self._append_log("\n".join(batch))

            if done:
                self._refresh_all_status()
                return

            # Reschedule
            self.after(120, _poll)

        _poll()

    def _append_log(self, text: str):
        self._log_box.configure(state="normal")
        self._log_box.insert("end", text + "\n")
        self._log_box.see("end")
        self._log_box.configure(state="disabled")

    # ── Lifecycle ─────────────────────────────────────────────────────

    def activate(self):
        """Called when this view becomes visible."""
        self._refresh_all_status()

    def deactivate(self):
        """Called when switching away from this view."""
        pass
