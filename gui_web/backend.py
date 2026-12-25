"""
gui_web/backend.py — Lazy singleton wrappers for ConductorSBN audio/gesture backends.

Each backend is initialised on first use and degrades gracefully when the
required packages aren't installed.  The web server imports from here; nothing
in this file blocks at import time.
"""

from __future__ import annotations

import os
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

# Config files. Frozen: the specs bundle default YAML into _MEIPASS/config,
# but Program Files is read-only, so the live copy lives in the user data dir
# (~/ConductorSBN/config — the same DATA_DIR server.py writes pad edits to).
if getattr(sys, "frozen", False):
    _DEFAULT_CONFIG_DIR = Path(getattr(sys, "_MEIPASS", ROOT)) / "config"
    _CONFIG_DIR = Path.home() / "ConductorSBN" / "config"
else:
    _DEFAULT_CONFIG_DIR = _CONFIG_DIR = ROOT / "config"


def _config_file(name: str) -> Path:
    """Return the user-writable config file, seeded from the bundled default."""
    path = _CONFIG_DIR / name
    if not path.exists():
        default = _DEFAULT_CONFIG_DIR / name
        if default.exists() and default != path:
            try:
                import shutil
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(default, path)
            except OSError:
                return default
    return path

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
        m   = cls.get()  # also ensures cls._scene_mgr is initialized
        sm  = cls._scene_mgr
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
            # Explicit order — Ctrl+N toggles get_stem_names()[N-1], so the UI
            # must render strips in exactly this order (JSON object key order
            # is not preserved by Flask's jsonify, which sorts keys).
            "order":     m.get_stem_names(),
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
            if cls._sm is None and cls.available() and _config_file("sound_config.yaml").exists():
                try:
                    from core.sound_manager import SoundManager
                    cls._sm = SoundManager(str(_config_file("sound_config.yaml")))
                except Exception as e:
                    print(f"[SoundBackend] SoundManager init failed: {e}")
        return cls._sm

    @classmethod
    def sound_config(cls) -> dict:
        if cls._cfg is None:
            try:
                import yaml
                with open(str(_config_file("sound_config.yaml")), encoding="utf-8") as f:
                    cls._cfg = yaml.safe_load(f) or {}
            except Exception:
                cls._cfg = {}
        return cls._cfg

    @classmethod
    def soundboard_config(cls) -> dict:
        if cls._sb_cfg is None:
            try:
                import yaml
                with open(str(_config_file("soundboard_config.yaml")), encoding="utf-8") as f:
                    cls._sb_cfg = yaml.safe_load(f) or {}
            except Exception:
                cls._sb_cfg = {}
        return cls._sb_cfg

    @classmethod
    def save_sound_config(cls, cfg: dict) -> None:
        import yaml
        path = _CONFIG_DIR / "sound_config.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(str(path), "w", encoding="utf-8") as f:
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
        except Exception as e:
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
                        str(_config_file("music_config.yaml"))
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
# Speech backend — offline Vosk keyword → soundboard trigger
# ---------------------------------------------------------------------------

class SpeechBackend:
    """
    Listens on the default microphone with Vosk (offline) and triggers
    soundboard sounds whose name/phrase is heard.

    The browser Web Speech API does not work inside PyWebView's WebView2
    window (no cloud speech service), so the native desktop app relies on
    this. Matching and triggering happen here in Python; the "speech" SSE
    event only notifies the UI, which must not re-trigger the sound.
    """

    _thread: Optional[threading.Thread] = None
    _stop = threading.Event()
    _lock = threading.Lock()
    _avail: Optional[bool] = None
    _model = None
    _heard_cbs: list = []
    _status: dict = {"listening": False, "error": "", "partial": "", "level": 0.0}

    SAMPLE_RATE = 16000
    BLOCK = 4000          # 250 ms per read

    @classmethod
    def add_heard_cb(cls, cb) -> None:
        cls._heard_cbs.append(cb)

    @classmethod
    def available(cls) -> bool:
        if cls._avail is None:
            try:
                import vosk         # noqa: F401
                import sounddevice  # noqa: F401
                cls._avail = True
            except Exception as e:
                print(f"[SpeechBackend] unavailable: {e}")
                cls._avail = False
        return cls._avail

    @staticmethod
    def model_path() -> Optional[str]:
        """Locate the Vosk model dir (the folder containing conf/)."""
        try:
            from core.asset_manager import APP_ASSETS, find_asset_dir
            spec = next(a for a in APP_ASSETS if a.key == "vosk_model")
            base = find_asset_dir(spec)
        except Exception:
            base = None
        if base is None:
            return None
        # The zip may or may not wrap the model in a same-named subfolder.
        for cand in (base, *(p for p in base.iterdir() if p.is_dir())):
            if (cand / "conf").is_dir() and (cand / "am").is_dir():
                return str(cand)
        return None

    @classmethod
    def state(cls) -> dict:
        return {
            "available":   cls.available(),
            "model_found": cls.model_path() is not None if cls.available() else False,
            **cls._status,
        }

    @classmethod
    def start(cls) -> dict:
        with cls._lock:
            if cls._thread and cls._thread.is_alive():
                return cls.state()
            if not cls.available():
                cls._status = {**cls._status, "listening": False,
                               "error": "Offline speech (vosk/sounddevice) is not installed."}
                return cls.state()
            path = cls.model_path()
            if path is None:
                cls._status = {**cls._status, "listening": False,
                               "error": "Vosk speech model not found — download it in Setup → Assets."}
                return cls.state()
            cls._stop.clear()
            cls._status = {"listening": True, "error": "", "partial": "", "level": 0.0}
            cls._thread = threading.Thread(target=cls._run, args=(path,),
                                           daemon=True, name="speech")
            cls._thread.start()
        return cls.state()

    @classmethod
    def stop(cls) -> dict:
        cls._stop.set()
        t = cls._thread
        if t and t.is_alive():
            t.join(timeout=1.5)
        cls._status = {**cls._status, "listening": False, "partial": ""}
        return cls.state()

    @classmethod
    def _run(cls, model_path: str) -> None:
        import json as _json
        try:
            import numpy as np
            import vosk
            import sounddevice as sd
            vosk.SetLogLevel(-1)
            if cls._model is None:
                cls._model = vosk.Model(model_path)
            rec = vosk.KaldiRecognizer(cls._model, cls.SAMPLE_RATE)
            fired: set[str] = set()   # phrases already triggered this utterance
            with sd.RawInputStream(samplerate=cls.SAMPLE_RATE, blocksize=cls.BLOCK,
                                   dtype="int16", channels=1) as stream:
                while not cls._stop.is_set():
                    data, _ = stream.read(cls.BLOCK)
                    raw = bytes(data)
                    pcm = np.frombuffer(raw, dtype=np.int16)
                    cls._status["level"] = float(np.abs(pcm.astype(np.int32)).max(initial=0)) / 32768.0
                    if rec.AcceptWaveform(raw):
                        text = _json.loads(rec.Result()).get("text", "")
                        cls._status["partial"] = ""
                        if text:
                            cls._handle(text, fired)
                        fired.clear()
                    else:
                        partial = _json.loads(rec.PartialResult()).get("partial", "")
                        cls._status["partial"] = partial
                        if partial:
                            # Fire on partials for low latency; `fired` keeps
                            # the final result from re-triggering the same word.
                            cls._handle(partial, fired, final=False)
        except Exception as e:
            print(f"[SpeechBackend] stopped: {e}")
            cls._status["error"] = f"Microphone/speech error: {e}"
        finally:
            cls._status["listening"] = False
            cls._status["partial"] = ""
            cls._status["level"] = 0.0

    @classmethod
    def _handle(cls, text: str, fired: set, final: bool = True) -> None:
        text_l = f" {text.lower()} "
        matched_key, matched_name = "", ""
        # Soundboard pads first (gives the UI a pad key to flash), then any
        # keyword phrase from sound_config.yaml.
        for key, pad in SoundBackend.pads().items():
            name = (pad.get("name") or "").lower().strip()
            if name and f" {name} " in text_l and name not in fired:
                matched_key, matched_name = key, pad["name"]
                break
        if not matched_name:
            for kw in SoundBackend.keywords():
                phrase = kw["phrase"].lower().strip()
                if phrase and f" {phrase} " in text_l and phrase not in fired:
                    matched_name = kw["phrase"]
                    break
        if matched_name:
            fired.add(matched_name.lower())
            SoundBackend.trigger(matched_name)
        if final or matched_name:
            ev = {"text": text, "final": final,
                  "key": matched_key, "triggered": matched_name}
            for cb in list(cls._heard_cbs):
                try:
                    cb(ev)
                except Exception:
                    pass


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
        # Digits first, by virtual-key code: layout-independent (AZERTY's "1"
        # key has char "&") and immune to Ctrl producing control characters.
        # VK 48-57 = main keyboard 0-9; VK 96-105 = numpad 0-9.
        vk = getattr(key, "vk", None)
        if vk is not None:
            if 48 <= vk <= 57:
                return chr(vk)
            if 96 <= vk <= 105:
                return str(vk - 96)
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


# ---------------------------------------------------------------------------
# Discord bot backend
# ---------------------------------------------------------------------------

class DiscordBackend:
    """
    Manages a discord.py bot that streams AdaptiveMixer output into a voice channel.

    All public methods are Flask-thread-safe.  Async work is marshalled onto a
    dedicated event-loop thread via asyncio.run_coroutine_threadsafe so Flask
    threads never touch discord.py objects directly.
    """

    _avail: Optional[bool] = None
    _lock = threading.Lock()

    # Runtime state — mutations happen on the bot loop thread or under _lock
    _client       = None   # discord.Client
    _loop         = None   # asyncio event loop (running in _thread)
    _thread       = None   # daemon thread that hosts the loop
    _voice_client = None   # discord.VoiceClient (set after join)
    _bridge       = None   # DiscordBridge instance
    _feeder       = None   # daemon thread: tap → bridge
    _token: Optional[str] = None
    _status: str  = "disconnected"
    _guild_id: Optional[int]   = None
    _channel_id: Optional[int] = None
    _error_msg: str = ""

    _TOKEN_FILE = Path.home() / "ConductorSBN" / "discord_token.txt"

    # ── Availability ──────────────────────────────────────────────────────────

    @classmethod
    def available(cls) -> bool:
        if cls._avail is None:
            try:
                import discord  # noqa: F401
                import nacl     # noqa: F401
                import soxr     # noqa: F401
                cls._avail = True
            except ImportError:
                cls._avail = False
        return bool(cls._avail)

    # ── Event loop ────────────────────────────────────────────────────────────

    @classmethod
    def _ensure_loop(cls) -> None:
        if cls._loop is not None:
            return
        import asyncio
        cls._loop = asyncio.new_event_loop()
        cls._thread = threading.Thread(
            target=cls._loop.run_forever,
            name="discord-bot-loop",
            daemon=True,
        )
        cls._thread.start()

    @classmethod
    def _run(cls, coro, timeout: float = 30):
        """Schedule coro on the bot loop and block the calling thread until done."""
        import asyncio
        cls._ensure_loop()
        return asyncio.run_coroutine_threadsafe(coro, cls._loop).result(timeout=timeout)

    @classmethod
    def _schedule(cls, coro) -> None:
        """Fire-and-forget: schedule coro on the bot loop without waiting."""
        import asyncio
        cls._ensure_loop()
        asyncio.run_coroutine_threadsafe(coro, cls._loop)

    # ── Opus loading ──────────────────────────────────────────────────────────

    @classmethod
    def _ensure_opus(cls) -> None:
        import discord
        if discord.opus.is_loaded():
            return
        # 1. discord.py built-in search (works if opus is on PATH / system libs)
        try:
            discord.opus._load_default()
            if discord.opus.is_loaded():
                return
        except Exception:
            pass
        # 2. Project libs/ directory
        local = ROOT / "libs" / "libopus.x64.dll"
        if local.exists():
            discord.opus.load_opus(str(local))
            if discord.opus.is_loaded():
                return
        raise RuntimeError(
            "libopus not found. Run setup_discord.py or place libopus.x64.dll "
            f"in {ROOT / 'libs'}"
        )

    # ── Public API ────────────────────────────────────────────────────────────

    @classmethod
    def connect(cls, token: Optional[str] = None) -> dict:
        if not cls.available():
            return {"error": "discord.py, PyNaCl, or soxr not installed"}

        # Token resolution: argument → saved file → env var
        if token:
            cls._token = token.strip()
            try:
                cls._TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
                cls._TOKEN_FILE.write_text(cls._token, encoding="utf-8")
            except Exception:
                pass
        elif cls._TOKEN_FILE.exists():
            try:
                cls._token = cls._TOKEN_FILE.read_text(encoding="utf-8").strip()
            except Exception:
                pass
        if not cls._token:
            cls._token = os.environ.get("DISCORD_BOT_TOKEN", "")
        if not cls._token:
            return {"error": "No token provided"}

        try:
            cls._ensure_opus()
        except RuntimeError as e:
            return {"error": str(e)}

        with cls._lock:
            cls._status = "connecting"
            cls._error_msg = ""

        try:
            cls._run(cls._async_connect(), timeout=15)
        except Exception as e:
            cls._status = "error"
            cls._error_msg = str(e)
            return {"error": str(e)}

        return cls.state()

    @classmethod
    async def _async_connect(cls) -> None:
        import asyncio
        import discord

        if cls._client is not None:
            try:
                await cls._client.close()
            except Exception:
                pass
            cls._client = None

        intents = discord.Intents.default()
        cls._client = discord.Client(intents=intents)

        ready_evt = asyncio.Event()

        @cls._client.event
        async def on_ready():  # noqa: F811
            ready_evt.set()

        # client.start() runs until the client is closed — launch as background task
        asyncio.ensure_future(cls._client.start(cls._token))

        try:
            await asyncio.wait_for(ready_evt.wait(), timeout=12)
        except asyncio.TimeoutError:
            raise RuntimeError("Bot login timed out after 12 s")

        cls._status = "connected"

    @classmethod
    def list_targets(cls) -> dict:
        if cls._client is None or not cls._client.is_ready():
            return {"error": "Not connected", "guilds": []}
        try:
            return cls._run(cls._async_list_targets())
        except Exception as e:
            return {"error": str(e), "guilds": []}

    @classmethod
    async def _async_list_targets(cls) -> dict:
        import discord
        guilds = []
        for guild in cls._client.guilds:
            me = guild.me
            channels = [
                {"id": str(ch.id), "name": ch.name}
                for ch in guild.channels
                if isinstance(ch, discord.VoiceChannel)
                and (me is None or (
                    ch.permissions_for(me).connect
                    and ch.permissions_for(me).speak
                ))
            ]
            guilds.append({"id": str(guild.id), "name": guild.name, "channels": channels})
        return {"guilds": guilds}

    @classmethod
    def join(cls, guild_id: int, channel_id: int) -> dict:
        if not cls.available():
            return {"error": "discord.py not available"}
        if cls._client is None or not cls._client.is_ready():
            return {"error": "Bot not connected — connect first"}
        try:
            return cls._run(cls._async_join(guild_id, channel_id), timeout=20)
        except Exception as e:
            cls._status = "error"
            cls._error_msg = str(e)
            return {"error": str(e)}

    @classmethod
    async def _async_join(cls, guild_id: int, channel_id: int) -> dict:
        import discord
        await cls._async_leave_inner()

        channel = cls._client.get_channel(channel_id)
        if channel is None:
            raise RuntimeError(
                f"Channel {channel_id} not found — bot may not be in that server"
            )
        if not isinstance(channel, discord.VoiceChannel):
            raise RuntimeError(f"Channel {channel_id} is not a voice channel")

        cls._voice_client = await channel.connect()
        cls._guild_id = guild_id
        cls._channel_id = channel_id
        cls._status = "joined"

        cls._start_playback()
        return cls.state()

    @classmethod
    def _start_playback(cls) -> None:
        """Enable tap, start feeder thread, begin playing into the voice channel."""
        from gui_web.discord_bridge import DiscordBridge, MixerAudioSource

        mixer = MixerBackend.get()
        if mixer is None:
            print("[DiscordBackend] Mixer unavailable — joined without audio tap")
            return

        cls._bridge = DiscordBridge()
        mixer.enable_discord_tap()

        def _feeder() -> None:
            import time
            while (
                cls._status in ("joined", "playing")
                and cls._bridge is not None
                and not cls._bridge._closed
            ):
                block = mixer.pull_tap()
                if block is not None:
                    cls._bridge.push(block)
                else:
                    time.sleep(0.002)  # 2 ms back-off when tap is empty

        cls._feeder = threading.Thread(
            target=_feeder, name="discord-tap-feeder", daemon=True
        )
        cls._feeder.start()

        source = MixerAudioSource(cls._bridge)
        cls._voice_client.play(source, after=cls._on_playback_end)
        cls._status = "playing"

    @classmethod
    def _on_playback_end(cls, error) -> None:
        if error and cls._status == "playing":
            print(f"[DiscordBackend] Playback stopped: {error}")
            cls._status = "error"
            cls._error_msg = str(error)

    @classmethod
    def leave(cls) -> dict:
        if not cls.available():
            return {"error": "discord.py not available"}
        try:
            return cls._run(cls._async_leave_inner(), timeout=10)
        except Exception as e:
            return {"error": str(e)}

    @classmethod
    async def _async_leave_inner(cls) -> dict:
        mixer = MixerBackend.get()
        if mixer is not None:
            mixer.disable_discord_tap()

        if cls._bridge is not None:
            cls._bridge.close()
            cls._bridge = None

        if cls._voice_client is not None:
            if cls._voice_client.is_playing():
                cls._voice_client.stop()
            try:
                await cls._voice_client.disconnect()
            except Exception as e:
                print(f"[DiscordBackend] disconnect error: {e}")
            cls._voice_client = None

        cls._guild_id   = None
        cls._channel_id = None
        cls._status = (
            "connected"
            if (cls._client and cls._client.is_ready())
            else "disconnected"
        )
        return cls.state()

    @classmethod
    def shutdown(cls) -> None:
        try:
            cls._run(cls._async_shutdown(), timeout=10)
        except Exception:
            pass

    @classmethod
    async def _async_shutdown(cls) -> None:
        await cls._async_leave_inner()
        if cls._client is not None:
            await cls._client.close()
            cls._client = None
        cls._status = "disconnected"

    @classmethod
    def state(cls) -> dict:
        latency = 0.0
        vc = cls._voice_client
        if vc is not None:
            try:
                latency = vc.latency * 1000
            except Exception:
                pass
        bot_user = None
        if cls._client is not None:
            try:
                if cls._client.is_ready():
                    bot_user = str(cls._client.user)
            except Exception:
                pass
        return {
            "available":  cls.available(),
            "status":     cls._status,
            "bot_user":   bot_user,
            "guild_id":   str(cls._guild_id)   if cls._guild_id   else None,
            "channel_id": str(cls._channel_id) if cls._channel_id else None,
            "latency_ms": round(latency, 1),
            "error":      cls._error_msg,
            "token_saved": cls._TOKEN_FILE.exists(),
        }
