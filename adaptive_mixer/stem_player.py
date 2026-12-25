"""
StemPlayer — Reads audio from a WAV/OGG file and provides sample chunks with gain envelope.

Each StemPlayer holds a pre-loaded numpy array of audio data and a read cursor.
Supports looping, volume control with smooth ramping (vectorized), and mute/unmute.
"""

import numpy as np
from pathlib import Path


class StemPlayer:
    def __init__(self, file_path: str, sample_rate: int = 44100, channels: int = 2):
        """
        Load an audio file into memory.

        Args:
            file_path: Path to WAV or OGG file.
            sample_rate: Expected sample rate. Raises ValueError if file differs.
            channels: Expected number of channels (2 for stereo).
        """
        try:
            import soundfile as sf
        except ImportError as exc:
            raise ImportError(
                "soundfile is required to load stems. Install it via the Setup view."
            ) from exc

        self.file_path = Path(file_path)
        self.name = self.file_path.stem

        data, file_sr = sf.read(str(file_path), dtype='float32', always_2d=True)

        if file_sr != sample_rate:
            raise ValueError(
                f"Stem '{self.name}' has sample rate {file_sr}, expected {sample_rate}. "
                f"Pre-convert all stems to {sample_rate} Hz."
            )

        if data.shape[1] != channels:
            if data.shape[1] == 1 and channels == 2:
                data = np.column_stack([data[:, 0], data[:, 0]])
            else:
                raise ValueError(
                    f"Stem '{self.name}' has {data.shape[1]} channels, expected {channels}."
                )

        self._data: np.ndarray = data
        self._cursor: int = 0
        self._total_frames: int = data.shape[0]
        self._channels: int = channels
        self._sample_rate: int = sample_rate

        self._current_volume: float = 0.0
        self._target_volume: float = 0.0
        self._volume_ramp_per_sample: float = 0.0
        self._muted: bool = True

        self.loop: bool = True

    @property
    def current_volume(self) -> float:
        return self._current_volume

    @property
    def is_audible(self) -> bool:
        return self._current_volume > 0.001 or self._target_volume > 0.001

    def set_target_volume(self, volume: float, fade_seconds: float = 1.0):
        """Set volume target with fade duration. Volume is 0.0 to 1.0."""
        self._target_volume = max(0.0, min(1.0, volume))
        if fade_seconds <= 0:
            self._current_volume = self._target_volume
            self._volume_ramp_per_sample = 0.0
        else:
            total_samples = int(fade_seconds * self._sample_rate)
            if total_samples > 0:
                self._volume_ramp_per_sample = (
                    (self._target_volume - self._current_volume) / total_samples
                )
            else:
                self._current_volume = self._target_volume
                self._volume_ramp_per_sample = 0.0

    def mute(self, fade_seconds: float = 1.0):
        """Fade to silence."""
        self._muted = True
        self.set_target_volume(0.0, fade_seconds)

    def unmute(self, volume: float = 0.5, fade_seconds: float = 1.0):
        """Fade in to specified volume."""
        self._muted = False
        self.set_target_volume(volume, fade_seconds)

    @property
    def total_frames(self) -> int:
        return self._total_frames

    def reset_cursor(self):
        """Reset playback to the beginning."""
        self._cursor = 0

    def _advance_gain(self, num_frames: int):
        """
        Advance the volume envelope by num_frames.

        Returns a scalar gain when the volume is steady, or a per-frame
        float32 array while a fade is in progress.
        """
        if self._volume_ramp_per_sample == 0.0:
            return self._current_volume

        start_vol = self._current_volume
        end_vol = start_vol + self._volume_ramp_per_sample * num_frames
        lo = min(start_vol, self._target_volume)
        hi = max(start_vol, self._target_volume)
        end_vol = max(lo, min(hi, end_vol))

        gains = np.linspace(start_vol, end_vol, num_frames, dtype=np.float32)
        self._current_volume = float(end_vol)

        # Stop ramping once the target is reached
        if abs(self._current_volume - self._target_volume) < 1e-6:
            self._current_volume = self._target_volume
            self._volume_ramp_per_sample = 0.0
        return gains

    def mix_into(self, out: np.ndarray, start_frame: int) -> None:
        """
        Add this stem's audio for frames [start_frame, start_frame + len(out))
        into *out*, with the volume envelope applied.

        Position is owned by the caller (the mixer's shared transport), so a
        muted stem stays in sync and resumes at the right place. Frames past
        the end of this file are silence. The envelope always advances so
        fades finish on time.
        """
        num_frames = out.shape[0]
        gain = self._advance_gain(num_frames)
        ramping = isinstance(gain, np.ndarray)
        if not ramping and gain <= 0.0:
            return

        end = min(start_frame + num_frames, self._total_frames)
        if end <= start_frame:
            return
        n = end - start_frame
        seg = self._data[start_frame:end]
        if ramping:
            out[:n] += seg * gain[:n, np.newaxis]
        else:
            out[:n] += seg * float(gain)

    def read_chunk(self, num_frames: int) -> np.ndarray:
        """
        Read the next chunk using this stem's own looping cursor, with the
        volume envelope applied. Used for independent overlays (cross-scene
        motifs); scene stems are read through mix_into() at the shared
        transport position instead.

        The cursor advances even while muted, so the stem keeps time.

        Returns numpy array of shape (num_frames, channels), dtype float32.
        """
        output = np.zeros((num_frames, self._channels), dtype=np.float32)
        if self._total_frames == 0:
            return output

        frames_written = 0
        while frames_written < num_frames:
            if self._cursor >= self._total_frames:
                if not self.loop:
                    break
                self._cursor = 0
            n = min(num_frames - frames_written, self._total_frames - self._cursor)
            self.mix_into(output[frames_written:frames_written + n], self._cursor)
            self._cursor += n
            frames_written += n

        return output
