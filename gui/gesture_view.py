"""
ConductorSBN – Gesture View
Webcam preview with MediaPipe hand gesture detection controls.
"""

import tkinter as tk
from threading import Thread
from typing import Optional

import customtkinter as ctk

try:
    import cv2
    from PIL import Image
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

from core.gesture_detector import (
    Gesture, GESTURE_ACTIONS, list_cameras, HAS_MEDIAPIPE,
)
from gui.theme_manager import get_theme_manager


AVAILABLE_ACTIONS = [
    "none",
    "fade_in", "fade_out",
    "index_stem_up",  "index_stem_down",
    "middle_stem_up", "middle_stem_down",
    "ring_stem_up",   "ring_stem_down",
    "pinky_stem_up",  "pinky_stem_down",
    "thumb_stem_up",  "thumb_stem_down",
]

GESTURE_NAMES = [g.name for g in Gesture if g != Gesture.NONE]

# (icon, finger label, default stem name, finger key for action strings)
_FINGER_DEFAULTS = [
    ("☝",  "Index",  "bass",   "index"),
    ("M",   "Middle", "drums",  "middle"),
    ("R",   "Ring",   "guitar", "ring"),
    ("P",   "Pinky",  "other",  "pinky"),
    ("👍",  "Thumb",  "piano",  "thumb"),
]

# Default Ctrl+hotkeys in slot order
_DEFAULT_HOTKEYS = ["q", "w", "e", "r", "t"]


def _section_header(parent, text: str) -> ctk.CTkFrame:
    """Creates a compact labeled section separator using the active theme accent."""
    tm = get_theme_manager()
    accent = tm.get_color("accent", "#888888") if tm.is_narrative_theme() else None
    sep_color = accent if accent else ("gray75", "gray35")
    label_color = tm.get_color("fg_secondary", "gray55") if tm.is_narrative_theme() else ("gray50", "gray55")
    small_font = tm.small_font or ctk.CTkFont(size=9, weight="bold")

    f = ctk.CTkFrame(parent, fg_color="transparent")
    f.pack(fill="x", padx=6, pady=(8, 2))
    ctk.CTkLabel(
        f, text=text.upper(),
        font=small_font,
        text_color=label_color,
        anchor="w",
    ).pack(side="left", padx=2)
    ctk.CTkFrame(f, height=1, fg_color=sep_color).pack(
        side="left", fill="x", expand=True, padx=(6, 2), pady=1
    )
    return f


class GestureView(ctk.CTkFrame):
    """Gesture detection control panel with webcam preview."""

    PREVIEW_W = 480
    PREVIEW_H = 360

    def __init__(self, parent, gesture_detector, dispatch_fn,
                 mixer_gesture_ctrl=None, stem_hotkey_mgr=None,
                 mixer_keyboard_ctrl=None, hotkeys_save_fn=None):
        super().__init__(parent, fg_color="transparent")
        self.detector = gesture_detector
        self.dispatch = dispatch_fn
        self._mixer_ctrl = mixer_gesture_ctrl
        self._stem_hotkey_mgr = stem_hotkey_mgr
        self._mixer_keyboard_ctrl = mixer_keyboard_ctrl
        self._hotkeys_save_fn = hotkeys_save_fn

        self._gesture_action_map: dict[str, str] = {
            g: GESTURE_ACTIONS[Gesture[g]].value if hasattr(GESTURE_ACTIONS[Gesture[g]], 'value')
               else GESTURE_ACTIONS[Gesture[g]]
            for g in GESTURE_NAMES
        }
        self._preview_job = None
        self._ptd_poll_job = None
        self._latest_frame = None

        self._build_ui()

        if HAS_MEDIAPIPE:
            Thread(target=self._populate_cameras, daemon=True).start()

    def activate(self):
        if self.detector.is_running and not self._preview_job:
            self._schedule_preview()
        self._start_ptd_poller()

    def deactivate(self):
        self._cancel_preview()
        self._cancel_ptd_poller()

    # ── Layout ────────────────────────────────────────────────────
    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)
        self.grid_rowconfigure(0, weight=1)
        self._build_preview_panel()
        self._build_controls_panel()

    # ── Preview panel (left) ──────────────────────────────────────
    def _build_preview_panel(self):
        panel = ctk.CTkFrame(self, corner_radius=10)
        panel.grid(row=0, column=0, sticky="nsew", padx=(8, 4), pady=8)
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        _tm = get_theme_manager()
        ctk.CTkLabel(
            panel, text="Webcam Preview",
            font=_tm.display_font or ctk.CTkFont(size=14, weight="bold"),
            text_color=_tm.get_color("fg_primary", "#E8D5A3") if _tm.is_narrative_theme() else None,
        ).grid(row=0, column=0, padx=12, pady=(12, 4), sticky="w")

        if not HAS_MEDIAPIPE or not HAS_CV2:
            ctk.CTkLabel(
                panel,
                text="MediaPipe / OpenCV not installed.\n\n"
                     "Install with:\n  pip install mediapipe opencv-python Pillow",
                font=ctk.CTkFont(size=12), text_color="orange", justify="center",
            ).grid(row=1, column=0, padx=20, pady=40)
            return

        self._preview_label = ctk.CTkLabel(
            panel, text="Click 'Start Detection' to begin",
            width=self.PREVIEW_W, height=self.PREVIEW_H,
        )
        self._preview_label.grid(row=1, column=0, padx=12, pady=(0, 4))

        # ── PTD key status strip — compact single row ─────────────
        ptd_bar = ctk.CTkFrame(
            panel, fg_color=("gray88", "gray17"), corner_radius=6, height=26,
        )
        ptd_bar.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 4))
        ptd_bar.grid_columnconfigure((0, 1, 2, 3, 4), weight=1)
        ptd_bar.grid_propagate(False)

        ctk.CTkLabel(
            ptd_bar, text="Hold:",
            font=ctk.CTkFont(size=10), text_color=("gray45", "gray55"),
        ).grid(row=0, column=0, padx=(8, 4), pady=3, sticky="w")

        self._ptd_gesture_dot = ctk.CTkLabel(
            ptd_bar, text="●", font=ctk.CTkFont(size=13), text_color="gray50",
        )
        self._ptd_gesture_dot.grid(row=0, column=1, padx=(0, 1), sticky="e")

        ctk.CTkLabel(
            ptd_bar, text="L-Ctrl=Gestures",
            font=ctk.CTkFont(size=10), text_color=("gray45", "gray55"),
        ).grid(row=0, column=2, padx=(0, 8), sticky="w")

        self._ptd_speech_dot = ctk.CTkLabel(
            ptd_bar, text="●", font=ctk.CTkFont(size=13), text_color="gray50",
        )
        self._ptd_speech_dot.grid(row=0, column=3, padx=(0, 1), sticky="e")

        ctk.CTkLabel(
            ptd_bar, text="L-Alt=Speech",
            font=ctk.CTkFont(size=10), text_color=("gray45", "gray55"),
        ).grid(row=0, column=4, padx=(0, 8), sticky="w")

        # Detected gesture label
        self._gesture_var = tk.StringVar(value="No gesture")
        ctk.CTkLabel(
            panel, textvariable=self._gesture_var,
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=("#3a7ebf", "#5ba3e0"),
        ).grid(row=3, column=0, pady=(0, 12))

    # ── Controls panel (right) ────────────────────────────────────
    def _build_controls_panel(self):
        outer = ctk.CTkFrame(self, corner_radius=10, width=240)
        outer.grid(row=0, column=1, sticky="nsew", padx=(4, 8), pady=8)
        outer.grid_propagate(False)
        outer.grid_rowconfigure(0, weight=1)
        outer.grid_columnconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(outer, width=220, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew", padx=2, pady=4)

        self._build_camera_section(scroll)
        self._build_ptd_section(scroll)
        self._build_cooldown_section(scroll)
        self._build_rotation_section(scroll)
        # self._build_bpm_section(scroll)  # BPM flick shelved
        self._build_stems_and_hotkeys_section(scroll)
        self._build_mixer_hotkeys_section(scroll)
        self._build_bindings_section_collapsible(scroll)

    # ── Section: Camera & detection ───────────────────────────────
    def _build_camera_section(self, parent):
        _section_header(parent, "Camera")

        ctk.CTkLabel(parent, text="Camera:", font=ctk.CTkFont(size=11),
                     anchor="w").pack(fill="x", padx=10, pady=(0, 2))

        self._cam_var = ctk.StringVar(value="Camera 0")
        self._cam_menu = ctk.CTkOptionMenu(
            parent, values=["Camera 0"], variable=self._cam_var,
            width=214, command=self._on_camera_change,
        )
        self._cam_menu.pack(padx=10, pady=(0, 4))

        self._toggle_btn = ctk.CTkButton(
            parent, text="▶  Start Detection", width=214, height=32,
            text_color=("gray10", "gray90"),
            command=self._toggle_detection,
        )
        self._toggle_btn.pack(padx=10, pady=(0, 4))

    # ── Section: Push-to-detect keys ─────────────────────────────
    def _build_ptd_section(self, parent):
        _section_header(parent, "Push-to-Detect")

        from core.gesture_detector import HAS_PYNPUT
        if not HAS_PYNPUT:
            ctk.CTkLabel(
                parent,
                text="pynput not installed — always active.",
                font=ctk.CTkFont(size=10), text_color="orange",
                justify="left", anchor="w",
            ).pack(fill="x", padx=10, pady=(0, 4))
            return

        info_row = ctk.CTkFrame(parent, fg_color=("gray88", "gray17"), corner_radius=5)
        info_row.pack(fill="x", padx=10, pady=(0, 4))
        info_row.grid_columnconfigure((0, 1, 2, 3), weight=1)

        ctk.CTkLabel(
            info_row, text="Hold:",
            font=ctk.CTkFont(size=10), text_color=("gray45", "gray55"),
        ).grid(row=0, column=0, padx=(6, 2), pady=3, sticky="w")
        ctk.CTkLabel(
            info_row, text="L-Ctrl=Gestures",
            font=ctk.CTkFont(size=10), text_color=("gray45", "gray55"),
        ).grid(row=0, column=1, padx=(0, 6), pady=3, sticky="w")
        ctk.CTkLabel(
            info_row, text="L-Alt=Speech",
            font=ctk.CTkFont(size=10), text_color=("gray45", "gray55"),
        ).grid(row=0, column=2, columnspan=2, padx=(0, 6), pady=3, sticky="w")

    # ── Section: Cooldown ─────────────────────────────────────────
    def _build_cooldown_section(self, parent):
        _section_header(parent, "Gesture Cooldown")

        # Inline label + slider + value in one row
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(2, 0))
        row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(row, text="Cooldown", font=ctk.CTkFont(size=11),
                     anchor="w", width=68).grid(row=0, column=0, sticky="w")

        self._cooldown_var = tk.DoubleVar(value=1.0)
        ctk.CTkSlider(
            row, from_=0.5, to=3.0,
            variable=self._cooldown_var,
            command=self._on_cooldown_change,
        ).grid(row=0, column=1, sticky="ew", padx=4)

        self._cooldown_label = ctk.CTkLabel(
            row, text="1.0s", font=ctk.CTkFont(size=10),
            text_color=("#3a7ebf", "#5ba3e0"), width=36, anchor="e",
        )
        self._cooldown_label.grid(row=0, column=2)

    # ── Section: Rotation volume ──────────────────────────────────
    def _build_rotation_section(self, parent):
        _section_header(parent, "Rotation Volume")

        # Sensitivity inline row
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(2, 0))
        row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(row, text="Sensitivity", font=ctk.CTkFont(size=11),
                     anchor="w", width=68).grid(row=0, column=0, sticky="w")

        self._rot_sens_var = tk.DoubleVar(value=0.5)
        ctk.CTkSlider(
            row, from_=0.1, to=2.0,
            variable=self._rot_sens_var,
            command=self._on_rot_sens_change,
        ).grid(row=0, column=1, sticky="ew", padx=4)

        self._rot_sens_label = ctk.CTkLabel(
            row, text="0.50", font=ctk.CTkFont(size=10),
            text_color=("#3a7ebf", "#5ba3e0"), width=36, anchor="e",
        )
        self._rot_sens_label.grid(row=0, column=2)

        # Deadzone inline row
        row2 = ctk.CTkFrame(parent, fg_color="transparent")
        row2.pack(fill="x", padx=10, pady=(2, 4))
        row2.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(row2, text="Deadzone", font=ctk.CTkFont(size=11),
                     anchor="w", width=68).grid(row=0, column=0, sticky="w")

        self._rot_dz_var = tk.DoubleVar(value=3.0)
        ctk.CTkSlider(
            row2, from_=1.0, to=10.0,
            variable=self._rot_dz_var,
            command=self._on_rot_dz_change,
        ).grid(row=0, column=1, sticky="ew", padx=4)

        self._rot_dz_label = ctk.CTkLabel(
            row2, text="3.0°", font=ctk.CTkFont(size=10),
            text_color=("#3a7ebf", "#5ba3e0"), width=36, anchor="e",
        )
        self._rot_dz_label.grid(row=0, column=2)

    # ── Section: BPM flick (shelved but kept) ─────────────────────
    def _build_bpm_section(self, parent):
        _section_header(parent, "BPM Flick")

        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(2, 0))
        row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(row, text="BPM/flick", font=ctk.CTkFont(size=11),
                     anchor="w", width=68).grid(row=0, column=0, sticky="w")

        self._bpm_inc_var = tk.IntVar(value=5)
        ctk.CTkSlider(
            row, from_=1, to=20,
            variable=self._bpm_inc_var,
            command=self._on_bpm_inc_change,
        ).grid(row=0, column=1, sticky="ew", padx=4)

        self._bpm_inc_label = ctk.CTkLabel(
            row, text="+5", font=ctk.CTkFont(size=10),
            text_color=("#3a7ebf", "#5ba3e0"), width=36, anchor="e",
        )
        self._bpm_inc_label.grid(row=0, column=2)

        row2 = ctk.CTkFrame(parent, fg_color="transparent")
        row2.pack(fill="x", padx=10, pady=(2, 4))
        row2.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(row2, text="Flick spd", font=ctk.CTkFont(size=11),
                     anchor="w", width=68).grid(row=0, column=0, sticky="w")

        self._bpm_vel_var = tk.DoubleVar(value=0.08)
        ctk.CTkSlider(
            row2, from_=0.03, to=0.20,
            variable=self._bpm_vel_var,
            command=self._on_bpm_vel_change,
        ).grid(row=0, column=1, sticky="ew", padx=4)

        self._bpm_vel_label = ctk.CTkLabel(
            row2, text="0.08", font=ctk.CTkFont(size=10),
            text_color=("#3a7ebf", "#5ba3e0"), width=36, anchor="e",
        )
        self._bpm_vel_label.grid(row=0, column=2)

    # ── Section: Stems & Hotkeys (merged) ────────────────────────
    def _build_stems_and_hotkeys_section(self, parent):
        """
        Merged Finger→Stem Assignment + Ctrl+Hotkey Bindings.
        Each row: [icon] [finger] → [stem entry] Ctrl+[key]
        """
        _section_header(parent, "Stems & Hotkeys")

        ctk.CTkButton(
            parent, text="⚡ Auto-assign from scene",
            width=214, height=28, font=ctk.CTkFont(size=10),
            command=self._auto_assign_stems,
        ).pack(padx=10, pady=(2, 4))

        self._stem_vars: list[ctk.StringVar] = []
        self._hotkey_stem_vars: list[ctk.StringVar] = []

        # Get current hotkeys from manager
        if self._stem_hotkey_mgr:
            stem_keys = self._stem_hotkey_mgr.get_stem_keys()
        else:
            stem_keys = _DEFAULT_HOTKEYS[:]

        for slot, (icon, finger_label, default_stem, _) in enumerate(_FINGER_DEFAULTS):
            row = ctk.CTkFrame(parent, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=1)

            # Icon
            ctk.CTkLabel(
                row, text=icon, font=ctk.CTkFont(size=13), width=18, anchor="w",
            ).pack(side="left")

            # Finger name
            ctk.CTkLabel(
                row, text=finger_label,
                font=ctk.CTkFont(size=10), width=44, anchor="w",
            ).pack(side="left", padx=(2, 2))

            # Arrow
            ctk.CTkLabel(
                row, text="→",
                font=ctk.CTkFont(size=10), text_color=("gray50", "gray55"),
            ).pack(side="left", padx=(0, 2))

            # Stem entry
            stem_var = ctk.StringVar(value=default_stem)
            stem_entry = ctk.CTkEntry(
                row, textvariable=stem_var, placeholder_text="stem id",
                width=72, height=24, font=ctk.CTkFont(size=10),
            )
            stem_entry.pack(side="left", padx=(0, 3))
            stem_var.trace_add("write", lambda *_: self._on_stem_edited())
            self._stem_vars.append(stem_var)

            # Ctrl+ label
            ctk.CTkLabel(
                row, text="Ctrl+",
                font=ctk.CTkFont(size=10), text_color=("gray50", "gray55"),
            ).pack(side="left")

            # Key entry
            current_key = stem_keys[slot] if slot < len(stem_keys) else "?"
            hk_var = ctk.StringVar(value=current_key.upper())
            self._hotkey_stem_vars.append(hk_var)

            key_entry = ctk.CTkEntry(
                row, textvariable=hk_var, width=38, height=24,
                font=ctk.CTkFont(size=10, weight="bold"),
                justify="center",
            )
            key_entry.pack(side="left", padx=(0, 2))

            # Wire key capture
            self._wire_key_capture(key_entry, hk_var, slot)

        # Pause hotkey row
        pause_row = ctk.CTkFrame(parent, fg_color="transparent")
        pause_row.pack(fill="x", padx=10, pady=(2, 4))

        ctk.CTkLabel(
            pause_row, text="Pause/Resume",
            font=ctk.CTkFont(size=10), anchor="w",
        ).pack(side="left", expand=True, fill="x")

        ctk.CTkLabel(
            pause_row, text="Ctrl+",
            font=ctk.CTkFont(size=10), text_color=("gray50", "gray55"),
        ).pack(side="left")

        pause_key = self._stem_hotkey_mgr.get_pause_key() if self._stem_hotkey_mgr else "p"
        self._hotkey_pause_var = ctk.StringVar(value=pause_key.upper())
        pause_entry = ctk.CTkEntry(
            pause_row, textvariable=self._hotkey_pause_var,
            width=38, height=24,
            font=ctk.CTkFont(size=10, weight="bold"),
            justify="center",
        )
        pause_entry.pack(side="left", padx=(0, 2))
        self._wire_pause_key_capture(pause_entry, self._hotkey_pause_var)

    def _wire_key_capture(self, entry: ctk.CTkEntry, var: ctk.StringVar, slot: int):
        """Attach focus/key handlers for capturing a new hotkey."""
        original = var.get()
        row = entry.master

        def on_focus_in(e):
            entry._orig_before_capture = var.get()
            var.set("…")

        def on_key(e):
            ignore = {"control_l", "control_r", "alt_l", "alt_r",
                      "shift_l", "shift_r", "caps_lock", "tab"}
            sym = e.keysym.lower()
            if sym == "escape":
                var.set(getattr(entry, "_orig_before_capture", original))
            elif sym not in ignore:
                var.set(sym.upper())
                self._on_stem_hotkey_change(slot, sym.lower())
            row.after(0, row.focus_set)
            return "break"

        entry.bind("<FocusIn>", on_focus_in)
        entry.bind("<Key>", on_key)

    def _wire_pause_key_capture(self, entry: ctk.CTkEntry, var: ctk.StringVar):
        """Attach focus/key handlers for the pause key capture entry."""
        original = var.get()
        row = entry.master

        def on_focus_in(e):
            entry._orig_before_capture = var.get()
            var.set("…")

        def on_key(e):
            ignore = {"control_l", "control_r", "alt_l", "alt_r",
                      "shift_l", "shift_r", "caps_lock", "tab"}
            sym = e.keysym.lower()
            if sym == "escape":
                var.set(getattr(entry, "_orig_before_capture", original))
            elif sym not in ignore:
                var.set(sym.upper())
                self._on_pause_hotkey_change(sym.lower())
            row.after(0, row.focus_set)
            return "break"

        entry.bind("<FocusIn>", on_focus_in)
        entry.bind("<Key>", on_key)

    # ── Section: Mixer Action Hotkeys ─────────────────────────────
    _MIXER_ACTION_LABELS: list[tuple[str, str]] = [
        ("volume_up",      "Vol Up"),
        ("volume_down",    "Vol Down"),
        ("intensity_up",   "Intensity +"),
        ("intensity_down", "Intensity −"),
        ("panic",          "Panic/Mute All"),
    ]

    def _build_mixer_hotkeys_section(self, parent):
        """Ctrl+key bindings for adaptive-mixer actions."""
        _section_header(parent, "Mixer Hotkeys  (Ctrl+key)")

        self._mixer_action_vars: dict[str, ctk.StringVar] = {}

        # Pull current keys from controller if available
        current_keys: dict[str, str] = {}
        if self._mixer_keyboard_ctrl:
            current_keys = self._mixer_keyboard_ctrl.get_action_keys()
        else:
            from adaptive_mixer.keyboard_controller import DEFAULT_ACTION_KEYS
            current_keys = dict(DEFAULT_ACTION_KEYS)

        for action, label in self._MIXER_ACTION_LABELS:
            row = ctk.CTkFrame(parent, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=1)

            ctk.CTkLabel(
                row, text=label,
                font=ctk.CTkFont(size=10), anchor="w",
            ).pack(side="left", expand=True, fill="x")

            ctk.CTkLabel(
                row, text="Ctrl+",
                font=ctk.CTkFont(size=10), text_color=("gray50", "gray55"),
            ).pack(side="left")

            raw = current_keys.get(action, "?")
            var = ctk.StringVar(value=raw.upper())
            self._mixer_action_vars[action] = var

            entry = ctk.CTkEntry(
                row, textvariable=var,
                width=52, height=24,
                font=ctk.CTkFont(size=10, weight="bold"),
                justify="center",
            )
            entry.pack(side="left", padx=(0, 2))
            self._wire_mixer_key_capture(entry, var, action)

    def _wire_mixer_key_capture(self, entry: ctk.CTkEntry,
                                var: ctk.StringVar, action: str):
        """Key-capture handler for a mixer action entry."""
        def on_focus_in(e):
            entry._orig_before_capture = var.get()
            var.set("…")

        def on_key(e):
            ignore = {"control_l", "control_r", "alt_l", "alt_r",
                      "shift_l", "shift_r", "caps_lock", "tab"}
            sym = e.keysym.lower()
            if sym == "escape":
                var.set(getattr(entry, "_orig_before_capture", var.get()))
            elif sym not in ignore:
                var.set(sym.upper())
                self._on_mixer_action_key_change(action, sym)
            entry.master.after(0, entry.master.focus_set)
            return "break"

        entry.bind("<FocusIn>", on_focus_in)
        entry.bind("<Key>", on_key)

    # ── Section: Discrete Gesture Bindings (collapsible) ─────────
    def _build_bindings_section_collapsible(self, parent):
        _section_header(parent, "Gesture Bindings")

        # Toggle button to show/hide
        self._bindings_visible = tk.BooleanVar(value=False)
        self._bindings_toggle_btn = ctk.CTkButton(
            parent, text="▶ Show Gesture Bindings",
            width=214, height=28, font=ctk.CTkFont(size=10),
            fg_color=("gray70", "gray30"),
            hover_color=("gray60", "gray25"),
            command=self._toggle_bindings_panel,
        )
        self._bindings_toggle_btn.pack(padx=10, pady=(2, 4))

        # Inner collapsible frame
        self._bindings_panel = ctk.CTkFrame(parent, fg_color="transparent")
        self._bindings_panel.pack(fill="x", padx=8, pady=(0, 4))
        self._bindings_panel.pack_forget()  # Hidden by default

        inner = ctk.CTkScrollableFrame(
            self._bindings_panel, height=160, fg_color="transparent",
        )
        inner.pack(fill="x")
        inner.grid_columnconfigure(1, weight=1)

        self._action_vars: dict[str, ctk.StringVar] = {}
        for i, gname in enumerate(GESTURE_NAMES):
            ctk.CTkLabel(
                inner,
                text=gname.replace("_", " ").title(),
                font=ctk.CTkFont(size=10), anchor="w",
            ).grid(row=i, column=0, padx=4, pady=1, sticky="w")

            default_action = self._gesture_action_map.get(gname, "none")
            var = ctk.StringVar(value=default_action)
            self._action_vars[gname] = var
            ctk.CTkOptionMenu(
                inner, values=AVAILABLE_ACTIONS, variable=var,
                width=110, font=ctk.CTkFont(size=9),
                command=lambda a, g=gname: self._on_action_change(g, a),
            ).grid(row=i, column=1, padx=4, pady=1)

    def _toggle_bindings_panel(self):
        if self._bindings_visible.get():
            self._bindings_panel.pack_forget()
            self._bindings_visible.set(False)
            self._bindings_toggle_btn.configure(text="▶ Show Gesture Bindings")
        else:
            self._bindings_panel.pack(fill="x", padx=8, pady=(0, 4))
            self._bindings_visible.set(True)
            self._bindings_toggle_btn.configure(text="▼ Hide Gesture Bindings")

    # ── PTD live status poller ────────────────────────────────────
    def _start_ptd_poller(self):
        if not hasattr(self, "_ptd_gesture_dot"):
            return
        if self._ptd_poll_job:
            return  # already running
        self._update_ptd_indicators()

    def _cancel_ptd_poller(self):
        if self._ptd_poll_job:
            self.after_cancel(self._ptd_poll_job)
            self._ptd_poll_job = None

    def _update_ptd_indicators(self):
        if not hasattr(self, "_ptd_gesture_dot"):
            return
        try:
            g_on = self.detector.ptd_gesture_active
            s_on = self.detector.ptd_speech_active
            self._ptd_gesture_dot.configure(
                text_color="#4caf50" if g_on else "gray50"
            )
            self._ptd_speech_dot.configure(
                text_color="#4caf50" if s_on else "gray50"
            )
        except Exception:
            pass
        self._ptd_poll_job = self.after(150, self._update_ptd_indicators)

    # ── Camera discovery ──────────────────────────────────────────
    def _populate_cameras(self):
        cameras = list_cameras()
        cam_names = [name for _, name in cameras] if cameras else ["Camera 0"]
        self.after(0, lambda: self._cam_menu.configure(values=cam_names))

    # ── Detection toggle ──────────────────────────────────────────
    def _toggle_detection(self):
        if self.detector.is_running:
            self._stop_detection()
        else:
            self._start_detection()

    def _start_detection(self):
        if not HAS_MEDIAPIPE:
            return
        self._toggle_btn.configure(text="⏳ Loading...", state="disabled")
        Thread(target=self._start_detection_bg, daemon=True).start()

    def _start_detection_bg(self):
        from core.gesture_detector import _lazy_import
        if not _lazy_import():
            self.after(0, lambda: self._toggle_btn.configure(
                text="Import failed", state="normal"))
            return
        cam_name = self._cam_var.get()
        try:
            cam_idx = int(cam_name.split()[-1])
        except (ValueError, IndexError):
            cam_idx = 0
        self.detector.camera_index = cam_idx
        self.detector.frame_callback = self._on_frame
        self.detector.start()
        self.after(0, self._on_detection_started)

    def _on_detection_started(self):
        if self.detector.is_running:
            self._toggle_btn.configure(
                text="⏹  Stop Detection", state="normal",
                fg_color="#c62828", hover_color="#b71c1c")
            self._schedule_preview()
        else:
            self._toggle_btn.configure(text="▶  Start Detection", state="normal")
            if hasattr(self, "_preview_label"):
                self._preview_label.configure(text="Could not open camera")

    def _stop_detection(self):
        self.detector.frame_callback = None
        self.detector.stop()
        self._cancel_preview()
        self._toggle_btn.configure(
            text="▶  Start Detection",
            fg_color=("#3a7ebf", "#1f538d"),
            hover_color=("#325882", "#14375e"))
        if hasattr(self, "_preview_label"):
            self._preview_label.configure(image=None, text="Camera stopped")

    # ── Preview refresh ───────────────────────────────────────────
    def _schedule_preview(self):
        self._update_preview()
        self._preview_job = self.after(33, self._schedule_preview)

    def _cancel_preview(self):
        if self._preview_job:
            self.after_cancel(self._preview_job)
            self._preview_job = None

    def _on_frame(self, frame, gesture_name: str):
        self._latest_frame = (frame, gesture_name)

    def _update_preview(self):
        if self._latest_frame is None:
            return
        frame, gesture_name = self._latest_frame
        if not HAS_CV2:
            return
        try:
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(frame_rgb)
            ctk_image = ctk.CTkImage(
                light_image=pil_image, dark_image=pil_image,
                size=(self.PREVIEW_W, self.PREVIEW_H),
            )
            if hasattr(self, "_preview_label"):
                self._preview_label.configure(image=ctk_image, text="")
                self._preview_label._image = ctk_image

            display = gesture_name.replace("_", " ").title()
            if gesture_name != "NONE":
                action = self._action_vars.get(gesture_name, ctk.StringVar()).get()
                self._gesture_var.set(f"{display}  →  {action}")
            else:
                self._gesture_var.set("No gesture")
        except Exception:
            pass

    # ── Control handlers ──────────────────────────────────────────
    def _on_camera_change(self, cam_name: str):
        if self.detector.is_running:
            self._stop_detection()
        try:
            self.detector.camera_index = int(cam_name.split()[-1])
        except (ValueError, IndexError):
            self.detector.camera_index = 0

    def _on_cooldown_change(self, value):
        val = float(value)
        self.detector.cooldown_seconds = val
        self._cooldown_label.configure(text=f"{val:.1f}s")

    def _on_action_change(self, gesture_name: str, action: str):
        from core.gesture_detector import GESTURE_ACTIONS as GA
        try:
            g = Gesture[gesture_name]
            GA[g] = action
        except KeyError:
            pass

    def _on_rot_sens_change(self, value):
        val = float(value)
        self._rot_sens_label.configure(text=f"{val:.2f}")
        if hasattr(self.detector, "_rotation_ctrl"):
            self.detector._rotation_ctrl._sensitivity = val

    def _on_rot_dz_change(self, value):
        val = float(value)
        self._rot_dz_label.configure(text=f"{val:.1f}°")
        if hasattr(self.detector, "_rotation_ctrl"):
            self.detector._rotation_ctrl._deadzone = val

    def _on_bpm_inc_change(self, value):
        val = int(float(value))
        self._bpm_inc_label.configure(text=f"+{val}")
        if hasattr(self.detector, "_bpm_ctrl"):
            self.detector._bpm_ctrl._bpm_increment = val

    def _on_bpm_vel_change(self, value):
        val = float(value)
        self._bpm_vel_label.configure(text=f"{val:.2f}")
        if hasattr(self.detector, "_bpm_ctrl"):
            self.detector._bpm_ctrl._velocity_threshold = val

    def _on_stem_edited(self):
        ids = [v.get().strip() for v in self._stem_vars]
        if self._mixer_ctrl:
            self._mixer_ctrl.set_stem_combo_targets(ids)

    def _auto_assign_stems(self):
        if not self._mixer_ctrl:
            return
        self._mixer_ctrl.auto_set_stem_targets()
        for i, var in enumerate(self._stem_vars):
            val = self._mixer_ctrl._stem_combo_targets[i] if i < 5 else ""
            var.set(val)

    def _on_stem_hotkey_change(self, slot: int, key: str):
        if self._stem_hotkey_mgr:
            self._stem_hotkey_mgr.set_stem_key(slot, key)
        self._save_hotkeys()

    def _on_pause_hotkey_change(self, key: str):
        if self._stem_hotkey_mgr:
            self._stem_hotkey_mgr.set_pause_key(key)
        self._save_hotkeys()

    def _on_mixer_action_key_change(self, action: str, key: str):
        if self._mixer_keyboard_ctrl:
            self._mixer_keyboard_ctrl.set_action_key(action, key)
        self._save_hotkeys()

    def _save_hotkeys(self):
        """Collect current hotkey state and persist via the save callback."""
        if not self._hotkeys_save_fn:
            return
        stem_keys = (
            self._stem_hotkey_mgr.get_stem_keys()
            if self._stem_hotkey_mgr
            else [v.get().lower() for v in self._hotkey_stem_vars]
        )
        pause_key = (
            self._stem_hotkey_mgr.get_pause_key()
            if self._stem_hotkey_mgr
            else self._hotkey_pause_var.get().lower()
        )
        mixer_actions = (
            self._mixer_keyboard_ctrl.get_action_keys()
            if self._mixer_keyboard_ctrl
            else {a: v.get().lower() for a, v in self._mixer_action_vars.items()}
        )
        self._hotkeys_save_fn({
            "stem_slots": [{"key": k} for k in stem_keys],
            "pause_key": pause_key,
            "mixer_actions": mixer_actions,
        })
