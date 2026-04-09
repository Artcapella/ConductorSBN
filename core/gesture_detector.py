"""
gesture_detector.py — MediaPipe-based hand gesture detection for ConductorSBN.

Uses the MediaPipe Tasks API (mediapipe >= 0.10.30) with HandLandmarker.
Requires the hand_landmarker.task model file (auto-downloaded on first run).

Dependencies:
    pip install mediapipe opencv-python numpy

Gesture set (rule-based, no ML training required):
    - OPEN_PALM:    All 5 fingers extended          → Resume all sound
    - FIST:         All 5 fingers closed             → Cut all sound
    - INDEX_POINT:  Only index finger extended       → Volume up
    - PINKY_UP:     Only pinky finger extended       → Volume down
    - SWIPE_RIGHT:  Palm moves right across frame    → Fade in
    - SWIPE_LEFT:   Palm moves left across frame     → Fade out
"""

import importlib.util
import math
import os
import time
import urllib.request
from threading import Thread, Event, Lock
from enum import Enum, auto
from typing import Callable, Optional
from dataclasses import dataclass

# Check availability without importing — importing mediapipe triggers matplotlib
# which hangs on Python 3.13 due to a regex bug in matplotlib's docstring parser.
# The real import happens lazily inside start() so app startup is instant.
HAS_MEDIAPIPE = (
    importlib.util.find_spec("mediapipe") is not None
    and importlib.util.find_spec("cv2") is not None
)
HAS_PYNPUT = importlib.util.find_spec("pynput") is not None

# Module-level placeholders populated by _lazy_import()
cv2 = None
np = None
mp = None
mp_python = None
mp_vision = None


def _lazy_import() -> bool:
    """Import mediapipe and cv2 on first use. Returns True on success."""
    global cv2, np, mp, mp_python, mp_vision, HAS_MEDIAPIPE
    if mp is not None:
        return True
    try:
        import cv2 as _cv2
        import numpy as _np
        import mediapipe as _mp
        from mediapipe.tasks import python as _mp_python
        from mediapipe.tasks.python import vision as _mp_vision
        cv2 = _cv2
        np = _np
        mp = _mp
        mp_python = _mp_python
        mp_vision = _mp_vision
        return True
    except Exception as e:
        print(f"[GestureDetector] Import failed: {e}")
        HAS_MEDIAPIPE = False
        return False

MODEL_PATH = "models/hand_landmarker.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)


def ensure_model() -> bool:
    """Download the hand landmarker model if it isn't already present."""
    if os.path.exists(MODEL_PATH):
        return True
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    print(f"[GestureDetector] Downloading hand landmarker model to {MODEL_PATH}")
    try:
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
        print("[GestureDetector] Model downloaded.")
        return True
    except Exception as e:
        print(f"[GestureDetector] Model download failed: {e}")
        return False


# ── Landmark helpers ──────────────────────────────────────────────────────────

def get_palm_rotation_angle(landmarks) -> float:
    """Returns palm rotation angle in degrees (0 = fingers pointing up)."""
    wrist = landmarks[0]
    middle_mcp = landmarks[9]
    dx = middle_mcp.x - wrist.x
    dy = middle_mcp.y - wrist.y
    return math.degrees(math.atan2(-dy, dx))


def get_extended_fingers(landmarks, handedness: str = "Right") -> tuple:
    """Returns (thumb, index, middle, ring, pinky) — True if finger is extended."""
    tips = [4, 8, 12, 16, 20]
    pips = [3, 6, 10, 14, 18]
    if handedness == "Right":
        thumb = landmarks[tips[0]].x < landmarks[pips[0]].x
    else:
        thumb = landmarks[tips[0]].x > landmarks[pips[0]].x
    others = [landmarks[tips[i]].y < landmarks[pips[i]].y for i in range(1, 5)]
    return (thumb, others[0], others[1], others[2], others[3])


# ── Push-to-detect key manager ────────────────────────────────────────────────

class PushToDetectManager:
    """
    Tracks whether the gesture/speech hold-keys are pressed using pynput.
    Left Ctrl = gesture gate, Left Alt = speech gate.
    Gestures and speech are only active while the respective key is held.
    """

    def __init__(self):
        self._gesture_active = False
        self._speech_active = False
        self._lock = Lock()
        self._gesture_key = None
        self._speech_key = None
        self._listener = None
        self._listener_active = False  # True only once pynput listener is running
        if HAS_PYNPUT:
            self._init_listener()
        if not self._listener_active:
            print("[PushToDetect] pynput not available — gestures/speech always enabled. "
                  "Install with: pip install pynput")

    def _init_listener(self):
        try:
            from pynput import keyboard as _kb
            self._gesture_key = _kb.Key.ctrl_l
            self._speech_key = _kb.Key.alt_l
            self._listener = _kb.Listener(
                on_press=self._on_press,
                on_release=self._on_release,
            )
            self._listener.daemon = True
            self._listener.start()
            self._listener_active = True
            print("[PushToDetect] Active — Left Ctrl: gestures, Left Alt: speech")
        except Exception as e:
            print(f"[PushToDetect] Failed to start listener: {e}")

    def _on_press(self, key):
        with self._lock:
            if key == self._gesture_key:
                self._gesture_active = True
            elif key == self._speech_key:
                self._speech_active = True

    def _on_release(self, key):
        with self._lock:
            if key == self._gesture_key:
                self._gesture_active = False
            elif key == self._speech_key:
                self._speech_active = False

    @property
    def gesture_enabled(self) -> bool:
        if not self._listener_active:
            return True  # No pynput = no gating, always pass through
        with self._lock:
            return self._gesture_active

    @property
    def speech_enabled(self) -> bool:
        if not self._listener_active:
            return True
        with self._lock:
            return self._speech_active

    def stop(self):
        if self._listener:
            try:
                self._listener.stop()
            except Exception:
                pass


# ── Continuous gesture controllers ────────────────────────────────────────────

class RotationVolumeController:
    """
    Tracks change in palm rotation angle (wrist → middle-MCP line) to adjust
    master volume. Uses delta-based tracking so starting angle doesn't matter.
    """

    def __init__(self, sensitivity: float = 0.5, deadzone: float = 3.0):
        self._prev_angle: Optional[float] = None
        self._smoothed_angle: Optional[float] = None
        self._volume: float = 0.5
        self._sensitivity = sensitivity
        self._deadzone = deadzone

    def update(self, landmarks) -> float:
        raw = get_palm_rotation_angle(landmarks)
        if self._smoothed_angle is None:
            self._smoothed_angle = raw
        else:
            self._smoothed_angle = 0.7 * self._smoothed_angle + 0.3 * raw
        angle = self._smoothed_angle

        if self._prev_angle is None:
            self._prev_angle = angle
            return self._volume

        delta = angle - self._prev_angle
        if delta > 180:
            delta -= 360
        elif delta < -180:
            delta += 360
        self._prev_angle = angle

        if abs(delta) < self._deadzone:
            return self._volume

        self._volume = max(0.0, min(1.0, self._volume + delta * self._sensitivity * 0.01))
        return self._volume

    def reset(self):
        """Call when the gesture key is released to avoid angle jump on re-press."""
        self._prev_angle = None
        self._smoothed_angle = None

    def set_volume(self, v: float):
        """Externally sync the tracked volume so the next rotation delta starts from here."""
        self._volume = max(0.0, min(1.0, v))
        self._prev_angle = None  # Reset delta — avoids a jump on the next update frame


class BPMFlickController:
    """Detects an upward wrist flick to raise BPM by a fixed increment."""

    def __init__(self, velocity_threshold: float = 0.08,
                 bpm_increment: int = 5, cooldown_frames: int = 20):
        self._prev_y: Optional[float] = None
        self._cooldown = 0
        self._velocity_threshold = velocity_threshold
        self._bpm_increment = bpm_increment
        self._cooldown_duration = cooldown_frames

    def update(self, landmarks) -> int:
        """Returns BPM delta to add (positive int) or 0 if no flick."""
        if self._cooldown > 0:
            self._cooldown -= 1
            self._prev_y = landmarks[0].y
            return 0
        wrist_y = landmarks[0].y
        if self._prev_y is None:
            self._prev_y = wrist_y
            return 0
        velocity = self._prev_y - wrist_y  # positive = upward (y=0 is top)
        self._prev_y = wrist_y
        if velocity > self._velocity_threshold:
            self._cooldown = self._cooldown_duration
            return self._bpm_increment
        return 0


class FingerComboDebouncer:
    """Requires a finger combo to be held steadily for N frames before firing."""

    def __init__(self, required_frames: int = 5, cooldown_frames: int = 15):
        self._last_combo = None
        self._hold_frames = 0
        self._cooldown = 0
        self._required_frames = required_frames
        self._cooldown_duration = cooldown_frames

    def update(self, combo: tuple) -> Optional[tuple]:
        """Returns the combo tuple once it's been held long enough, else None."""
        if self._cooldown > 0:
            self._cooldown -= 1
            return None
        if combo == self._last_combo:
            self._hold_frames += 1
        else:
            self._hold_frames = 0
            self._last_combo = combo
        if self._hold_frames == self._required_frames:
            self._cooldown = self._cooldown_duration
            self._hold_frames = 0
            return combo
        return None


# ── Stem hotkey manager ───────────────────────────────────────────────────────

class StemHotkeyManager:
    """
    Listens globally (via pynput) for Ctrl+key combos and fires callbacks
    for stem toggle (per slot) and music pause/resume.

    These combos are completely separate from soundboard hotkeys, which are
    bare key presses with no modifier.

    Default keys
    ------------
    Slot 0 (index / bass)  → Ctrl+Q
    Slot 1 (middle / drums) → Ctrl+W
    Slot 2 (ring / guitar)  → Ctrl+E
    Slot 3 (pinky / other)  → Ctrl+R
    Slot 4 (thumb / piano)  → Ctrl+T
    Pause / resume music    → Ctrl+P
    """

    DEFAULT_STEM_KEYS: list[str] = ["q", "w", "e", "r", "t"]
    DEFAULT_PAUSE_KEY: str = "p"

    def __init__(
        self,
        on_stem_toggle: Optional[Callable[[int], None]] = None,
        on_pause_toggle: Optional[Callable[[], None]] = None,
        on_bare_key: Optional[Callable[[str], None]] = None,
        on_alt_press: Optional[Callable[[], None]] = None,
    ):
        self._on_stem_toggle = on_stem_toggle
        self._on_pause_toggle = on_pause_toggle
        # Called with a lowercase key string for every non-modifier key press
        # when Ctrl is NOT held — used for global soundboard hotkeys.
        self._on_bare_key = on_bare_key
        # Called on any Alt key press — used to toggle soundboard hotkeys.
        self._on_alt_press = on_alt_press
        self._ctrl_held: bool = False
        self._lock = Lock()
        # Mutable copies so set_stem_key / set_pause_key are thread-safe
        self._stem_keys: list[str] = list(self.DEFAULT_STEM_KEYS)
        self._pause_key: str = self.DEFAULT_PAUSE_KEY
        self._listener = None

        if HAS_PYNPUT:
            self._start_listener()
        else:
            print("[StemHotkey] pynput not available — Ctrl+hotkeys disabled.")

    # ── Public API ────────────────────────────────────────────────

    def set_stem_key(self, slot: int, key: str):
        """Assign a key (lowercase string) to a stem slot (0–4)."""
        with self._lock:
            if 0 <= slot < 5:
                self._stem_keys[slot] = key.lower()

    def set_pause_key(self, key: str):
        """Assign a key (lowercase string) to the pause/resume action."""
        with self._lock:
            self._pause_key = key.lower()

    def get_stem_keys(self) -> list[str]:
        with self._lock:
            return list(self._stem_keys)

    def get_pause_key(self) -> str:
        with self._lock:
            return self._pause_key

    def stop(self):
        if self._listener:
            try:
                self._listener.stop()
            except Exception:
                pass

    # ── Internal ──────────────────────────────────────────────────

    @staticmethod
    def _key_str(key) -> str:
        """Convert a pynput key object to a lowercase string."""
        # KeyCode objects have .char (may be None for OEM/dead keys)
        try:
            if key.char is not None:
                return key.char.lower()
        except AttributeError:
            pass
        # Key enum objects have .name (space, tab, f1, …)
        try:
            return key.name.lower()
        except AttributeError:
            return ""                         # unknown key — ignore safely

    def _start_listener(self):
        try:
            from pynput import keyboard as _kb

            _CTRL_KEYS = {_kb.Key.ctrl_l, _kb.Key.ctrl_r}

            # Keys that should never be passed to bare-key callbacks
            _MODIFIER_KEYS = {
                _kb.Key.ctrl_l, _kb.Key.ctrl_r,
                _kb.Key.alt_l, _kb.Key.alt_r,
                _kb.Key.shift_l, _kb.Key.shift_r,
                _kb.Key.cmd, _kb.Key.caps_lock,
            }

            _ALT_KEYS = {_kb.Key.alt_l, _kb.Key.alt_r}

            def on_press(key):
                if key in _CTRL_KEYS:
                    with self._lock:
                        self._ctrl_held = True
                    return
                if key in _ALT_KEYS:
                    if self._on_alt_press:
                        self._on_alt_press()
                    return
                if key in _MODIFIER_KEYS:
                    return

                key_str = self._key_str(key)

                if not self._ctrl_held:
                    # Bare key (no Ctrl) — fire global soundboard callback
                    if self._on_bare_key:
                        self._on_bare_key(key_str)
                    return

                # Ctrl+key — stem / pause hotkeys
                with self._lock:
                    stems = list(self._stem_keys)
                    pause = self._pause_key
                try:
                    slot = stems.index(key_str)
                    if self._on_stem_toggle:
                        self._on_stem_toggle(slot)
                    return
                except ValueError:
                    pass
                if key_str == pause and self._on_pause_toggle:
                    self._on_pause_toggle()

            def on_release(key):
                if key in _CTRL_KEYS:
                    with self._lock:
                        self._ctrl_held = False

            self._listener = _kb.Listener(on_press=on_press, on_release=on_release)
            self._listener.daemon = True
            self._listener.start()
            print("[StemHotkey] Active — Ctrl+Q/W/E/R/T = stems, Ctrl+P = pause")
        except Exception as exc:
            print(f"[StemHotkey] Failed to start listener: {exc}")


# ── Gesture enum ──────────────────────────────────────────────────────────────

class Gesture(Enum):
    NONE = auto()
    OPEN_PALM = auto()
    FIST = auto()
    SWIPE_LEFT = auto()
    SWIPE_RIGHT = auto()
    # Single-finger directional gestures — one finger isolated, tip above/below wrist
    # Up = fade that stem in;  Down = fade that stem out
    INDEX_STEM_UP   = auto()
    INDEX_STEM_DOWN = auto()
    MIDDLE_STEM_UP  = auto()
    MIDDLE_STEM_DOWN = auto()
    RING_STEM_UP    = auto()
    RING_STEM_DOWN  = auto()
    PINKY_STEM_UP   = auto()
    PINKY_STEM_DOWN = auto()
    THUMB_STEM_UP   = auto()
    THUMB_STEM_DOWN = auto()


GESTURE_ACTIONS = {
    # All-hand gestures → master-volume fade only (siloed)
    Gesture.OPEN_PALM:        "fade_in",
    Gesture.FIST:             "fade_out",
    Gesture.SWIPE_LEFT:       "fade_out",
    Gesture.SWIPE_RIGHT:      "fade_in",
    # Single-finger stems — defaults match index=bass, middle=drums,
    # ring=guitar, pinky=other, thumb=piano
    Gesture.INDEX_STEM_UP:    "index_stem_up",
    Gesture.INDEX_STEM_DOWN:  "index_stem_down",
    Gesture.MIDDLE_STEM_UP:   "middle_stem_up",
    Gesture.MIDDLE_STEM_DOWN: "middle_stem_down",
    Gesture.RING_STEM_UP:     "ring_stem_up",
    Gesture.RING_STEM_DOWN:   "ring_stem_down",
    Gesture.PINKY_STEM_UP:    "pinky_stem_up",
    Gesture.PINKY_STEM_DOWN:  "pinky_stem_down",
    Gesture.THUMB_STEM_UP:    "thumb_stem_up",
    Gesture.THUMB_STEM_DOWN:  "thumb_stem_down",
}


@dataclass
class GestureEvent:
    gesture: Gesture
    action: str
    confidence: float
    timestamp: float


def list_cameras(max_check: int = 5) -> list[tuple[int, str]]:
    """Return list of (index, name) for available cameras."""
    if not HAS_MEDIAPIPE or not _lazy_import():
        return []
    import sys as _sys
    backend = cv2.CAP_DSHOW if _sys.platform == "win32" else cv2.CAP_ANY
    available = []
    for i in range(max_check):
        cap = cv2.VideoCapture(i, backend)
        if cap.isOpened():
            available.append((i, f"Camera {i}"))
            cap.release()
    return available


class GestureDetector:
    """
    Captures webcam frames, runs MediaPipe HandLandmarker (Tasks API),
    classifies gestures via landmark geometry, and calls
    on_gesture(GestureEvent) when detected.
    """

    def __init__(
        self,
        on_gesture: Callable[[GestureEvent], None],
        camera_index: int = 0,
        cooldown_seconds: float = 1.0,
        show_preview: bool = False,
        frame_callback: Optional[Callable] = None,
        on_volume_change: Optional[Callable[[float], None]] = None,
        on_bpm_up: Optional[Callable[[], None]] = None,
        use_push_to_detect: bool = True,
    ):
        self.on_gesture = on_gesture
        self.camera_index = camera_index
        self.cooldown_seconds = cooldown_seconds
        self.show_preview = show_preview
        self.frame_callback = frame_callback

        # Continuous gesture callbacks
        self.on_volume_change = on_volume_change
        self.on_bpm_up = on_bpm_up

        self._stop_event = Event()
        self._thread: Optional[Thread] = None

        self._wrist_history: list[tuple[float, float]] = []
        self._swipe_window = 0.4
        self._swipe_threshold = 0.25

        self._last_fired: dict[Gesture, float] = {}
        self._current_gesture: str = "NONE"

        # How far (in normalised Y) the fingertip must be past the PIP joint
        # to count as clearly extended (OPEN_PALM) or clearly closed (FIST).
        # Raise these values to make those gestures harder to trigger.
        self._palm_margin: float = 0.06  # tip must be 6% above PIP to count as extended
        self._fist_margin: float = 0.06  # tip must be 6% below PIP to count as closed

        self._latest_result = None
        self._result_lock = Lock()

        # Continuous gesture controllers
        self._rotation_ctrl = RotationVolumeController()
        # self._bpm_ctrl = BPMFlickController()  # BPM flick shelved
        # When > time.time(), rotation volume updates are suppressed so a
        # discrete fade gesture isn't immediately overridden by the next frame.
        self._volume_locked_until: float = 0.0

        # Push-to-detect: gate gestures/speech behind held keys
        self._ptd: Optional[PushToDetectManager] = (
            PushToDetectManager() if use_push_to_detect else None
        )

    @property
    def current_gesture(self) -> str:
        return self._current_gesture

    @property
    def ptd_gesture_active(self) -> bool:
        """True when the gesture hold-key is pressed (or no PTD configured)."""
        if self._ptd is None:
            return True
        return self._ptd.gesture_enabled

    @property
    def ptd_speech_active(self) -> bool:
        """True when the speech hold-key is pressed (or no PTD configured)."""
        if self._ptd is None:
            return True
        return self._ptd.speech_enabled

    def start(self):
        if not HAS_MEDIAPIPE or not _lazy_import():
            print("[GestureDetector] mediapipe/cv2 not available.")
            return
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3.0)
        if self._ptd:
            self._ptd.stop()

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _run_loop(self):
        if not ensure_model():
            print("[GestureDetector] Cannot start without model file.")
            return

        # On Windows use DirectShow — avoids MSMF frames-not-reading issues
        # and suppresses depth-sensor probe errors from other backends.
        import sys as _sys
        backend = cv2.CAP_DSHOW if _sys.platform == "win32" else cv2.CAP_ANY
        cap = cv2.VideoCapture(self.camera_index, backend)
        if not cap.isOpened():
            print(f"[GestureDetector] Cannot open camera {self.camera_index}")
            return
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        def _result_cb(result, image, timestamp_ms):
            with self._result_lock:
                self._latest_result = result

        options = mp_vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=MODEL_PATH),
            running_mode=mp_vision.RunningMode.LIVE_STREAM,
            num_hands=1,
            min_hand_detection_confidence=0.7,
            min_hand_presence_confidence=0.6,
            min_tracking_confidence=0.6,
            result_callback=_result_cb,
        )

        try:
            with mp_vision.HandLandmarker.create_from_options(options) as landmarker:
                while not self._stop_event.is_set():
                    ret, frame = cap.read()
                    if not ret:
                        continue

                    frame = cv2.flip(frame, 1)
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    landmarker.detect_async(mp_image, int(time.time() * 1000))

                    with self._result_lock:
                        result = self._latest_result

                    gesture = Gesture.NONE
                    confidence = 0.0

                    if result and result.hand_landmarks:
                        landmarks = result.hand_landmarks[0]
                        handedness = (
                            result.handedness[0][0].category_name
                            if result.handedness else "Right"
                        )

                        gesture_gate = self._ptd is None or self._ptd.gesture_enabled

                        if gesture_gate:
                            # ── Discrete gesture classification ───────────
                            gesture, confidence = self._classify_gesture(landmarks, handedness)

                            # ── Rotation volume (suppressed briefly after a fade gesture) ──
                            new_vol = self._rotation_ctrl.update(landmarks)
                            if self.on_volume_change and time.time() >= self._volume_locked_until:
                                self.on_volume_change(new_vol)

                            # ── BPM upward flick — shelved ──
                            # bpm_delta = self._bpm_ctrl.update(landmarks)
                            # if bpm_delta and gesture == Gesture.NONE and self.on_bpm_up:
                            #     self.on_bpm_up()
                        else:
                            # Key not held — reset rotation so it doesn't jump on next press
                            self._rotation_ctrl.reset()
                            gesture = Gesture.NONE
                            confidence = 0.0

                        if self.show_preview or self.frame_callback:
                            self._draw_landmarks(frame, landmarks)

                    self._current_gesture = gesture.name

                    if gesture != Gesture.NONE:
                        self._try_fire(gesture, confidence)

                    if self.frame_callback:
                        self.frame_callback(frame, gesture.name)
                    elif self.show_preview:
                        cv2.imshow("ConductorSBN - Gesture Preview", frame)
                        if cv2.waitKey(1) & 0xFF == ord("q"):
                            break
                    else:
                        time.sleep(0.03)
        finally:
            cap.release()
            if self.show_preview:
                cv2.destroyAllWindows()

    def _draw_landmarks(self, frame, landmarks):
        h, w = frame.shape[:2]
        pts = [(int(lm.x * w), int(lm.y * h)) for lm in landmarks]
        connections = [
            (0,1),(1,2),(2,3),(3,4),
            (0,5),(5,6),(6,7),(7,8),
            (0,9),(9,10),(10,11),(11,12),
            (0,13),(13,14),(14,15),(15,16),
            (0,17),(17,18),(18,19),(19,20),
            (5,9),(9,13),(13,17),
        ]
        for a, b in connections:
            cv2.line(frame, pts[a], pts[b], (0, 220, 100), 2)
        for p in pts:
            cv2.circle(frame, p, 4, (255, 255, 255), -1)

    def _classify_gesture(self, landmarks, handedness: str) -> tuple[Gesture, float]:
        lm = landmarks
        wrist_y = lm[0].y

        # ── Swipe detection (horizontal wrist movement history) ────────────
        now = time.time()
        self._wrist_history.append((lm[0].x, now))
        self._wrist_history = [(x, t) for x, t in self._wrist_history
                               if now - t < self._swipe_window]
        if len(self._wrist_history) >= 5:
            xs = [x for x, _ in self._wrist_history]
            delta = xs[-1] - xs[0]
            if abs(delta) > self._swipe_threshold:
                return (
                    Gesture.SWIPE_RIGHT if delta > 0 else Gesture.SWIPE_LEFT,
                    min(abs(delta) / 0.5, 1.0),
                )

        # ── Single-finger directional detection ────────────────────────────
        # Measure each fingertip's vertical displacement from the wrist.
        # Positive = tip is ABOVE the wrist (pointing up).
        # Negative = tip is BELOW the wrist (hand tilted / pointing down).
        #
        # Thumb is checked separately: including it in the shared count caused false
        # negatives because the thumb often drifts above the AWAY threshold when
        # another finger is pointing up, making total_active == 2 and suppressing
        # the valid single-finger gesture.
        FINGER_TIP_IDS = [8, 12, 16, 20]    # index, middle, ring, pinky (no thumb)
        THUMB_TIP_ID = 4
        AWAY = 0.15                           # min fraction of frame height above/below wrist
        THUMB_AWAY = 0.22                     # stricter threshold for thumb (drifts more)

        vert = [wrist_y - lm[t].y for t in FINGER_TIP_IDS]
        thumb_vert = wrist_y - lm[THUMB_TIP_ID].y

        far_above = [(i, v) for i, v in enumerate(vert) if v >  AWAY]
        far_below = [(i, v) for i, v in enumerate(vert) if v < -AWAY]
        total_active = len(far_above) + len(far_below)

        _FINGER_UP = [Gesture.INDEX_STEM_UP,  Gesture.MIDDLE_STEM_UP,
                      Gesture.RING_STEM_UP,   Gesture.PINKY_STEM_UP]
        _FINGER_DN = [Gesture.INDEX_STEM_DOWN, Gesture.MIDDLE_STEM_DOWN,
                      Gesture.RING_STEM_DOWN,  Gesture.PINKY_STEM_DOWN]

        if total_active == 1:
            if far_above:
                return _FINGER_UP[far_above[0][0]], 0.9
            else:
                return _FINGER_DN[far_below[0][0]], 0.9

        # Thumb check — only when no other finger is clearly in the far zone
        if total_active == 0:
            if thumb_vert > THUMB_AWAY:
                return Gesture.THUMB_STEM_UP, 0.9
            elif thumb_vert < -THUMB_AWAY:
                return Gesture.THUMB_STEM_DOWN, 0.9

        # ── OPEN_PALM / FIST (all four non-thumb fingers together) ──────────
        finger_tips = [8, 12, 16, 20]
        finger_pips = [6, 10, 14, 18]
        if handedness == "Right":
            thumb_extended = lm[4].x > lm[3].x
        else:
            thumb_extended = lm[4].x < lm[3].x

        clearly_extended = all(
            lm[t].y < lm[p].y - self._palm_margin
            for t, p in zip(finger_tips, finger_pips)
        )
        clearly_closed = all(
            lm[t].y > lm[p].y + self._fist_margin
            for t, p in zip(finger_tips, finger_pips)
        )

        if clearly_extended and thumb_extended:
            return Gesture.OPEN_PALM, 0.9
        if clearly_closed and not thumb_extended:
            return Gesture.FIST, 0.9

        return Gesture.NONE, 0.0

    def sync_rotation_volume(self, v: float):
        """
        Sync the rotation controller's volume baseline to v.
        Call this after a discrete gesture changes the master volume so the
        rotation controller starts from the correct position when it resumes.
        """
        self._rotation_ctrl.set_volume(v)

    def _try_fire(self, gesture: Gesture, confidence: float):
        now = time.time()
        if now - self._last_fired.get(gesture, 0.0) < self.cooldown_seconds:
            return
        self._last_fired[gesture] = now
        action = GESTURE_ACTIONS.get(gesture, "unknown")
        # Suppress rotation volume overrides for 2.5 s after a fade action fires,
        # so the discrete gesture has time to complete without being reverted.
        if action in ("fade_in", "fade_out"):
            self._volume_locked_until = now + 2.5
        event = GestureEvent(gesture=gesture, action=action,
                             confidence=confidence, timestamp=now)
        print(f"[Gesture] {gesture.name} -> {action} (conf={confidence:.2f})")
        self.on_gesture(event)


if __name__ == "__main__":
    def _print(event: GestureEvent):
        print(f"  >>> {event.action}")

    d = GestureDetector(on_gesture=_print, show_preview=True, cooldown_seconds=1.5)
    print("Starting (press Q in preview window to quit)...")
    d.start()
    try:
        while d.is_running:
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    finally:
        d.stop()
