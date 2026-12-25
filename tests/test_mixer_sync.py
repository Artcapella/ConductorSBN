"""
Stem alignment in AdaptiveMixer.

Every scene stem must be read at one shared transport position:
  * a muted stem keeps time and resumes in sync when unmuted
  * stems of different lengths loop together at the longest stem
  * seek / playback position use the shared transport

The audio callback is driven directly — no sound device required. Each test
stem stores its frame index in the sample values, so the output reveals
exactly which frame every stem played.
"""
from __future__ import annotations

import json

import numpy as np
import pytest

sf = pytest.importorskip("soundfile")
pytest.importorskip("sounddevice")

from adaptive_mixer.mixer import AdaptiveMixer  # noqa: E402
from adaptive_mixer.stem_player import StemPlayer  # noqa: E402

SR = 44100
BLOCK = 1024


def _write_stem(path, n_frames: int, scale: float = 1e-6) -> None:
    """Stereo WAV whose sample value at frame i is i * scale."""
    ramp = (np.arange(n_frames, dtype=np.float64) * scale).astype(np.float32)
    sf.write(str(path), np.column_stack([ramp, ramp]), SR, subtype="FLOAT")


def _make_scene(tmp_path, lengths: dict, always_on: set) -> str:
    stems = {}
    for name, n in lengths.items():
        _write_stem(tmp_path / f"{name}.wav", n)
        stems[name] = {"file": f"{name}.wav", "default_volume": 1.0,
                       "always_on": name in always_on}
    (tmp_path / "scene.json").write_text(json.dumps({"name": "t", "stems": stems}))
    return str(tmp_path)


@pytest.fixture
def mixer():
    m = AdaptiveMixer()
    m._master_effects = None     # keep output a pure sum of stems
    m._master_volume = 1.0
    return m


def _render(m: AdaptiveMixer, frames: int = BLOCK) -> np.ndarray:
    out = np.zeros((frames, 2), dtype=np.float32)
    m._audio_callback(out, frames, None, None)
    return out[:, 0]


def _frames_played(out: np.ndarray, gain: float = 1.0) -> np.ndarray:
    return np.rint(out / (1e-6 * gain)).astype(np.int64)


class TestMutedStemKeepsTime:
    def test_unmuted_stem_resumes_at_transport_position(self, mixer, tmp_path):
        scene = _make_scene(tmp_path, {"a": 200_000, "b": 200_000}, always_on={"a"})
        mixer.load_scene(scene)
        for _ in range(50):                      # b is muted for 50 blocks
            _render(mixer)
        pos_before = mixer._position
        mixer._stems["a"].mute(fade_seconds=0)
        mixer._stems["b"].unmute(1.0, fade_seconds=0)
        played = _frames_played(_render(mixer))
        # b must play the transport's frames, not restart from 0
        assert played[0] == pos_before == 50 * BLOCK
        assert np.array_equal(played, np.arange(pos_before, pos_before + BLOCK))

    def test_two_stems_sum_sample_aligned_after_toggle(self, mixer, tmp_path):
        scene = _make_scene(tmp_path, {"a": 200_000, "b": 200_000}, always_on={"a"})
        mixer.load_scene(scene)
        for _ in range(10):
            _render(mixer)
        mixer.toggle_stem("b", fade_seconds=0)
        start = mixer._position
        out = _render(mixer)
        # a + b at the same frame → exactly 2 × frame index
        expected = np.arange(start, start + BLOCK) * 2
        assert np.array_equal(_frames_played(out), expected)


class TestDifferentLengths:
    def test_scene_loops_at_longest_stem(self, mixer, tmp_path):
        scene = _make_scene(tmp_path, {"long": 3000, "short": 2000},
                            always_on={"long", "short"})
        mixer.load_scene(scene)
        assert mixer.get_playback_position() == (0.0, 3000 / SR)
        out = np.concatenate([_render(mixer) for _ in range(6)])   # 6144 frames
        t = np.arange(out.size) % 3000                              # transport frame
        short = np.where(t < 2000, t, 0)                            # silent past its end
        assert np.array_equal(_frames_played(out), t + short)

    def test_independent_overlay_cursor_advances_while_muted(self, tmp_path):
        _write_stem(tmp_path / "m.wav", 5000)
        stem = StemPlayer(str(tmp_path / "m.wav"))
        assert not stem.read_chunk(1500).any()     # muted → silence
        stem.unmute(1.0, fade_seconds=0)
        played = _frames_played(stem.read_chunk(10)[:, 0])
        assert played[0] == 1500                   # kept time while muted


class TestSeek:
    def test_seek_moves_every_stem(self, mixer, tmp_path):
        scene = _make_scene(tmp_path, {"a": 100_000, "b": 100_000}, always_on={"a", "b"})
        mixer.load_scene(scene)
        mixer.seek(1.0)
        assert mixer.get_playback_position()[0] == pytest.approx(1.0)
        played = _frames_played(_render(mixer))
        assert np.array_equal(played, (np.arange(SR, SR + BLOCK)) * 2)

    def test_seek_clamped_to_scene_length(self, mixer, tmp_path):
        scene = _make_scene(tmp_path, {"a": 1000}, always_on={"a"})
        mixer.load_scene(scene)
        mixer.seek(999.0)
        assert mixer._position == 999
        mixer.seek(-5)
        assert mixer._position == 0


class TestFadeEnvelope:
    def test_fade_out_completes_while_reading(self, mixer, tmp_path):
        scene = _make_scene(tmp_path, {"a": 200_000}, always_on={"a"})
        mixer.load_scene(scene)
        mixer._stems["a"].mute(fade_seconds=BLOCK * 2 / SR)
        _render(mixer)
        _render(mixer)
        assert mixer._stems["a"].current_volume == 0.0
        assert not _render(mixer).any()
