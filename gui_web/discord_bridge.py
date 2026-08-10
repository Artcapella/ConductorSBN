"""
gui_web/discord_bridge.py — Converts AdaptiveMixer output to Discord PCM frames.

Mixer produces:  44100 Hz, float32, stereo, ~1024-frame blocks  (~23 ms each)
Discord expects: 48000 Hz, int16-LE, stereo, exactly 3840 bytes  (960 frames, 20 ms)

Resample ratio: 48000/44100 = 160/147.  soxr.ResampleStream is stateful across
blocks so there are no clicks at block boundaries.

Underruns (FIFO empty) emit silence — never b'' — so discord.py never stops playback.
"""
from __future__ import annotations

import collections
import threading
from typing import TYPE_CHECKING

import numpy as np

try:
    import soxr as _soxr
    _SOXR_AVAILABLE = True
except ImportError:
    _SOXR_AVAILABLE = False

MIXER_SR       = 44100
DISCORD_SR     = 48000
CHANNELS       = 2
DISCORD_FRAMES = 960                            # 20 ms @ 48 kHz
DISCORD_BYTES  = DISCORD_FRAMES * CHANNELS * 2  # 3840 bytes

SILENCE = b"\x00" * DISCORD_BYTES

# Cap FIFO at 64 frames = ~1.28 s; protects against runaway buffer on slow consumers
_MAX_SAMPLES = DISCORD_FRAMES * CHANNELS * 64


class DiscordBridge:
    """
    Thread-safe bridge between the mixer tap and discord.py's AudioSource.read().

    push() is called from the feeder thread; next_frame() from discord.py's player
    thread.  The two threads never share a numpy view: push() copies the resampled
    output, next_frame() reads from independent blocks.
    """

    def __init__(self) -> None:
        if not _SOXR_AVAILABLE:
            raise RuntimeError("soxr is required: pip install soxr")
        self._resampler = _soxr.ResampleStream(
            MIXER_SR, DISCORD_SR, CHANNELS,
            quality="HQ", dtype="float32",
        )
        # FIFO as deque of flat (interleaved) float32 numpy arrays
        self._blocks: collections.deque[np.ndarray] = collections.deque()
        self._sample_count: int = 0  # total interleaved float32 samples in FIFO
        self._offset: int = 0        # read offset into self._blocks[0]
        self._lock = threading.Lock()
        self._closed: bool = False

    # ── Producer side (feeder thread) ────────────────────────────────────────

    def push(self, block: np.ndarray) -> None:
        """
        Accept a (frames, 2) float32 block, resample to 48 kHz, and enqueue.
        Called from the feeder daemon thread — must not block.
        """
        if self._closed:
            return
        resampled: np.ndarray = self._resampler.resample_chunk(
            block, end_of_input=False
        )
        # (N, 2) row-major → flatten → [L0, R0, L1, R1, …]
        flat = resampled.reshape(-1).copy()
        with self._lock:
            self._blocks.append(flat)
            self._sample_count += len(flat)
            # Drop oldest blocks on overflow (never block the caller)
            while self._sample_count > _MAX_SAMPLES and self._blocks:
                front = self._blocks[0]
                dropped = len(front) - self._offset
                self._blocks.popleft()
                self._offset = 0
                self._sample_count -= dropped

    # ── Consumer side (discord.py player thread) ──────────────────────────────

    def next_frame(self) -> bytes:
        """
        Return exactly 3840 bytes (960 stereo int16-LE samples at 48 kHz).
        Pads with silence on underrun — never returns b''.
        """
        if self._closed:
            return SILENCE

        needed = DISCORD_FRAMES * CHANNELS  # 1920 interleaved samples
        out = np.zeros(needed, dtype=np.float32)
        written = 0

        with self._lock:
            while written < needed and self._blocks:
                block = self._blocks[0]
                avail = len(block) - self._offset
                take = min(avail, needed - written)
                out[written:written + take] = block[self._offset:self._offset + take]
                written += take
                self._sample_count -= take
                self._offset += take
                if self._offset >= len(block):
                    self._blocks.popleft()
                    self._offset = 0

        # Silence padding for underrun (out is already zero-initialised)
        np.clip(out, -1.0, 1.0, out=out)
        return (out * 32767.0).astype("<i2").tobytes()

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def close(self) -> None:
        self._closed = True
        with self._lock:
            self._blocks.clear()
            self._sample_count = 0
            self._offset = 0


# ---------------------------------------------------------------------------
# MixerAudioSource — defined only when discord.py is importable
# ---------------------------------------------------------------------------
try:
    import discord as _discord

    class MixerAudioSource(_discord.AudioSource):
        """discord.py AudioSource backed by a DiscordBridge."""

        def __init__(self, bridge: DiscordBridge) -> None:
            self._bridge = bridge

        def is_opus(self) -> bool:
            return False  # raw PCM; discord.py encodes to Opus internally

        def read(self) -> bytes:
            return self._bridge.next_frame()

        def cleanup(self) -> None:
            self._bridge.close()

except ImportError:
    pass  # MixerAudioSource unavailable without discord.py — DiscordBackend guards this
