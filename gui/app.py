"""
ConductorSBN – Main GUI Application

Sidebar navigation with:
  • Resizable sidebar/content split (drag the sash between them)
  • Per-view ⧉ pop-out buttons — detach any view into its own floating window
    while the main window continues to work independently
  • Live theme switching (full UI rebuild, fonts/textures/icons update instantly)
"""

import sys
import tkinter as tk
from tkinter import ttk

import customtkinter as ctk
from pygame import mixer

from gui.keyword_view import KeywordView
from gui.soundboard_view import SoundboardView
from gui.gesture_view import GestureView
from gui.effects_view import EffectsView
from gui.adaptive_mixer_view import AdaptiveMixerView
from gui.stems_view import StemsView
from gui.setup_view import SetupView
from gui.theme_manager import ThemeManager, open_theme_editor, set_theme_manager
from gui.widgets.textured_frame import TexturedFrame

from core.music_controller import create_music_controller, MusicBindingManager
from core.gesture_detector import GestureDetector, GestureEvent, HAS_MEDIAPIPE, StemHotkeyManager
from core.voice_effects import VoiceEffectsProcessor
import core.hotkeys_config as _hkcfg
from core.asset_manager import get_missing_assets
from core.dependency_manager import get_missing_stems_deps
from core.startup_checks import run_all_checks, has_critical, has_any_problem

try:
    from adaptive_mixer import (
        AdaptiveMixer, SceneManager,
        MixerGestureController, MixerKeyboardController,
    )
    _ADAPTIVE_MIXER_AVAILABLE = True
except ImportError as _e:
    print(f"[App] Adaptive mixer unavailable: {_e}")
    _ADAPTIVE_MIXER_AVAILABLE = False

CONFIG = "config/sound_config.yaml"

# Human-readable labels and default window sizes for each view
_VIEW_META = {
    "kw":       ("Keywords",       "800x560"),
    "sb":       ("Soundboard",     "1000x640"),
    "gestures": ("Gestures",       "1000x680"),
    "effects":  ("Voice FX",       "780x540"),
    "mixer":    ("Adaptive Mixer", "1100x720"),
    "stems":    ("YT → Stems",     "1050x720"),
    "setup":    ("Setup",          "1050x700"),
}


class ConductorApp(ctk.CTk):
    """Root application window with resizable sidebar + pop-out view support."""

    _ACTIVE_COLOR   = ("#3a7ebf", "#1f538d")
    _INACTIVE_COLOR = "transparent"

    # Popout indicator appended to sidebar button text when view is floating
    _POPOUT_MARKER = " ↗"

    def __init__(self, theme_manager: ThemeManager | None = None):
        super().__init__()
        self.title("ConductorSBN")
        self.geometry("1150x700")
        self.minsize(880, 500)

        self._theme_manager = theme_manager or ThemeManager()
        set_theme_manager(self._theme_manager)

        try:
            mixer.init()
            mixer.set_num_channels(32)
        except Exception as _e:
            print(f"[App] pygame mixer unavailable: {_e}")

        # ── Shared subsystems (live across UI rebuilds and pop-outs) ──
        self.music_controller = create_music_controller()
        import os as _os
        if _os.path.isdir("music"):
            self.music_controller.load_library("music/")
        else:
            print("[App] music/ directory not found — music library empty. Use Setup to download.")

        self.music_bindings = MusicBindingManager()
        self.effects_processor = VoiceEffectsProcessor()

        self.gesture_detector = GestureDetector(
            on_gesture=lambda e: self.after(0, lambda ev=e: self._handle_gesture(ev)),
            cooldown_seconds=1.0,
            on_volume_change=self._on_gesture_volume,
            use_push_to_detect=True,
        ) if HAS_MEDIAPIPE else _NoOpDetector()

        self._hotkeys_cfg = _hkcfg.load()

        self.adaptive_mixer       = None
        self._mixer_gesture_ctrl  = None
        self._mixer_keyboard_ctrl = None
        self._mixer_scene_mgr     = None
        if _ADAPTIVE_MIXER_AVAILABLE:
            self._init_adaptive_mixer()

        self._stem_hotkey_mgr = StemHotkeyManager(
            on_stem_toggle=lambda slot: self.after(
                0, lambda s=slot: self._on_stem_hotkey_toggle(s)
            ),
            on_pause_toggle=lambda: self.after(0, self._on_pause_hotkey),
            on_bare_key=lambda key: self.after(
                0, lambda k=key: self._sb_view.handle_bare_key(k)
            ),
            on_alt_press=lambda: self.after(0, self._sb_view.toggle_hotkeys),
        )
        for i, slot in enumerate(self._hotkeys_cfg.get("stem_slots", [])):
            key = slot.get("key", "")
            if key and i < 5:
                self._stem_hotkey_mgr.set_stem_key(i, key)
        pause = self._hotkeys_cfg.get("pause_key", "")
        if pause:
            self._stem_hotkey_mgr.set_pause_key(pause)

        # ── Pop-out state ──────────────────────────────────────────
        # Maps view_id -> CTkToplevel (windows that are currently floating)
        self._popouts: dict[str, ctk.CTkToplevel] = {}
        # Maps view_id -> the live view instance inside the popout
        self._popout_views: dict[str, ctk.CTkFrame] = {}

        # ── Root layout ────────────────────────────────────────────
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._paned: ttk.PanedWindow | None = None
        self._sidebar_frame = None
        self._content_frame = None
        self._current: str | None = None
        self._kb_binding_id = None

        self._setup_paned()
        self._build_sidebar()
        self._build_content()
        self._show_keywords()
        # Set initial sidebar width after first layout pass
        self.after(50, lambda: self._set_sash(185))

        self._rebind_keypress()
        self.bind_all("<Control-KeyPress>", self._on_mixer_ctrl_key, add="+")
        if self._mixer_keyboard_ctrl:
            self.bind_all("<KeyPress>", self._on_mixer_function_key, add="+")

        self.after(2000, self._update_gesture_status)
        self.after(500, self._poll_ptd_speech)
        self.after(300, self._check_setup_badge)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── PanedWindow (resizable split) ────────────────────────────

    def _setup_paned(self):
        """Create (or recreate) the horizontal PanedWindow that holds sidebar + content."""
        if self._paned is not None:
            self._paned.destroy()
            self._sidebar_frame = None
            self._content_frame = None

        self._apply_paned_style()
        self._paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        self._paned.grid(row=0, column=0, sticky="nsew")

    def _set_sash(self, pos: int = 185):
        """Set the sidebar/content sash to a pixel position (called after layout)."""
        try:
            self._paned.sashpos(0, pos)
        except Exception:
            pass

    def _apply_paned_style(self):
        """Style the PanedWindow sash to match the active theme."""
        tm = self._theme_manager
        bg    = tm.get_color("bg_secondary", "#1A1A1A")
        sash  = tm.get_color("accent_muted", "#444444")

        style = ttk.Style(self)
        try:
            style.configure("Conductor.TPanedwindow", background=bg)
            style.configure("Sash",
                            sashthickness=6,
                            sashpad=2,
                            background=sash,
                            bordercolor=sash,
                            handlesize=0)
        except Exception:
            pass

    # ── Sidebar ───────────────────────────────────────────────────

    def _build_sidebar(self):
        tm = self._theme_manager

        sidebar_bg = tm.get_color("bg_primary", "#1A1A1A")
        self._sidebar_frame = TexturedFrame(
            self._paned,
            texture_path=tm.get_texture_path("sidebar"),
            bg_color=sidebar_bg,
        )
        # Add sidebar first (left side); sash controls resize from here
        self._paned.add(self._sidebar_frame, weight=0)

        sb = self._sidebar_frame.overlay
        sb.grid_columnconfigure(0, weight=1)
        sb.grid_rowconfigure(8, weight=1)  # spacer row after all nav items

        # Title
        fg1 = tm.get_color("fg_primary", "#E8D5A3")
        ctk.CTkLabel(
            sb, text="ConductorSBN",
            font=tm.display_font or ctk.CTkFont(size=17, weight="bold"),
            text_color=fg1,
        ).grid(row=0, column=0, columnspan=2, padx=18, pady=(22, 18))

        body_bold = tm.body_bold_font or ctk.CTkFont(size=12, weight="bold")

        # Each nav row: [main button (fills width)] [⧉ pop-out]
        _nav = [
            (1, "\u2009 Keywords",       "keyword",    self._show_keywords,       "kw"),
            (2, "\u2009 Soundboard",     "soundboard", self._show_soundboard,     "sb"),
            (3, "\u2009 Gestures",       "gesture",    self._show_gestures,       "gestures"),
            (4, "\u2009 Voice FX",       "effects",    self._show_effects,        "effects"),
            (5, "\u2009 Adaptive Mixer", "mixer",      self._show_adaptive_mixer, "mixer"),
            (6, "\u2009 YT → Stems",     "soundboard", self._show_stems,          "stems"),
            (7, "\u2009 Setup",          "settings",   self._show_setup,          "setup"),
        ]

        self._nav_btns: dict[str, ctk.CTkButton] = {}

        for grid_row, label, icon_name, show_fn, view_id in _nav:
            row_f = ctk.CTkFrame(sb, fg_color="transparent")
            row_f.grid(row=grid_row, column=0, padx=10, pady=3, sticky="ew")
            row_f.grid_columnconfigure(0, weight=1)

            icon = tm.get_icon(icon_name, (16, 16))
            btn_kw: dict = dict(
                height=36, anchor="w", font=body_bold, command=show_fn,
                text_color=fg1,
            )
            if icon:
                btn_kw["image"] = icon
                btn_kw["compound"] = "left"

            # Mark if this view is currently popped out
            display_label = label
            if view_id in self._popouts:
                display_label = label + self._POPOUT_MARKER

            nav_btn = ctk.CTkButton(row_f, text=display_label, **btn_kw)
            nav_btn.grid(row=0, column=0, sticky="ew", padx=(0, 2))
            self._nav_btns[view_id] = nav_btn

            # Pop-out button (⧉)
            po_btn = ctk.CTkButton(
                row_f,
                text="⧉",
                width=26, height=36,
                font=ctk.CTkFont(size=11),
                fg_color="transparent",
                hover_color=tm.get_color("bg_tertiary", "gray25"),
                text_color=fg1,
                command=lambda vid=view_id: self._toggle_popout(vid),
            )
            po_btn.grid(row=0, column=1)

        # Convenience references for _switch_to / _rebuild_ui
        self._kw_btn      = self._nav_btns["kw"]
        self._sb_btn      = self._nav_btns["sb"]
        self._gesture_btn = self._nav_btns["gestures"]
        self._effects_btn = self._nav_btns["effects"]
        self._mixer_btn   = self._nav_btns["mixer"]
        self._stems_btn   = self._nav_btns["stems"]
        self._setup_btn   = self._nav_btns["setup"]

        # ── Theme section ──────────────────────────────────────────
        bord = tm.get_color("border", "gray30")
        ctk.CTkFrame(sb, height=1, fg_color=bord).grid(
            row=9, column=0, sticky="ew", padx=12, pady=(0, 6))

        small_font = tm.small_font or ctk.CTkFont(size=11)
        ctk.CTkLabel(
            sb, text="Theme:",
            font=small_font,
            text_color=tm.get_color("fg_secondary", "gray60"),
        ).grid(row=10, column=0, padx=18, pady=(0, 2), sticky="w")

        theme_row = ctk.CTkFrame(sb, fg_color="transparent")
        theme_row.grid(row=11, column=0, padx=10, pady=(0, 4), sticky="ew")
        theme_row.grid_columnconfigure(0, weight=1)

        self._theme_var = ctk.StringVar(value=self._theme_manager._current_name)
        self._theme_menu = ctk.CTkOptionMenu(
            theme_row,
            values=self._theme_manager.all_names(),
            variable=self._theme_var,
            width=118,
            font=ctk.CTkFont(size=10),
            command=self._on_theme_change,
        )
        self._theme_menu.grid(row=0, column=0, sticky="ew", padx=(0, 3))

        settings_icon = tm.get_icon("settings", (14, 14))
        edit_kw: dict = dict(width=26, height=26, font=ctk.CTkFont(size=11),
                             command=self._open_theme_editor)
        if settings_icon:
            edit_kw["image"] = settings_icon
            edit_kw["text"]  = ""
        else:
            edit_kw["text"] = "✏"
        ctk.CTkButton(theme_row, **edit_kw).grid(row=0, column=1)

        self._theme_notify_lbl = ctk.CTkLabel(
            sb, text="", font=ctk.CTkFont(size=9), text_color="orange",
        )
        self._theme_notify_lbl.grid(row=12, column=0, padx=12, pady=(0, 12))

    # ── Content area ──────────────────────────────────────────────

    def _build_content(self):
        """Build (or rebuild) all docked views inside the content frame."""
        if self._content_frame is not None:
            try:
                for v in self._all_views:
                    v.deactivate()
            except AttributeError:
                pass
            self._content_frame.destroy()

        # Content frame goes into the paned window (right side)
        self._content_frame = ctk.CTkFrame(self._paned, fg_color="transparent")
        self._paned.add(self._content_frame, weight=1)
        self._content_frame.grid_columnconfigure(0, weight=1)
        self._content_frame.grid_rowconfigure(0, weight=1)

        # Instantiate all docked views
        self._kw_view      = self._create_view("kw",       self._content_frame)
        self._sb_view      = self._create_view("sb",       self._content_frame)
        self._gesture_view = self._create_view("gestures", self._content_frame)
        self._effects_view = self._create_view("effects",  self._content_frame)
        self._mixer_view   = self._create_view("mixer",    self._content_frame)
        self._stems_view   = self._create_view("stems",    self._content_frame)
        self._setup_view   = self._create_view("setup",    self._content_frame)

        if self._mixer_gesture_ctrl:
            self._mixer_gesture_ctrl.set_view(self._mixer_view)

        self._all_views = [
            self._kw_view, self._sb_view,
            self._gesture_view, self._effects_view,
            self._mixer_view, self._stems_view, self._setup_view,
        ]
        self._all_btns = [
            self._kw_btn, self._sb_btn,
            self._gesture_btn, self._effects_btn,
            self._mixer_btn, self._stems_btn, self._setup_btn,
        ]

    # ── View factory ──────────────────────────────────────────────

    def _create_view(self, view_id: str, parent) -> ctk.CTkFrame:
        """
        Instantiate a fresh view for the given view_id inside parent.
        All subsystem objects are shared by reference, so state stays in sync.
        """
        if view_id == "kw":
            return KeywordView(parent, CONFIG)

        elif view_id == "sb":
            return SoundboardView(
                parent, CONFIG,
                music_controller=self.music_controller,
                music_bindings=self.music_bindings,
            )

        elif view_id == "gestures":
            return GestureView(
                parent,
                self.gesture_detector,
                dispatch_fn=self._handle_gesture_action,
                mixer_gesture_ctrl=self._mixer_gesture_ctrl,
                stem_hotkey_mgr=self._stem_hotkey_mgr,
                mixer_keyboard_ctrl=self._mixer_keyboard_ctrl,
                hotkeys_save_fn=_hkcfg.save,
            )

        elif view_id == "effects":
            return EffectsView(parent, self.effects_processor)

        elif view_id == "mixer":
            return AdaptiveMixerView(
                parent,
                mixer=self.adaptive_mixer,
                scene_manager=self._mixer_scene_mgr or _NoOpSceneManager(),
                music_controller=self.music_controller,
                music_bindings=self.music_bindings,
            )

        elif view_id == "stems":
            return StemsView(parent)

        elif view_id == "setup":
            return SetupView(parent)

        raise ValueError(f"Unknown view_id: {view_id!r}")

    # ── Pop-out management ────────────────────────────────────────

    def _toggle_popout(self, view_id: str):
        """Pop a view out to a floating window, or bring it back if already floating."""
        if view_id in self._popouts:
            self._close_popout(view_id)
        else:
            self._open_popout(view_id)

    def _open_popout(self, view_id: str):
        """Detach view_id into a floating CTkToplevel window."""
        label, geometry = _VIEW_META.get(view_id, (view_id.title(), "900x600"))

        win = ctk.CTkToplevel(self)
        win.title(f"ConductorSBN — {label}")
        win.geometry(geometry)
        win.minsize(500, 380)

        # Apply same appearance mode as main window
        # (CTK Toplevel inherits appearance automatically)

        # Create a fresh view inside the floating window
        view = self._create_view(view_id, win)
        view.pack(fill="both", expand=True, padx=6, pady=6)

        # Wire the mixer gesture controller to this view if it's the mixer
        if view_id == "mixer" and self._mixer_gesture_ctrl:
            self._mixer_gesture_ctrl.set_view(view)

        # Activate it
        try:
            view.activate()
        except Exception:
            pass

        self._popouts[view_id] = win
        self._popout_views[view_id] = view

        # Handle close — return view to docked state
        win.protocol("WM_DELETE_WINDOW", lambda: self._close_popout(view_id))

        # Update sidebar button to show floating indicator
        if view_id in self._nav_btns:
            btn = self._nav_btns[view_id]
            try:
                current_text = btn.cget("text")
                if self._POPOUT_MARKER not in current_text:
                    btn.configure(text=current_text + self._POPOUT_MARKER)
            except Exception:
                pass

        # If this view was the active docked view, switch the main window
        # to the next available docked view
        if self._current == view_id:
            self._current = None
            self._switch_to_next_docked(exclude=view_id)

    def _close_popout(self, view_id: str):
        """Close the floating window for view_id and restore the sidebar indicator."""
        win  = self._popouts.pop(view_id, None)
        view = self._popout_views.pop(view_id, None)

        if view:
            try:
                view.deactivate()
            except Exception:
                pass

        if win:
            # If the mixer gesture ctrl was pointing at the popout view, restore it
            if view_id == "mixer" and self._mixer_gesture_ctrl:
                self._mixer_gesture_ctrl.set_view(self._mixer_view)
            win.destroy()

        # Remove floating indicator from sidebar button
        if view_id in self._nav_btns:
            btn = self._nav_btns[view_id]
            try:
                current_text = btn.cget("text")
                btn.configure(text=current_text.replace(self._POPOUT_MARKER, ""))
            except Exception:
                pass

    def _switch_to_next_docked(self, exclude: str = ""):
        """Switch the main window to the first docked (non-popped-out) view."""
        order = ["kw", "sb", "gestures", "effects", "mixer", "stems", "setup"]
        show_fns = {
            "kw":       self._show_keywords,
            "sb":       self._show_soundboard,
            "gestures": self._show_gestures,
            "effects":  self._show_effects,
            "mixer":    self._show_adaptive_mixer,
            "stems":    self._show_stems,
            "setup":    self._show_setup,
        }
        for vid in order:
            if vid != exclude and vid not in self._popouts:
                show_fns[vid]()
                return

    # ── Theme switching ───────────────────────────────────────────

    def _on_theme_change(self, name: str):
        self._theme_manager.apply(name)
        self._theme_manager.save_theme_preference(name)
        prev_view = self._current
        self._current = None
        self._rebuild_ui(prev_view)

    def _rebind_keypress(self):
        # Bind once via a lambda so theme rebuilds don't accumulate stale bindings.
        # The lambda always routes to the current self._sb_view at call time.
        if self._kb_binding_id is not None:
            return
        self._kb_binding_id = self.bind_all(
            "<KeyPress>", lambda e: self._sb_view._on_key(e), add="+"
        )

    def _rebuild_ui(self, restore_view: str | None = None):
        """Full UI rebuild: recreate PanedWindow, sidebar, and all docked views."""
        # Close all pop-out windows cleanly before rebuild
        for vid in list(self._popouts.keys()):
            self._close_popout(vid)

        self._apply_paned_style()
        self._setup_paned()
        self._build_sidebar()
        self._build_content()
        self._rebind_keypress()
        self.after(50, lambda: self._set_sash(185))

        _view_map = {
            "kw":       self._show_keywords,
            "sb":       self._show_soundboard,
            "gestures": self._show_gestures,
            "effects":  self._show_effects,
            "mixer":    self._show_adaptive_mixer,
            "stems":    self._show_stems,
            "setup":    self._show_setup,
        }
        _view_map.get(restore_view, self._show_keywords)()

        self._theme_menu.configure(values=self._theme_manager.all_names())
        self._theme_var.set(self._theme_manager._current_name)

    def _open_theme_editor(self):
        open_theme_editor(self, self._theme_manager,
                          on_apply=lambda name: self._on_theme_change(name))

    # ── Navigation ────────────────────────────────────────────────

    def _switch_to(self, view_id: str, view, btn):
        # If the target is currently floating, just focus its window instead
        if view_id in self._popouts:
            try:
                self._popouts[view_id].focus()
                self._popouts[view_id].lift()
            except Exception:
                pass
            return

        if self._current == view_id:
            return

        for v in self._all_views:
            try:
                v.deactivate()
            except Exception:
                pass
            v.grid_forget()

        self._current = view_id
        view.grid(row=0, column=0, sticky="nsew")
        try:
            view.activate()
        except Exception:
            pass

        for b in self._all_btns:
            b.configure(fg_color=self._INACTIVE_COLOR)
        btn.configure(fg_color=self._ACTIVE_COLOR)

    def _show_keywords(self):
        self._kw_view.reload()
        self._switch_to("kw", self._kw_view, self._kw_btn)

    def _show_soundboard(self):
        self._switch_to("sb", self._sb_view, self._sb_btn)
        if "sb" not in self._popouts:
            self._sb_view.activate()

    def _show_gestures(self):
        self._switch_to("gestures", self._gesture_view, self._gesture_btn)

    def _show_effects(self):
        self._switch_to("effects", self._effects_view, self._effects_btn)

    def _show_adaptive_mixer(self):
        self._switch_to("mixer", self._mixer_view, self._mixer_btn)

    def _show_stems(self):
        self._switch_to("stems", self._stems_view, self._stems_btn)

    def _show_setup(self):
        self._switch_to("setup", self._setup_view, self._setup_btn)

    def _check_setup_badge(self):
        """
        On startup, badge the Setup sidebar button if anything needs attention.
        Shows an amber ● indicator next to the label when packages or assets are missing.
        """
        try:
            missing_assets = get_missing_assets()
            missing_pkgs   = get_missing_stems_deps()
            if missing_assets or missing_pkgs:
                btn = self._nav_btns.get("setup")
                if btn:
                    try:
                        current = btn.cget("text")
                        if "●" not in current:
                            btn.configure(text=current + "  ●", text_color="#ffc107")
                    except Exception:
                        pass
        except Exception:
            pass

    # ── Adaptive Mixer init ───────────────────────────────────────

    def _init_adaptive_mixer(self):
        try:
            import yaml as _yaml
            try:
                with open("config/mixer_config.yaml", "r") as _f:
                    _mcfg = _yaml.safe_load(_f)
                library_path = _mcfg.get("library_path", "assets/music/scenes")
            except Exception:
                library_path = "assets/music/scenes"

            self.adaptive_mixer       = AdaptiveMixer()
            self._mixer_scene_mgr     = SceneManager(library_path)
            self._mixer_gesture_ctrl  = MixerGestureController(self.adaptive_mixer)
            self._mixer_gesture_ctrl.set_stem_combo_targets(
                ["bass", "drums", "guitar", "other", "piano"]
            )
            self._mixer_keyboard_ctrl = MixerKeyboardController(
                self.adaptive_mixer,
                action_keys=self._hotkeys_cfg.get("mixer_actions"),
            )
            self._mixer_keyboard_ctrl.set_available_scenes(
                self._mixer_scene_mgr.get_scene_paths()
            )
        except Exception as e:
            print(f"[App] Adaptive mixer init failed: {e}")
            self.adaptive_mixer       = None
            self._mixer_scene_mgr     = None
            self._mixer_gesture_ctrl  = None
            self._mixer_keyboard_ctrl = None

    # ── Ctrl key handler ─────────────────────────────────────────

    def _on_mixer_ctrl_key(self, event):
        import tkinter as _tk
        if isinstance(event.widget, _tk.Entry):
            try:
                if str(event.widget.cget("state")) == "normal":
                    return
            except Exception:
                return

        key = event.keysym.lower()
        if self._stem_hotkey_mgr:
            stem_keys = self._stem_hotkey_mgr.get_stem_keys()
            if key in stem_keys:
                self._on_stem_hotkey_toggle(stem_keys.index(key))
                return
            if key == self._stem_hotkey_mgr.get_pause_key():
                self._on_pause_hotkey()
                return

        if self._mixer_keyboard_ctrl:
            self._mixer_keyboard_ctrl.handle_ctrl_key(event.keysym)

    def _on_mixer_function_key(self, event):
        if self._mixer_keyboard_ctrl and event.keysym.upper().startswith("F"):
            if event.keysym.upper()[1:].isdigit():
                self._mixer_keyboard_ctrl.handle_function_key(event.keysym)

    # ── Gesture dispatcher ────────────────────────────────────────

    def _handle_gesture(self, event: GestureEvent):
        if self._mixer_gesture_ctrl:
            self._mixer_gesture_ctrl.process_gesture(
                event.gesture.name, event.confidence
            )
        if self.adaptive_mixer:
            self._handle_mixer_action(event.action)

    def _update_gesture_status(self):
        # Update both the docked view and any floating mixer view
        for mv in [
            getattr(self, "_mixer_view", None),
            self._popout_views.get("mixer"),
        ]:
            if mv is not None:
                try:
                    mv.set_gesture_active(self.gesture_detector.is_running)
                except Exception:
                    pass
        self.after(2000, self._update_gesture_status)

    def _handle_mixer_action(self, action: str):
        if action == "fade_in":
            from core.music_controller import PlaybackState
            if self.music_controller.get_state() != PlaybackState.STOPPED:
                self.music_controller.resume()
                self.music_controller.fade_in()
            if self.adaptive_mixer:
                self.adaptive_mixer.set_master_volume(1.0)
            self.gesture_detector.sync_rotation_volume(self.music_controller.get_volume())
            if self._mixer_gesture_ctrl:
                self._mixer_gesture_ctrl._notify_view()

        elif action == "fade_out":
            self.music_controller.fade_out()
            mixer.fadeout(2000)
            if self.adaptive_mixer:
                self.adaptive_mixer.set_master_volume(0.0)
            self.gesture_detector.sync_rotation_volume(0.0)
            if self._mixer_gesture_ctrl:
                self._mixer_gesture_ctrl._notify_view()

        elif action == "bpm_up" and self._mixer_gesture_ctrl:
            self._mixer_gesture_ctrl.handle_bpm_up()

        elif "_stem_" in action and self._mixer_gesture_ctrl:
            parts = action.split("_stem_")
            if len(parts) == 2:
                self._mixer_gesture_ctrl.handle_stem_direction(parts[0], parts[1])

    def _on_gesture_volume(self, volume: float):
        self.music_controller.set_volume(volume)
        if self.adaptive_mixer:
            self.adaptive_mixer.set_master_volume(volume)

    def _on_gesture_bpm_up(self):
        if self._mixer_gesture_ctrl:
            self._mixer_gesture_ctrl.handle_bpm_up()

    # ── Stem hotkey callbacks ─────────────────────────────────────

    def _on_stem_hotkey_toggle(self, slot: int):
        _FINGERS = ["index", "middle", "ring", "pinky", "thumb"]
        if slot >= len(_FINGERS):
            return
        finger = _FINGERS[slot]
        if self.adaptive_mixer and self._mixer_gesture_ctrl:
            targets = self._mixer_gesture_ctrl._stem_combo_targets
            stem_id = targets[slot] if slot < len(targets) else ""
            if stem_id:
                status     = self.adaptive_mixer.get_stem_status()
                is_audible = status.get(stem_id, {}).get("is_audible", False)
                self._handle_mixer_action(
                    f"{finger}_stem_{'down' if is_audible else 'up'}"
                )
                return
        print(f"[Hotkey] Ctrl+stem slot {slot} — no stem assigned or mixer not loaded")

    def _on_pause_hotkey(self):
        from core.music_controller import PlaybackState
        state = self.music_controller.get_state()
        if state == PlaybackState.PLAYING:
            self.music_controller.pause()
        elif state == PlaybackState.PAUSED:
            self.music_controller.resume()

    def _poll_ptd_speech(self):
        try:
            self._sb_view.set_ptd_speech(self.gesture_detector.ptd_speech_active)
        except Exception:
            pass
        # Also update floating soundboard if open
        floating_sb = self._popout_views.get("sb")
        if floating_sb is not None:
            try:
                floating_sb.set_ptd_speech(self.gesture_detector.ptd_speech_active)
            except Exception:
                pass
        self.after(500, self._poll_ptd_speech)

    def _handle_gesture_action(self, action: str):
        if action == "cut_all":
            mixer.stop()

    def handle_music_voice_command(self, action: str):
        mc = self.music_controller
        _cmds = {
            "resume": mc.resume, "pause": mc.pause, "stop": mc.stop,
            "next": mc.play_next, "previous": mc.play_previous,
            "fade_in": mc.fade_in, "fade_out": mc.fade_out,
        }
        if action in _cmds:
            _cmds[action]()

    def handle_effect_voice_command(self, preset_name: str):
        from core.voice_effects import EffectPreset
        try:
            self.effects_processor.set_preset(EffectPreset[preset_name.upper()])
        except KeyError:
            pass

    def _on_close(self):
        # Close all floating windows cleanly
        for vid in list(self._popouts.keys()):
            self._close_popout(vid)
        self.gesture_detector.stop()
        self._stem_hotkey_mgr.stop()
        self.destroy()

    def destroy(self):
        if self.adaptive_mixer:
            try:
                self.adaptive_mixer.cleanup()
            except Exception:
                pass
        super().destroy()


# ── Placeholder stubs ─────────────────────────────────────────────────────────

class _NoOpSceneManager:
    def scan(self): pass
    def get_scene_list(self): return []
    def get_scene_paths(self): return []


class _NoOpDetector:
    is_running         = False
    camera_index       = 0
    cooldown_seconds   = 1.0
    frame_callback     = None
    ptd_gesture_active = True
    ptd_speech_active  = True

    def start(self): pass
    def stop(self): pass
    def sync_rotation_volume(self, v: float): pass


# ── Entry point ───────────────────────────────────────────────────────────────

def _show_startup_dialog(results) -> bool:
    """Show startup check results dialog. Returns False if user cancelled (quit)."""
    lines = []
    for r in results:
        icon = {"OK": "\u2713", "WARNING": "\u26a0", "CRITICAL": "\u2717"}[r.severity.name]
        lines.append(f"{icon}  {r.name}: {r.message}")
        if r.detail:
            for dl in r.detail.splitlines():
                lines.append(f"       {dl}")
    body    = "\n".join(lines)
    is_crit = has_critical(results)
    title   = "ConductorSBN \u2014 Setup Issue Detected" if is_crit else "ConductorSBN \u2014 Startup Warning"
    header  = "Critical issues were found:\n\n" if is_crit else "Minor issues were found:\n\n"
    _root   = tk.Tk()
    _root.withdraw()
    _root.attributes("-topmost", True)
    ok = tk.messagebox.askokcancel(title, header + body, parent=_root)
    _root.destroy()
    return bool(ok)


def main():
    # Register static-ffmpeg binaries on PATH if system ffmpeg is absent.
    # This is a no-op when system ffmpeg is present or static-ffmpeg not installed.
    try:
        from core.dependency_manager import ensure_static_ffmpeg
        ensure_static_ffmpeg()
    except Exception:
        pass

    # Startup health checks — frozen exe only; skip in dev for fast iteration.
    # Torch probe result is cached (24h TTL) so it doesn't block every launch.
    if getattr(sys, "frozen", False):
        try:
            results = run_all_checks()
            if has_any_problem(results):
                if not _show_startup_dialog(results):
                    return  # user cancelled / closed dialog
        except Exception as _exc:
            try:
                from core.app_logger import get_logger
                get_logger().warning("Startup check failed (non-fatal): %s", _exc)
            except Exception:
                pass

    theme_manager = ThemeManager()
    theme_manager.apply(theme_manager.load_saved_theme_name())

    app = ConductorApp(theme_manager=theme_manager)
    app.mainloop()
