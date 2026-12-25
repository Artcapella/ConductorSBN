"""
AdaptiveMixer — Main audio mixing engine for ConductorSBN.

Opens a sounddevice OutputStream with a callback that reads from StemPlayers,
applies effects, and outputs to hardware.
"""

import collections
import numpy as np
import sounddevice as sd
import json
import threading
from pathlib import Path
from typing import Optional

from .stem_player import StemPlayer
from .beat_clock import BeatClock

try:
    from pedalboard import Pedalboard, Reverb, LowpassFilter
    PEDALBOARD_AVAILABLE = True
except ImportError:
    PEDALBOARD_AVAILABLE = False


class AdaptiveMixer:
    SAMPLE_RATE = 44100
    CHANNELS = 2
    BLOCK_SIZE = 1024  # ~23ms latency @ 44100 Hz
    DEFAULT_FADE_SECONDS = 2.0

    def __init__(self, sample_rate: int = 44100):
        self.SAMPLE_RATE = sample_rate
        self._lock = threading.Lock()
        self._stream: Optional[sd.OutputStream] = None
        self._running = False

        self.clock = BeatClock(bpm=120, time_signature=(4, 4))

        self._stems: dict = {}
        # Shared transport for scene stems: every stem is read at the same
        # frame so they stay sample-aligned regardless of mute state. The
        # scene loops at the longest stem; shorter stems are silent past
        # their end rather than wrapping early.
        self._position: int = 0
        self._length: int = 0
        self._layer_groups: dict = {}
        self._scene_config: Optional[dict] = None

        # Extra stems: loaded from other scenes, not affected by intensity
        # key = "scene_id::stem_id", value = StemPlayer
        self._extra_stems: dict = {}
        self._extra_stem_info: dict = {}  # key -> {"scene_name": str, "stem_id": str, "scene_dir": str}

        self._master_volume: float = 0.8

        # Master effects chain
        self._master_effects = None
        if PEDALBOARD_AVAILABLE:
            self._master_effects = Pedalboard([
                Reverb(room_size=0.3, wet_level=0.15, dry_level=0.85),
            ])

        self._stem_effects: dict = {}
        self._pending_actions: list = []

        # Discord output tap — O(1) append/drop, off by default
        self._tap_enabled: bool = False
        self._tap_deque: collections.deque = collections.deque(maxlen=32)

    # ── Scene Loading ──────────────────────────────────────────────

    def load_scene(self, scene_dir: str, crossfade_seconds: float = 2.0):
        """
        Load a scene from a directory containing scene.json and stem audio files.
        Fades out current scene before loading the new one.

        NOTE: This method blocks for crossfade_seconds when switching scenes.
        Call from a background thread if UI responsiveness is required.
        """
        import time

        scene_path = Path(scene_dir)
        config_path = scene_path / "scene.json"

        if not config_path.exists():
            raise FileNotFoundError(f"No scene.json found in {scene_dir}")

        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)

        # Fade out current stems if playing
        was_playing = self._running
        if was_playing and self._stems:
            with self._lock:
                for stem in self._stems.values():
                    stem.mute(fade_seconds=crossfade_seconds)
            time.sleep(crossfade_seconds + 0.1)

        # Build the new scene's StemPlayers (blocking file I/O) OUTSIDE the
        # lock — the audio callback holds this same lock every block, so
        # doing file I/O inside it would stall audio output for the entire
        # scene-load duration.
        new_stems: dict = {}
        for stem_id, stem_config in config.get("stems", {}).items():
            file_path = scene_path / stem_config["file"]
            if not file_path.exists():
                print(f"[AdaptiveMixer] Warning: Stem file not found: {file_path}")
                continue

            try:
                stem = StemPlayer(
                    str(file_path),
                    sample_rate=self.SAMPLE_RATE,
                    channels=self.CHANNELS,
                )
                stem.loop = True

                if stem_config.get("always_on", False):
                    stem.unmute(
                        volume=stem_config.get("default_volume", 0.5),
                        fade_seconds=2.0 if was_playing else 0.0,
                    )
                else:
                    stem._muted = True
                    stem._current_volume = 0.0
                    stem._target_volume = 0.0

                new_stems[stem_id] = stem
            except Exception as e:
                print(f"[AdaptiveMixer] Error loading stem '{stem_id}': {e}")

        new_layer_groups = config.get("layer_groups", {})

        # Per-stem effects
        new_stem_effects: dict = {}
        if PEDALBOARD_AVAILABLE:
            for stem_id, fx_config in config.get("effects", {}).items():
                effects = []
                if "reverb_room_size" in fx_config:
                    effects.append(Reverb(
                        room_size=fx_config["reverb_room_size"],
                        wet_level=fx_config.get("reverb_wet", 0.3),
                        dry_level=fx_config.get("reverb_dry", 0.7),
                    ))
                if "low_pass_hz" in fx_config:
                    effects.append(LowpassFilter(
                        cutoff_frequency_hz=fx_config["low_pass_hz"]
                    ))
                if effects:
                    new_stem_effects[stem_id] = Pedalboard(effects)

        new_length = max((s.total_frames for s in new_stems.values()), default=0)

        # Swap the new scene in — this part only touches in-memory state
        # (no I/O), so it's safe to do while holding the callback's lock.
        with self._lock:
            self._scene_config = config
            self.clock.bpm = config.get("bpm", 120)
            ts = config.get("time_signature", [4, 4])
            self.clock.beats_per_bar = ts[0]
            self.clock.beat_unit = ts[1]

            self._stems = new_stems
            self._position = 0
            self._length = new_length
            self._stem_effects = new_stem_effects
            self._layer_groups = new_layer_groups

            # Reset extra stem cursors so they restart with the new scene
            for stem in self._extra_stems.values():
                stem.reset_cursor()

        print(f"[AdaptiveMixer] Loaded scene: {config.get('name', scene_dir)}")

    def get_current_scene_name(self) -> str:
        if self._scene_config:
            return self._scene_config.get("name", "Unknown")
        return "No scene loaded"

    # ── Extra Stem Management ──────────────────────────────────────

    def add_extra_stem(self, scene_dir: str, stem_id: str, volume: float = 0.5) -> str:
        """
        Add a stem from any scene directory as an extra overlay track.
        Returns the key used to reference this extra stem.
        Extra stems are not affected by set_intensity() — volume is static.
        """
        scene_path = Path(scene_dir)
        config_path = scene_path / "scene.json"
        if not config_path.exists():
            raise FileNotFoundError(f"No scene.json in {scene_dir}")

        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)

        stem_config = config.get("stems", {}).get(stem_id)
        if not stem_config:
            raise KeyError(f"Stem '{stem_id}' not found in {scene_dir}")

        file_path = scene_path / stem_config["file"]
        if not file_path.exists():
            raise FileNotFoundError(f"Stem file not found: {file_path}")

        scene_name = config.get("name", scene_path.name)
        key = f"{scene_path.name}::{stem_id}"

        stem = StemPlayer(str(file_path), sample_rate=self.SAMPLE_RATE, channels=self.CHANNELS)
        stem.loop = True
        stem.unmute(volume=volume, fade_seconds=0.5)

        with self._lock:
            # Remove old version if re-adding
            if key in self._extra_stems:
                old = self._extra_stems[key]
                old.mute(fade_seconds=0.0)
            self._extra_stems[key] = stem
            self._extra_stem_info[key] = {
                "scene_name": scene_name,
                "stem_id": stem_id,
                "scene_dir": scene_dir,
            }

        print(f"[AdaptiveMixer] Extra stem added: {key}")
        return key

    def remove_extra_stem(self, key: str):
        """Remove an extra stem by key."""
        with self._lock:
            if key in self._extra_stems:
                self._extra_stems[key].mute(fade_seconds=0.5)
                del self._extra_stems[key]
                self._extra_stem_info.pop(key, None)
                print(f"[AdaptiveMixer] Extra stem removed: {key}")

    def set_extra_stem_volume(self, key: str, volume: float, fade_seconds: float = 0.05):
        """Set volume for an extra stem (static — only changed by direct call)."""
        with self._lock:
            if key in self._extra_stems:
                stem = self._extra_stems[key]
                if volume > 0:
                    stem.unmute(volume, fade_seconds)
                else:
                    stem.mute(fade_seconds)

    def get_extra_stem_keys(self) -> list:
        return list(self._extra_stems.keys())

    def get_extra_stem_status(self) -> dict:
        """Return volume/mute status for all extra stems."""
        status = {}
        for key, stem in self._extra_stems.items():
            status[key] = {
                "volume": stem.current_volume,
                "target_volume": stem._target_volume,
                "is_audible": stem.is_audible,
                "muted": stem._muted,
                "info": self._extra_stem_info.get(key, {}),
            }
        return status

    # ── Playback Control ───────────────────────────────────────────

    def start(self):
        """Start the audio output stream and beat clock."""
        if self._running:
            return

        self._running = True
        self.clock.start()
        self.clock.on_bar(self._process_pending_actions)

        self._stream = sd.OutputStream(
            samplerate=self.SAMPLE_RATE,
            blocksize=self.BLOCK_SIZE,
            channels=self.CHANNELS,
            dtype='float32',
            callback=self._audio_callback,
            latency='low',
        )
        self._stream.start()
        print("[AdaptiveMixer] Audio stream started.")

    def stop(self):
        """Stop audio output and clock."""
        self._running = False
        self.clock.stop()
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def _audio_callback(self, outdata: np.ndarray, frames: int, time_info, status):
        """
        sounddevice OutputStream callback.
        Runs in a C-level thread — must be fast and must NOT do I/O.
        """
        # Note: deliberately no print() here even on a non-empty `status` —
        # this callback runs on the realtime audio thread and must not do I/O.
        try:
            mix = np.zeros((frames, self.CHANNELS), dtype=np.float32)

            with self._lock:
                length = self._length
                if length > 0 and self._stems:
                    pos = self._position
                    offset = 0
                    # Split the block at the loop point so every stem wraps
                    # on the same frame.
                    while offset < frames:
                        n = min(frames - offset, length - pos)
                        seg = mix[offset:offset + n]
                        for stem_id, stem in self._stems.items():
                            fx = self._stem_effects.get(stem_id)
                            if fx is not None and stem.is_audible:
                                buf = np.zeros((n, self.CHANNELS), dtype=np.float32)
                                stem.mix_into(buf, pos)
                                seg += fx(buf.T.copy(), self.SAMPLE_RATE, reset=False).T
                            else:
                                stem.mix_into(seg, pos)
                        offset += n
                        pos += n
                        if pos >= length:
                            pos = 0
                    self._position = pos

                for stem in self._extra_stems.values():
                    mix += stem.read_chunk(frames)

            mix *= self._master_volume

            if self._master_effects and PEDALBOARD_AVAILABLE:
                mix_t = mix.T.copy()
                mix_t = self._master_effects(mix_t, self.SAMPLE_RATE, reset=False)
                mix = mix_t.T

            np.clip(mix, -1.0, 1.0, out=mix)

            if self._tap_enabled:
                try:
                    self._tap_deque.append(mix.copy())
                except Exception:
                    pass

            outdata[:] = mix

        except Exception:
            # No print() here — realtime audio thread must not do I/O.
            outdata.fill(0)

    # ── Layer / Stem Control ───────────────────────────────────────

    def set_layer_volume(self, layer_name: str, volume: float,
                         fade_seconds: float = DEFAULT_FADE_SECONDS,
                         quantized: bool = True):
        """Set volume for all stems in a layer group."""
        if quantized:
            with self._lock:
                self._pending_actions.append({
                    "type": "set_layer_volume",
                    "layer": layer_name,
                    "volume": volume,
                    "fade_seconds": fade_seconds,
                })
        else:
            self._apply_layer_volume(layer_name, volume, fade_seconds)

    def _apply_layer_volume(self, layer_name: str, volume: float, fade_seconds: float):
        group = self._layer_groups.get(layer_name, {})
        for stem_id in group.get("stems", []):
            if stem_id in self._stems:
                if volume > 0:
                    self._stems[stem_id].unmute(volume, fade_seconds)
                else:
                    self._stems[stem_id].mute(fade_seconds)

    def set_stem_volume(self, stem_id: str, volume: float,
                        fade_seconds: float = DEFAULT_FADE_SECONDS):
        """Set volume for a specific stem."""
        if stem_id in self._stems:
            if volume > 0:
                self._stems[stem_id].unmute(volume, fade_seconds)
            else:
                self._stems[stem_id].mute(fade_seconds)

    def toggle_stem(self, stem_id: str, fade_seconds: float = DEFAULT_FADE_SECONDS):
        """Toggle a stem on/off."""
        if stem_id in self._stems:
            stem = self._stems[stem_id]
            default_vol = 0.5
            if self._scene_config:
                stem_cfg = self._scene_config.get("stems", {}).get(stem_id, {})
                default_vol = stem_cfg.get("default_volume", 0.5)
            if stem.is_audible:
                stem.mute(fade_seconds)
            else:
                stem.unmute(default_vol, fade_seconds)

    def set_intensity(self, level: int, fade_seconds: float = DEFAULT_FADE_SECONDS):
        """
        Set overall intensity level.
        level 0 = base only, 1 = + peaceful, 2 = + tension, 3 = + combat
        Extra stems are NOT affected by intensity changes.
        """
        for layer_name, group in self._layer_groups.items():
            group_intensity = group.get("intensity", 0)
            for stem_id in group.get("stems", []):
                if stem_id in self._stems:
                    if group_intensity <= level:
                        default_vol = 0.5
                        if self._scene_config:
                            stem_cfg = self._scene_config.get("stems", {}).get(stem_id, {})
                            default_vol = stem_cfg.get("default_volume", 0.5)
                        self._stems[stem_id].unmute(default_vol, fade_seconds)
                    else:
                        self._stems[stem_id].mute(fade_seconds)

    # ── Master Controls ────────────────────────────────────────────

    def set_master_volume(self, volume: float):
        self._master_volume = max(0.0, min(1.0, volume))

    def panic(self, fade_seconds: float = 1.0):
        """Emergency: fade everything to silence."""
        with self._lock:
            for stem in self._stems.values():
                stem.mute(fade_seconds)
            for stem in self._extra_stems.values():
                stem.mute(fade_seconds)

    # ── Quantized Action Processing ────────────────────────────────

    def _process_pending_actions(self, bar_number: int):
        """Called by BeatClock on each bar boundary."""
        with self._lock:
            actions = self._pending_actions.copy()
            self._pending_actions.clear()
        for action in actions:
            if action["type"] == "set_layer_volume":
                self._apply_layer_volume(
                    action["layer"], action["volume"], action["fade_seconds"]
                )

    # ── Status ─────────────────────────────────────────────────────

    def get_playback_position(self) -> tuple:
        """Return (current_seconds, total_seconds) of the shared transport."""
        with self._lock:
            return self._position / self.SAMPLE_RATE, self._length / self.SAMPLE_RATE

    def seek(self, position_seconds: float):
        """Move the shared transport (all scene stems) to position_seconds."""
        with self._lock:
            if self._length <= 0:
                self._position = 0
                return
            frame = int(position_seconds * self.SAMPLE_RATE)
            self._position = max(0, min(frame, self._length - 1))

    def get_stem_status(self) -> dict:
        """Return current volume/mute status of all stems."""
        status = {}
        for stem_id, stem in self._stems.items():
            status[stem_id] = {
                "volume": stem.current_volume,
                "target_volume": stem._target_volume,
                "is_audible": stem.is_audible,
                "muted": stem._muted,
            }
        return status

    def get_layer_names(self) -> list:
        return list(self._layer_groups.keys())

    def get_stem_names(self) -> list:
        return list(self._stems.keys())

    # ── Discord tap ────────────────────────────────────────────────

    def enable_discord_tap(self) -> None:
        self._tap_deque.clear()
        self._tap_enabled = True

    def disable_discord_tap(self) -> None:
        self._tap_enabled = False
        self._tap_deque.clear()

    def pull_tap(self) -> Optional[np.ndarray]:
        """Return the oldest queued block (frames, 2) float32, or None if empty."""
        try:
            return self._tap_deque.popleft()
        except IndexError:
            return None

    # ── Cleanup ────────────────────────────────────────────────────

    def cleanup(self):
        """Release all resources."""
        self.stop()
