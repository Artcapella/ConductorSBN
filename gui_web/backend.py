"""
gui_web/backend.py — Lazy singleton wrappers for ConductorSBN audio/gesture backends.

Each backend is initialised on first use and degrades gracefully when the
required packages aren't installed.  The web server imports from here; nothing
in this file blocks at import time.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Optional

# Resolve project root whether running frozen or from source
if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).parent.resolve()
else:
    ROOT = Path(__file__).parent.parent.resolve()

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_SCENES_DIR      = ROOT / "assets" / "music" / "scenes"
_SOUND_CONFIG    = ROOT / "config" / "sound_config.yaml"
_SOUNDBOARD_CFG  = ROOT / "config" / "soundboard_config.yaml"
_SOUNDS_DIR      = ROOT / "sounds"

# ---------------------------------------------------------------------------
# Mixer backend
# ---------------------------------------------------------------------------

class MixerBackend:
    _mixer      = None
    _scene_mgr  = None
    _avail: Optional[bool] = None
    _lock = threading.Lock()

    @classmethod
    def available(cls) -> bool:
        if cls._avail is None:
            try:
                import sounddevice  # noqa: F401
                import numpy        # noqa: F401
                import soundfile    # noqa: F401
                from adaptive_mixer import AdaptiveMixer  # noqa: F401
                cls._avail = True
            except Exception:
                cls._avail = False
        return cls._avail

    @classmethod
    def get(cls):
        with cls._lock:
            if cls._mixer is None and cls.available():
                try:
                    from adaptive_mixer import AdaptiveMixer, SceneManager
                    cls._scene_mgr = SceneManager(str(_SCENES_DIR))
                    cls._mixer = AdaptiveMixer()
                except Exception as e:
                    print(f"[MixerBackend] init failed: {e}")
        return cls._mixer

    @classmethod
    def scene_mgr(cls):
        cls.get()  # ensure init
        return cls._scene_mgr

    @classmethod
    def state(cls) -> dict:
        m   = cls.get()
        sm  = cls.scene_mgr()
        scenes = sm.get_scene_list() if sm else []
        if m is None:
            return {
                "available": False,
                "playing": False,
                "scenes": scenes,
                "scene": None,
                "bpm": 120,
                "stems": {},
                "master": 0.8,
                "intensity": 0,
            }
        stem_status = m.get_stem_status()
        stems_out: dict = {}
        for sid, s in stem_status.items():
            vol   = float(s.get("volume", 0.0))
            muted = bool(s.get("muted", True))
            stems_out[sid] = {
                "id":     sid,
                "volume": vol,
                "muted":  muted,
                "level":  vol * (0.0 if muted else 1.0),
            }
        return {
            "available": True,
            "playing":   m._running,
            "scenes":    scenes,
            "scene":     m.get_current_scene_name() if m._scene_config else None,
            "bpm":       int(m.clock.bpm) if m.clock else 120,
            "stems":     stems_out,
            "master":    float(m._master_volume),
            "intensity": 0,
        }


# ---------------------------------------------------------------------------
# Sound / Soundboard backend
# ---------------------------------------------------------------------------

class SoundBackend:
    _sm  = None
    _cfg: Optional[dict] = None
    _sb_cfg: Optional[dict] = None
    _avail: Optional[bool] = None
    _lock = threading.Lock()

    @classmethod
    def available(cls) -> bool:
        if cls._avail is None:
            try:
                import pygame  # noqa: F401
                import yaml    # noqa: F401
                cls._avail = True
            except Exception:
                cls._avail = False
        return cls._avail

    @classmethod
    def get(cls):
        with cls._lock:
            if cls._sm is None and cls.available() and _SOUND_CONFIG.exists():
                try:
                    from core.sound_manager import SoundManager
                    cls._sm = SoundManager(str(_SOUND_CONFIG))
                except Exception as e:
                    print(f"[SoundBackend] SoundManager init failed: {e}")
        return cls._sm

    @classmethod
    def sound_config(cls) -> dict:
        if cls._cfg is None:
            try:
                import yaml
                with open(str(_SOUND_CONFIG)) as f:
                    cls._cfg = yaml.safe_load(f) or {}
            except Exception:
                cls._cfg = {}
        return cls._cfg

    @classmethod
    def soundboard_config(cls) -> dict:
        if cls._sb_cfg is None:
            try:
                import yaml
                with open(str(_SOUNDBOARD_CFG)) as f:
                    cls._sb_cfg = yaml.safe_load(f) or {}
            except Exception:
                cls._sb_cfg = {}
        return cls._sb_cfg

    @classmethod
    def save_sound_config(cls, cfg: dict) -> None:
        import yaml
        with open(str(_SOUND_CONFIG), "w") as f:
            yaml.safe_dump(cfg, f, default_flow_style=False, allow_unicode=True)
        cls._cfg = cfg

    @classmethod
    def keywords(cls) -> list[dict]:
        """Return a flat list of keyword trigger entries."""
        cfg = cls.sound_config()
        entries = []
        for phrase, params in cfg.get("sound_triggers", {}).items():
            entries.append({
                "phrase":  phrase,
                "file":    params.get("file", ""),
                "volume":  float(params.get("volume", 0.5)),
            })
        return sorted(entries, key=lambda x: x["phrase"])

    @classmethod
    def pads(cls) -> dict:
        """Return key→{name, file, volume} from soundboard_config.yaml."""
        cfg = cls.soundboard_config()
        return {
            k.upper(): {
                "key":    k.upper(),
                "name":   v.get("name", k),
                "file":   v.get("file", ""),
                "volume": float(v.get("volume", 0.5)),
            }
            for k, v in cfg.get("bindings", {}).items()
        }

    @classmethod
    def trigger(cls, name: str) -> bool:
        """Trigger a sound by phrase/trigger name. Returns True if played."""
        sm = cls.get()
        if sm is None:
            return False
        try:
            sm.play(name)
            return True
        except Exception as e:
            print(f"[SoundBackend] trigger '{name}' failed: {e}")
            return False


# ---------------------------------------------------------------------------
# Voice FX backend
# ---------------------------------------------------------------------------

class VoiceFXBackend:
    _proc = None
    _avail: Optional[bool] = None
    _lock = threading.Lock()

    @classmethod
    def available(cls) -> bool:
        if cls._avail is None:
            try:
                import sounddevice  # noqa: F401
                import numpy        # noqa: F401
                cls._avail = True
            except Exception:
                cls._avail = False
        return cls._avail

    @classmethod
    def get(cls):
        with cls._lock:
            if cls._proc is None and cls.available():
                try:
                    from core.voice_effects import VoiceEffectsProcessor
                    cls._proc = VoiceEffectsProcessor()
                except Exception as e:
                    print(f"[VoiceFXBackend] init failed: {e}")
        return cls._proc

    _PRESET_NAMES = [
        "none", "tunnel", "cathedral", "choir", "demon", "whisper", "underwater",
    ]

    @classmethod
    def state(cls) -> dict:
        p = cls.get()
        base = {
            "available":     False,
            "running":       False,
            "preset":        "none",
            "dry_wet":       0.7,
            "input_level":   0.0,
            "output_level":  0.0,
            "presets":       cls._PRESET_NAMES,
        }
        if p is None:
            return base
        base.update({
            "available":    True,
            "running":      p.is_running,
            "preset":       p.preset.name.lower() if hasattr(p, "preset") else "none",
            "dry_wet":      float(p._dry_wet),
            "input_level":  float(p.input_level),
            "output_level": float(p.output_level),
        })
        return base

    @classmethod
    def set_preset(cls, name: str) -> bool:
        p = cls.get()
        if p is None:
            return False
        try:
            from core.voice_effects import EffectPreset
            preset = EffectPreset[name.upper()]
            p.set_preset(preset)
            return True
        except (KeyError, Exception) as e:
            print(f"[VoiceFXBackend] set_preset '{name}' failed: {e}")
            return False


# ---------------------------------------------------------------------------
# Gesture backend
# ---------------------------------------------------------------------------

class GestureBackend:
    _det  = None
    _avail: Optional[bool] = None
    _lock = threading.Lock()
    _last_gesture: Optional[str] = None
    _on_gesture_cbs: list = []
    _last_frame_bytes: Optional[bytes] = None

    @classmethod
    def available(cls) -> bool:
        if cls._avail is None:
            try:
                import mediapipe  # noqa: F401
                import cv2        # noqa: F401
                cls._avail = True
            except Exception:
                pass  # leave None so the next poll retries (supports install-then-use)
        return cls._avail is True

    @classmethod
    def _frame_cb(cls, frame, gesture_name: str) -> None:
        """Called by GestureDetector with each raw webcam frame."""
        try:
            import cv2
            _, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 65])
            cls._last_frame_bytes = bytes(buf)
        except Exception:
            pass

    @classmethod
    def get(cls):
        with cls._lock:
            if cls._det is None and cls.available():
                try:
                    from core.gesture_detector import GestureDetector
                    det = GestureDetector(
                        on_gesture=cls._handle_gesture,
                        frame_callback=cls._frame_cb,
                    )
                    cls._det = det
                except Exception as e:
                    print(f"[GestureBackend] init failed: {e}")
        return cls._det

    @classmethod
    def _handle_gesture(cls, event) -> None:
        # event is a GestureEvent dataclass from gesture_detector
        gesture_name = (
            event.gesture.name
            if hasattr(event, "gesture") and hasattr(event.gesture, "name")
            else str(event)
        )
        confidence = float(event.confidence) if hasattr(event, "confidence") else 0.0
        action     = str(event.action)       if hasattr(event, "action")     else ""
        cls._last_gesture = gesture_name
        payload = {"gesture": gesture_name, "action": action, "confidence": confidence}
        for cb in list(cls._on_gesture_cbs):
            try:
                cb(payload)
            except Exception:
                pass

    @classmethod
    def add_gesture_cb(cls, cb) -> None:
        cls._on_gesture_cbs.append(cb)

    @classmethod
    def remove_gesture_cb(cls, cb) -> None:
        try:
            cls._on_gesture_cbs.remove(cb)
        except ValueError:
            pass

    @classmethod
    def state(cls) -> dict:
        d = cls.get()
        # Extract current landmark positions from the latest MediaPipe result
        lms = None
        if d and d.is_running:
            try:
                with d._result_lock:
                    result = d._latest_result
                if result and result.hand_landmarks:
                    lms = [[lm.x, lm.y] for lm in result.hand_landmarks[0]]
            except Exception:
                pass
        return {
            "available":    cls._avail is True,
            "running":      bool(d.is_running) if d and hasattr(d, "is_running") else False,
            "last_gesture": cls._last_gesture,
            "landmarks":    lms,
        }


# ---------------------------------------------------------------------------
# Music backend
# ---------------------------------------------------------------------------

class MusicBackend:
    _ctrl        = None
    _binding_mgr = None
    _avail: Optional[bool] = None
    _folder: str = ""
    _lock = threading.Lock()

    @classmethod
    def available(cls) -> bool:
        if cls._avail is None:
            try:
                import pygame  # noqa: F401
                cls._avail = True
            except Exception:
                cls._avail = False
        return cls._avail

    @classmethod
    def get(cls):
        with cls._lock:
            if cls._ctrl is None and cls.available():
                try:
                    from core.music_controller import LocalMusicController, MusicBindingManager
                    cls._ctrl = LocalMusicController()
                    cls._binding_mgr = MusicBindingManager(
                        str(ROOT / "config" / "music_config.yaml")
                    )
                except Exception as e:
                    print(f"[MusicBackend] init failed: {e}")
        return cls._ctrl

    @classmethod
    def binding_mgr(cls):
        cls.get()
        return cls._binding_mgr

    @classmethod
    def state(cls) -> dict:
        ctrl = cls.get()
        bm   = cls.binding_mgr()
        base = {
            "available":   False,
            "state":       "stopped",
            "track":       None,
            "track_index": -1,
            "volume":      0.7,
            "library":     [],
            "folder":      cls._folder,
            "bindings":    bm.get_all() if bm else {},
        }
        if ctrl is None:
            return base
        try:
            from core.music_controller import PlaybackState
            _STATE_MAP = {
                PlaybackState.STOPPED:     "stopped",
                PlaybackState.PLAYING:     "playing",
                PlaybackState.PAUSED:      "paused",
                PlaybackState.FADING_IN:   "fading_in",
                PlaybackState.FADING_OUT:  "fading_out",
            }
            ps    = ctrl.get_state()
            track = ctrl.get_current_track()
            lib   = [{"index": i, "name": t.name, "source": t.source}
                     for i, t in enumerate(ctrl.library)]
            t_idx = -1
            if track:
                for i, t in enumerate(ctrl.library):
                    if t.source == track.source:
                        t_idx = i
                        break
            base.update({
                "available":   True,
                "state":       _STATE_MAP.get(ps, "stopped"),
                "track":       {"name": track.name, "source": track.source} if track else None,
                "track_index": t_idx,
                "volume":      ctrl.get_volume(),
                "library":     lib,
                "folder":      cls._folder,
                "bindings":    bm.get_all() if bm else {},
            })
        except Exception as e:
            print(f"[MusicBackend] state() error: {e}")
        return base

    @classmethod
    def load_folder(cls, path: str) -> list[dict]:
        ctrl = cls.get()
        if ctrl is None:
            return []
        tracks = ctrl.load_library(path)
        cls._folder = path
        return [{"index": i, "name": t.name, "source": t.source}
                for i, t in enumerate(tracks)]

    @classmethod
    def transport(cls, action: str, index: Optional[int] = None) -> dict:
        ctrl = cls.get()
        if ctrl is None:
            return {"error": "music not available"}
        try:
            if action == "play":
                if index is not None:
                    ctrl.play_by_index(index)
                else:
                    ctrl.resume()
            elif action == "pause":
                ctrl.pause()
            elif action == "stop":
                ctrl.stop()
            elif action == "next":
                ctrl.play_next()
            elif action == "prev":
                ctrl.play_previous()
            elif action == "fadein":
                ctrl.fade_in()
            elif action == "fadeout":
                ctrl.fade_out()
        except Exception as e:
            return {"error": str(e)}
        return cls.state()

    @classmethod
    def set_volume(cls, vol: float) -> bool:
        ctrl = cls.get()
        if ctrl is None:
            return False
        ctrl.set_volume(vol)
        return True


# ---------------------------------------------------------------------------
# Hotkey backend — global Ctrl+key mixer control via pynput
# ---------------------------------------------------------------------------

# Finger name → stem ID defaults (mirrors _DEFAULT_GESTURE_CONFIG in server.py)
_DEFAULT_FINGER_STEMS: dict = {
    "index":  "bass",
    "middle": "drums",
    "ring":   "guitar",
    "pinky":  "synth",
    "thumb":  "piano",
}


class HotkeyBackend:
    """
    Runs a single global pynput keyboard listener and forwards Ctrl+key presses
    to MixerKeyboardController (Ctrl+1-9 → stem toggle, Ctrl+arrows → volume/
    intensity, Ctrl+Space → panic).  Also supports the per-finger hotkeys
    configured in the Gestures view.
    """

    _instance: Optional["HotkeyBackend"] = None
    _class_lock = threading.Lock()
    _hotkey_cbs: list = []

    @classmethod
    def add_hotkey_cb(cls, cb) -> None:
        cls._hotkey_cbs.append(cb)

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ctrl_held: bool = False
        self._listener = None
        self._kbd_ctrl = None          # MixerKeyboardController, created lazily
        # gesture-view configurable assignments
        self._finger_stems: dict = dict(_DEFAULT_FINGER_STEMS)
        self._finger_hotkeys: dict = {}   # finger → key string (e.g. "index": "q")
        self._pause_hotkey: str = ""
        self._start_listener()

    # ── pynput listener ───────────────────────────────────────────────────────

    def _start_listener(self) -> None:
        try:
            from pynput import keyboard as _kb

            _CTRL_KEYS = {_kb.Key.ctrl_l, _kb.Key.ctrl_r}

            def on_press(key) -> None:
                if key in _CTRL_KEYS:
                    with self._lock:
                        self._ctrl_held = True
                    return
                if not self._ctrl_held:
                    return
                key_str = self._key_str(key)
                if key_str:
                    self._dispatch(key_str)

            def on_release(key) -> None:
                if key in _CTRL_KEYS:
                    with self._lock:
                        self._ctrl_held = False

            self._listener = _kb.Listener(on_press=on_press, on_release=on_release)
            self._listener.daemon = True
            self._listener.start()
            print("[HotkeyBackend] Active — Ctrl+1-9 stem toggle, Ctrl+arrows/space actions")
        except Exception as e:
            print(f"[HotkeyBackend] listener failed to start: {e}")

    @staticmethod
    def _key_str(key) -> str:
        """Convert a pynput key object to a lowercase string."""
        try:
            c = key.char
            if c is not None:
                # Ctrl+A-Z on Windows produces control characters (\x01-\x1a).
                # Recover the letter so hotkey comparisons work correctly.
                if 1 <= ord(c) <= 26:
                    return chr(ord(c) + 96)
                return c.lower()
        except AttributeError:
            pass
        try:
            return key.name.lower()
        except AttributeError:
            pass
        # Windows: digit keys report vk but char=None when Ctrl is held.
        # VK 48-57 = main keyboard 0-9; VK 96-105 = numpad 0-9.
        try:
            vk = key.vk
            if vk is not None:
                if 48 <= vk <= 57:
                    return chr(vk)      # chr(49)='1', chr(50)='2', …
                if 96 <= vk <= 105:
                    return str(vk - 96)
        except AttributeError:
            pass
        return ""

    # ── dispatch logic ────────────────────────────────────────────────────────

    def _dispatch(self, key_str: str) -> None:
        # Always handle mixer actions directly in Python so they fire even when
        # another window has focus (WebView2 may suspend JS in background windows).
        # SSE is fired afterwards so the UI can reflect the change on its next
        # mixer-state poll; it must NOT re-execute the action.

        # 1. Gesture-config finger hotkeys (e.g. Ctrl+Q → bass toggle)
        for finger, hk in self._finger_hotkeys.items():
            if hk and key_str == hk.lower():
                stem_id = self._finger_stems.get(finger)
                if stem_id:
                    self._toggle_stem(stem_id)
                self._notify_sse(key_str)
                return

        # 2. Pause hotkey from gesture config
        if self._pause_hotkey and key_str == self._pause_hotkey.lower():
            self._toggle_pause()
            self._notify_sse(key_str)
            return

        # 3. Ctrl+1-9 → toggle stem by index
        #    Ctrl+up/down/right/left/space → volume / intensity / panic
        ctrl = self._keyboard_ctrl()
        if ctrl:
            try:
                ctrl.handle_ctrl_key(key_str)
            except Exception as e:
                print(f"[HotkeyBackend] handle_ctrl_key error: {e}")
        self._notify_sse(key_str)

    def _notify_sse(self, key_str: str) -> None:
        """Fire SSE hotkey event so UI consumers know a key was pressed."""
        for cb in list(self.__class__._hotkey_cbs):
            try:
                cb(key_str)
            except Exception:
                pass

    def _toggle_stem(self, stem_id: str) -> None:
        m = MixerBackend.get()
        if m:
            try:
                m.toggle_stem(stem_id)
            except Exception as e:
                print(f"[HotkeyBackend] toggle_stem({stem_id}) failed: {e}")

    def _toggle_pause(self) -> None:
        m = MixerBackend.get()
        if m is None:
            return
        try:
            if m._running:
                m.stop()
            else:
                m.start()
        except Exception as e:
            print(f"[HotkeyBackend] pause toggle failed: {e}")

    def _keyboard_ctrl(self):
        """Lazily create the MixerKeyboardController once the mixer is loaded."""
        m = MixerBackend.get()
        if m is None:
            return None
        if self._kbd_ctrl is None:
            try:
                from adaptive_mixer.keyboard_controller import MixerKeyboardController
                self._kbd_ctrl = MixerKeyboardController(m)
            except Exception as e:
                print(f"[HotkeyBackend] MixerKeyboardController init failed: {e}")
        return self._kbd_ctrl

    # ── config update (called from server when gesture config is saved) ───────

    def apply_config(self, cfg: dict) -> None:
        self._finger_stems = {**_DEFAULT_FINGER_STEMS, **cfg.get("finger_stems", {})}
        self._finger_hotkeys = dict(cfg.get("finger_hotkeys", {}))
        self._pause_hotkey = cfg.get("pause_hotkey", "")
        # Update action keys on the keyboard controller if it exists
        ctrl = self._kbd_ctrl
        if ctrl:
            try:
                for action, key in cfg.get("action_hotkeys", {}).items():
                    if key:
                        ctrl.set_action_key(action, key)
            except Exception:
                pass

    # ── class-level singleton ─────────────────────────────────────────────────

    @classmethod
    def get(cls) -> Optional["HotkeyBackend"]:
        with cls._class_lock:
            if cls._instance is None:
                try:
                    import pynput  # noqa: F401 — check availability before instantiating
                    cls._instance = HotkeyBackend()
                except ImportError:
                    print("[HotkeyBackend] pynput not installed — Ctrl+key hotkeys disabled")
                except Exception as e:
                    print(f"[HotkeyBackend] init failed: {e}")
        return cls._instance
