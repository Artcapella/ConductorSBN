"""
MixerGestureController — Maps hand gestures to adaptive mixer commands.
"""

from typing import Optional
from .mixer import AdaptiveMixer

# Maps the finger name (from action strings like "index_stem_up") to a slot index.
# Slots correspond to the ordered entries in _stem_combo_targets.
FINGER_SLOT_MAP = {
    "index":  0,  # bass (default)
    "middle": 1,  # drums
    "ring":   2,  # guitar
    "pinky":  3,  # other
    "thumb":  4,  # piano
}

# Default stem name keywords to search for when auto-assigning slots.
# Each tuple lists candidate substrings to match against stem IDs (case-insensitive).
_AUTO_ASSIGN_KEYWORDS = [
    ("bass", "low"),            # slot 0 → index
    ("drum", "beat", "perc"),   # slot 1 → middle
    ("guitar", "gtr", "str"),   # slot 2 → ring
    ("other", "pad", "misc",
     "lead", "melody"),         # slot 3 → pinky
    ("piano", "key", "synth",
     "organ"),                  # slot 4 → thumb
]


class MixerGestureController:
    """
    Translates hand gesture events into AdaptiveMixer commands.

    All routing goes through process_gesture() → app._handle_mixer_action().
    This class provides helpers called by the app for continuous gestures
    (rotation volume, BPM flick) and stem directional control.
    """

    def __init__(self, mixer: AdaptiveMixer):
        self._mixer = mixer
        self._view = None
        # Ordered stem IDs for the 5 finger slots (index, middle, ring, pinky, thumb)
        self._stem_combo_targets: list[str] = ["", "", "", "", ""]

    def set_view(self, view):
        self._view = view

    def _notify_view(self):
        if self._view is not None:
            try:
                self._view.on_gesture_changed()
            except Exception:
                pass

    def process_gesture(self, gesture_name: str, confidence: float = 1.0):
        """No-op: all routing now goes through _handle_mixer_action in app.py."""
        pass

    # ── Continuous gesture handlers ───────────────────────────────────────────

    def handle_volume_change(self, volume: float):
        """Called per-frame with the rotation-derived master volume (0.0–1.0)."""
        if self._mixer:
            self._mixer.set_master_volume(volume)

    def handle_bpm_up(self):
        """Raises BPM by 5 on each upward wrist flick."""
        if self._mixer and self._mixer.clock:
            current = self._mixer.clock.bpm
            new_bpm = min(200, current + 5)
            self._mixer.clock.set_bpm(new_bpm)
            print(f"[MixerGesture] BPM: {current} → {new_bpm}")

    def handle_stem_direction(self, finger: str, direction: str):
        """
        Fade a stem in (direction='up') or out (direction='down') based on which
        finger triggered the gesture. Uses the slot assignment in _stem_combo_targets.
        """
        slot = FINGER_SLOT_MAP.get(finger)
        if slot is None:
            return
        stem_id = self._stem_combo_targets[slot] if slot < len(self._stem_combo_targets) else ""
        if not stem_id:
            print(f"[MixerGesture] No stem assigned to {finger} (slot {slot})")
            return

        if direction == "up":
            # Bring stem to its scene default volume
            default_vol = 0.8
            if self._mixer._scene_config:
                cfg = self._mixer._scene_config.get("stems", {}).get(stem_id, {})
                default_vol = cfg.get("default_volume", 0.8)
            self._mixer.set_stem_volume(stem_id, default_vol, fade_seconds=1.0)
            print(f"[MixerGesture] {finger} up → '{stem_id}' fade in ({default_vol:.2f})")
        else:
            self._mixer.set_stem_volume(stem_id, 0.0, fade_seconds=1.0)
            print(f"[MixerGesture] {finger} down → '{stem_id}' fade out")

        self._notify_view()

    # ── Stem slot management ──────────────────────────────────────────────────

    def set_stem_combo_targets(self, stem_ids: list[str]):
        """Set the 5 finger→stem assignments directly."""
        padded = list(stem_ids) + [""] * 5
        self._stem_combo_targets = padded[:5]

    def auto_set_stem_targets(self,
                              exclude_keywords: tuple[str, ...] = ("vocal", "voice", "vox")):
        """
        Auto-populate finger slots from the loaded scene, skipping vocal stems.
        Tries to match each slot's expected instrument keywords first; remaining
        unmatched stems fill open slots in order.
        """
        if not self._mixer or not self._mixer._scene_config:
            return

        all_stems = [
            sid for sid in self._mixer._scene_config.get("stems", {})
            if not any(kw in sid.lower() for kw in exclude_keywords)
        ]

        result = [""] * 5

        # First pass: match by keyword
        used = set()
        for slot, keywords in enumerate(_AUTO_ASSIGN_KEYWORDS):
            for sid in all_stems:
                if sid in used:
                    continue
                if any(kw in sid.lower() for kw in keywords):
                    result[slot] = sid
                    used.add(sid)
                    break

        # Second pass: fill empty slots with remaining stems in order
        remaining = [s for s in all_stems if s not in used]
        for slot in range(5):
            if not result[slot] and remaining:
                result[slot] = remaining.pop(0)

        self._stem_combo_targets = result
        print(f"[MixerGesture] Auto-assigned stems: {result}")

    # ── Legacy / unused ───────────────────────────────────────────────────────

    def set_intensity(self, level: int):
        """Kept for backward compatibility with keyboard controller."""
        self._mixer.set_intensity(max(0, min(level, 3)))

    def reset(self):
        pass
