"""
ConductorSBN – Main GUI Application
Provides a sidebar to switch between views: Keywords, Soundboard,
Gestures, Voice FX, and Adaptive Mixer.
"""

import customtkinter as ctk
from pygame import mixer

from gui.keyword_view import KeywordView
from gui.soundboard_view import SoundboardView
from gui.gesture_view import GestureView
from gui.effects_view import EffectsView
from gui.adaptive_mixer_view import AdaptiveMixerView
from gui.theme_manager import ThemeManager, open_theme_editor

from core.music_controller import create_music_controller, MusicBindingManager
from core.gesture_detector import GestureDetector, GestureEvent, HAS_MEDIAPIPE, StemHotkeyManager
from core.voice_effects import VoiceEffectsProcessor

# Adaptive mixer — optional, gracefully disabled if dependencies missing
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


class ConductorApp(ctk.CTk):
    """Root application window with sidebar navigation."""

    _ACTIVE_COLOR = ("#3a7ebf", "#1f538d")
    _INACTIVE_COLOR = "transparent"

    def __init__(self, theme_manager: ThemeManager | None = None):
        super().__init__()
        self.title("ConductorSBN")
        self.geometry("1150x700")
        self.minsize(920, 520)

        self._theme_manager = theme_manager or ThemeManager()

        mixer.init()
        mixer.set_num_channels(32)

        # ── Shared subsystems ──────────────────────────────────────
        self.music_controller = create_music_controller()
        self.music_controller.load_library("music/")

        self.music_bindings = MusicBindingManager()

        self.effects_processor = VoiceEffectsProcessor()

        self.gesture_detector = GestureDetector(
            on_gesture=lambda e: self.after(0, lambda ev=e: self._handle_gesture(ev)),
            cooldown_seconds=1.0,
            on_volume_change=self._on_gesture_volume,
            # on_bpm_up=self._on_gesture_bpm_up,  # BPM flick shelved
            use_push_to_detect=True,
        ) if HAS_MEDIAPIPE else _NoOpDetector()

        # ── Adaptive Mixer ─────────────────────────────────────────
        self.adaptive_mixer = None
        self._mixer_gesture_ctrl = None
        self._mixer_keyboard_ctrl = None
        if _ADAPTIVE_MIXER_AVAILABLE:
            self._init_adaptive_mixer()

        # ── Stem hotkey manager (Ctrl+key combos + global bare keys) ──────────
        # Callbacks use self.after(0, ...) to route from the pynput thread to main.
        # on_bare_key fires for every key press without Ctrl — enables soundboard
        # hotkeys and music-track keys to work even when the window is not focused.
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

        # ── Layout ─────────────────────────────────────────────────
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_sidebar()
        self._build_content()

        self._current: str | None = None
        self._show_keywords()

        # Global hotkey bindings — use bind_all so they fire regardless of which
        # child widget (including CTkScrollableFrame canvas) has keyboard focus.
        self.bind_all("<KeyPress>", self._sb_view._on_key, add="+")
        self.bind_all("<Control-KeyPress>", self._on_mixer_ctrl_key, add="+")
        if self._mixer_keyboard_ctrl:
            self.bind_all("<KeyPress>", self._on_mixer_function_key, add="+")

        # Start gesture status poller
        self.after(2000, self._update_gesture_status)
        # Start PTD speech key poller (checks every 100ms)
        self.after(500, self._poll_ptd_speech)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── Sidebar ───────────────────────────────────────────────────
    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=185, corner_radius=0,
                          fg_color=("gray88", "gray14"))
        sb.grid(row=0, column=0, sticky="nsew")
        sb.grid_propagate(False)
        sb.grid_rowconfigure(6, weight=1)

        ctk.CTkLabel(
            sb, text="ConductorSBN",
            font=ctk.CTkFont(size=17, weight="bold"),
        ).grid(row=0, column=0, padx=18, pady=(26, 24))

        self._kw_btn = ctk.CTkButton(
            sb, text="\U0001F3B5  Keywords", width=155, height=38,
            anchor="w", command=self._show_keywords,
        )
        self._kw_btn.grid(row=1, column=0, padx=15, pady=4)

        self._sb_btn = ctk.CTkButton(
            sb, text="\U0001F3B9  Soundboard", width=155, height=38,
            anchor="w", command=self._show_soundboard,
        )
        self._sb_btn.grid(row=2, column=0, padx=15, pady=4)

        self._gesture_btn = ctk.CTkButton(
            sb, text="\U0001F44B  Gestures", width=155, height=38,
            anchor="w", command=self._show_gestures,
        )
        self._gesture_btn.grid(row=3, column=0, padx=15, pady=4)

        self._effects_btn = ctk.CTkButton(
            sb, text="\U0001F3A4  Voice FX", width=155, height=38,
            anchor="w", command=self._show_effects,
        )
        self._effects_btn.grid(row=4, column=0, padx=15, pady=4)

        self._mixer_btn = ctk.CTkButton(
            sb, text="\U0001F3BC  Adaptive Mixer", width=155, height=38,
            anchor="w", command=self._show_adaptive_mixer,
        )
        self._mixer_btn.grid(row=5, column=0, padx=15, pady=4)

        # ── Theme section at bottom ────────────────────────────────
        theme_sep = ctk.CTkFrame(sb, height=1, fg_color=("gray75", "gray30"))
        theme_sep.grid(row=7, column=0, sticky="ew", padx=12, pady=(0, 6))

        ctk.CTkLabel(
            sb, text="Theme:",
            font=ctk.CTkFont(size=11),
        ).grid(row=8, column=0, padx=18, pady=(0, 2), sticky="w")

        theme_row = ctk.CTkFrame(sb, fg_color="transparent")
        theme_row.grid(row=9, column=0, padx=10, pady=(0, 4), sticky="ew")
        theme_row.grid_columnconfigure(0, weight=1)

        self._theme_var = ctk.StringVar(value=self._theme_manager._current_name)
        self._theme_menu = ctk.CTkOptionMenu(
            theme_row,
            values=self._theme_manager.all_names(),
            variable=self._theme_var,
            width=122,
            font=ctk.CTkFont(size=10),
            command=self._on_theme_change,
        )
        self._theme_menu.grid(row=0, column=0, sticky="ew", padx=(0, 3))

        ctk.CTkButton(
            theme_row, text="✏", width=28, height=26,
            font=ctk.CTkFont(size=12),
            command=self._open_theme_editor,
        ).grid(row=0, column=1)

        # Notification label (hidden until theme change)
        self._theme_notify_lbl = ctk.CTkLabel(
            sb, text="",
            font=ctk.CTkFont(size=9),
            text_color="orange",
        )
        self._theme_notify_lbl.grid(row=10, column=0, padx=12, pady=(0, 12))

    def _on_theme_change(self, name: str):
        self._theme_manager.apply(name)
        self._theme_manager.save_theme_preference(name)
        self._theme_notify_lbl.configure(text="Restart for full effect")
        self.after(3000, lambda: self._theme_notify_lbl.configure(text=""))

    def _open_theme_editor(self):
        def on_apply(name: str):
            # Refresh option menu values (user may have added a new theme)
            self._theme_menu.configure(values=self._theme_manager.all_names())
            self._theme_var.set(name)
            self._on_theme_change(name)

        open_theme_editor(self, self._theme_manager, on_apply)

    # ── Content area ──────────────────────────────────────────────
    def _build_content(self):
        self._content = ctk.CTkFrame(self, fg_color="transparent")
        self._content.grid(row=0, column=1, sticky="nsew", padx=6, pady=6)
        self._content.grid_columnconfigure(0, weight=1)
        self._content.grid_rowconfigure(0, weight=1)

        self._kw_view = KeywordView(self._content, CONFIG)
        self._sb_view = SoundboardView(
            self._content, CONFIG,
            music_controller=self.music_controller,
            music_bindings=self.music_bindings,
        )
        self._gesture_view = GestureView(
            self._content,
            self.gesture_detector,
            dispatch_fn=self._handle_gesture_action,
            mixer_gesture_ctrl=self._mixer_gesture_ctrl,
            stem_hotkey_mgr=self._stem_hotkey_mgr,
        )
        self._effects_view = EffectsView(
            self._content,
            self.effects_processor,
        )

        # Adaptive Mixer view — always created; shows "unavailable" state if mixer is None
        self._mixer_view = AdaptiveMixerView(
            self._content,
            mixer=self.adaptive_mixer,
            scene_manager=getattr(self, "_mixer_scene_mgr", None) or _NoOpSceneManager(),
            music_controller=self.music_controller,
            music_bindings=self.music_bindings,
        )
        # Wire bidirectional gesture ↔ GUI sync
        if self._mixer_gesture_ctrl:
            self._mixer_gesture_ctrl.set_view(self._mixer_view)

        self._all_views = [
            self._kw_view, self._sb_view,
            self._gesture_view, self._effects_view, self._mixer_view,
        ]
        self._all_btns = [
            self._kw_btn, self._sb_btn,
            self._gesture_btn, self._effects_btn, self._mixer_btn,
        ]

    # ── Navigation ────────────────────────────────────────────────
    def _switch_to(self, view_id: str, view, btn):
        if self._current == view_id:
            return
        # Deactivate current view
        for v in self._all_views:
            try:
                v.deactivate()
            except Exception:
                pass
            v.grid_forget()
        # Activate new view
        self._current = view_id
        view.grid(row=0, column=0, sticky="nsew")
        try:
            view.activate()
        except Exception:
            pass
        # Update button highlights
        for b in self._all_btns:
            b.configure(fg_color=self._INACTIVE_COLOR)
        btn.configure(fg_color=self._ACTIVE_COLOR)

    def _show_keywords(self):
        self._kw_view.reload()
        self._switch_to("kw", self._kw_view, self._kw_btn)

    def _show_soundboard(self):
        self._switch_to("sb", self._sb_view, self._sb_btn)
        self._sb_view.activate()

    def _show_gestures(self):
        self._switch_to("gestures", self._gesture_view, self._gesture_btn)

    def _show_effects(self):
        self._switch_to("effects", self._effects_view, self._effects_btn)

    def _show_adaptive_mixer(self):
        self._switch_to("mixer", self._mixer_view, self._mixer_btn)

    # ── Adaptive Mixer init ───────────────────────────────────────
    def _init_adaptive_mixer(self):
        """Initialize the adaptive mixer subsystem."""
        try:
            import yaml as _yaml
            try:
                with open("config/mixer_config.yaml", "r") as _f:
                    _mcfg = _yaml.safe_load(_f)
                library_path = _mcfg.get("library_path", "assets/music/scenes")
            except Exception:
                library_path = "assets/music/scenes"

            self.adaptive_mixer = AdaptiveMixer()
            self._mixer_scene_mgr = SceneManager(library_path)
            self._mixer_gesture_ctrl = MixerGestureController(self.adaptive_mixer)
            # Seed default stem names (index=bass, middle=drums, ring=guitar, pinky=other, thumb=piano)
            self._mixer_gesture_ctrl.set_stem_combo_targets(
                ["bass", "drums", "guitar", "other", "piano"]
            )
            self._mixer_keyboard_ctrl = MixerKeyboardController(self.adaptive_mixer)
            self._mixer_keyboard_ctrl.set_available_scenes(
                self._mixer_scene_mgr.get_scene_paths()
            )
        except Exception as e:
            print(f"[App] Adaptive mixer init failed: {e}")
            self.adaptive_mixer = None
            self._mixer_scene_mgr = None
            self._mixer_gesture_ctrl = None
            self._mixer_keyboard_ctrl = None

    def _on_mixer_ctrl_key(self, event):
        """Handle Ctrl+key presses — routes to stem hotkeys and mixer controller."""
        # Skip if an Entry widget has focus (user is typing, not triggering hotkeys)
        import tkinter as _tk
        if isinstance(event.widget, _tk.Entry):
            return

        key = event.keysym.lower()

        # Stem slot hotkeys (Ctrl+Q/W/E/R/T by default, or whatever the user set)
        if self._stem_hotkey_mgr:
            stem_keys = self._stem_hotkey_mgr.get_stem_keys()
            if key in stem_keys:
                self._on_stem_hotkey_toggle(stem_keys.index(key))
                return
            if key == self._stem_hotkey_mgr.get_pause_key():
                self._on_pause_hotkey()
                return

        # Numeric/arrow/space keys → adaptive mixer controller
        if self._mixer_keyboard_ctrl:
            self._mixer_keyboard_ctrl.handle_ctrl_key(event.keysym)

    def _on_mixer_function_key(self, event):
        """Handle function key presses for scene loading."""
        if self._mixer_keyboard_ctrl and event.keysym.upper().startswith("F"):
            keysym = event.keysym.upper()
            if keysym[1:].isdigit():
                self._mixer_keyboard_ctrl.handle_function_key(event.keysym)

    # ── Gesture dispatcher ────────────────────────────────────────
    def _handle_gesture(self, event: GestureEvent):
        """Central gesture dispatcher — runs on main thread."""
        if self._mixer_gesture_ctrl:
            self._mixer_gesture_ctrl.process_gesture(
                event.gesture.name, event.confidence
            )
        if self.adaptive_mixer:
            self._handle_mixer_action(event.action)

    def _update_gesture_status(self):
        """Push gesture detector on/off state to the mixer view status bar."""
        if hasattr(self, "_mixer_view"):
            try:
                self._mixer_view.set_gesture_active(self.gesture_detector.is_running)
            except Exception:
                pass
        self.after(2000, self._update_gesture_status)

    def _handle_mixer_action(self, action: str):
        """Route a gesture action to all audio pipelines."""
        print(f"[App] gesture action: {action}")

        if action == "fade_in":
            # Only resume/fade if music was already playing or paused —
            # never auto-start music that was never played by the user.
            from core.music_controller import PlaybackState
            mc_state = self.music_controller.get_state()
            if mc_state != PlaybackState.STOPPED:
                self.music_controller.resume()
                self.music_controller.fade_in()
            # Restore adaptive mixer volume
            if self.adaptive_mixer:
                self.adaptive_mixer.set_master_volume(1.0)
            # Sync rotation baseline so it doesn't fight the restored volume
            target_vol = self.music_controller.get_volume()
            self.gesture_detector.sync_rotation_volume(target_vol)
            if self._mixer_gesture_ctrl:
                self._mixer_gesture_ctrl._notify_view()

        elif action == "fade_out":
            # Fade out pygame music and all soundboard channels
            self.music_controller.fade_out()
            mixer.fadeout(2000)
            # Silence adaptive mixer
            if self.adaptive_mixer:
                self.adaptive_mixer.set_master_volume(0.0)
            # Sync rotation baseline to 0 so it doesn't fight the silence
            self.gesture_detector.sync_rotation_volume(0.0)
            if self._mixer_gesture_ctrl:
                self._mixer_gesture_ctrl._notify_view()

        elif action == "bpm_up" and self._mixer_gesture_ctrl:
            self._mixer_gesture_ctrl.handle_bpm_up()

        elif "_stem_" in action and self._mixer_gesture_ctrl:
            # e.g. "index_stem_up" → finger="index", direction="up"
            parts = action.split("_stem_")
            if len(parts) == 2:
                self._mixer_gesture_ctrl.handle_stem_direction(parts[0], parts[1])

    # ── Continuous gesture handlers ───────────────────────────────────────────

    def _on_gesture_volume(self, volume: float):
        """Called from detector thread — update all audio pipelines (thread-safe)."""
        # Route to pygame music (volume is stored and applied if playing/paused)
        self.music_controller.set_volume(volume)
        # Route to adaptive mixer
        if self.adaptive_mixer:
            self.adaptive_mixer.set_master_volume(volume)

    def _on_gesture_bpm_up(self):
        """Called from detector thread — raise BPM (thread-safe clock access)."""
        if self._mixer_gesture_ctrl:
            self._mixer_gesture_ctrl.handle_bpm_up()

    # ── Stem hotkey callbacks ─────────────────────────────────────
    def _on_stem_hotkey_toggle(self, slot: int):
        """
        Toggle a stem on/off via Ctrl+key. Checks current state and fires
        the appropriate stem_up or stem_down action.
        Runs on main thread (routed via self.after).
        """
        _FINGER_NAMES = ["index", "middle", "ring", "pinky", "thumb"]
        if slot >= len(_FINGER_NAMES):
            return
        finger = _FINGER_NAMES[slot]

        # Determine current state from the adaptive mixer
        if self.adaptive_mixer and self._mixer_gesture_ctrl:
            stem_id = (
                self._mixer_gesture_ctrl._stem_combo_targets[slot]
                if slot < len(self._mixer_gesture_ctrl._stem_combo_targets)
                else ""
            )
            if stem_id:
                status = self.adaptive_mixer.get_stem_status()
                is_audible = status.get(stem_id, {}).get("is_audible", False)
                direction = "down" if is_audible else "up"
                self._handle_mixer_action(f"{finger}_stem_{direction}")
                print(f"[Hotkey] Ctrl+stem {finger} → {direction} (stem: {stem_id})")
                return
        print(f"[Hotkey] Ctrl+stem slot {slot} — no stem assigned or mixer not loaded")

    def _on_pause_hotkey(self):
        """
        Toggle pause/resume on the pygame music player via Ctrl+key.
        Runs on main thread (routed via self.after).
        """
        from core.music_controller import PlaybackState
        state = self.music_controller.get_state()
        if state == PlaybackState.PLAYING:
            self.music_controller.pause()
            print("[Hotkey] Ctrl+pause → paused")
        elif state == PlaybackState.PAUSED:
            self.music_controller.resume()
            print("[Hotkey] Ctrl+pause → resumed")

    def _poll_ptd_speech(self):
        """Periodically sync the PTD speech key state to the soundboard listener."""
        try:
            speech_active = self.gesture_detector.ptd_speech_active
            self._sb_view.set_ptd_speech(speech_active)
        except Exception:
            pass
        self.after(100, self._poll_ptd_speech)

    def _handle_gesture_action(self, action: str):
        """Preview a gesture action — used by GestureView for testing only."""
        if action == "cut_all":
            mixer.stop()

    # ── Voice command dispatcher (called from soundboard_view) ────
    def handle_music_voice_command(self, action: str):
        """Route a voice command to the music controller."""
        mc = self.music_controller
        if action == "resume":
            mc.resume()
        elif action == "pause":
            mc.pause()
        elif action == "stop":
            mc.stop()
        elif action == "next":
            mc.play_next()
        elif action == "previous":
            mc.play_previous()
        elif action == "fade_in":
            mc.fade_in()
        elif action == "fade_out":
            mc.fade_out()

    def handle_effect_voice_command(self, preset_name: str):
        """Switch voice effect preset by name."""
        from core.voice_effects import EffectPreset
        try:
            preset = EffectPreset[preset_name.upper()]
            self.effects_processor.set_preset(preset)
        except KeyError:
            pass

    def _on_close(self):
        """Clean up background threads before closing."""
        self.gesture_detector.stop()
        self._stem_hotkey_mgr.stop()
        self.destroy()

    def destroy(self):
        """Clean up all subsystems on exit."""
        if self.adaptive_mixer:
            try:
                self.adaptive_mixer.cleanup()
            except Exception:
                pass
        super().destroy()


class _NoOpSceneManager:
    """Placeholder when adaptive mixer is unavailable."""
    def scan(self): pass
    def get_scene_list(self): return []
    def get_scene_paths(self): return []


class _NoOpDetector:
    """Placeholder when MediaPipe is unavailable."""
    is_running = False
    camera_index = 0
    cooldown_seconds = 1.0
    frame_callback = None
    ptd_gesture_active = True
    ptd_speech_active = True

    def start(self): pass
    def stop(self): pass
    def sync_rotation_volume(self, v: float): pass


def main():
    # Initialize theme manager and apply saved theme BEFORE creating any CTK widgets
    theme_manager = ThemeManager()
    saved_theme = theme_manager.load_saved_theme_name()
    theme_manager.apply(saved_theme)

    app = ConductorApp(theme_manager=theme_manager)
    app.mainloop()
