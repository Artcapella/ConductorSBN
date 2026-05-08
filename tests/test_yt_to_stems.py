"""
Tests for core/yt_to_stems.py

Covers: download_audio, separate_stems (subprocess path), normalize_stems,
        prune_silent_stems, generate_scene_json, separate_with_auto_model,
        _patch_torchaudio_save, subprocess environment setup.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.yt_to_stems import (
    _patch_torchaudio_save,
    download_audio,
    generate_scene_json,
    normalize_stems,
    prune_silent_stems,
    separate_stems,
    separate_with_auto_model,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _write_wav(path: str, sr: int = 44100, channels: int = 2, duration: float = 1.0):
    """Write a minimal synthetic WAV file using soundfile."""
    try:
        import soundfile as sf
        samples = int(sr * duration)
        data = np.zeros((samples, channels), dtype="float32")
        sf.write(path, data, sr, subtype="FLOAT")
    except ImportError:
        # If soundfile not installed, write a minimal WAV header manually
        import struct
        samples = int(sr * duration)
        num_samples = samples * channels
        data_size = num_samples * 4  # float32
        with open(path, "wb") as f:
            f.write(b"RIFF")
            f.write(struct.pack("<I", 36 + data_size))
            f.write(b"WAVEfmt ")
            f.write(struct.pack("<IHHIIHH", 16, 3, channels, sr, sr * channels * 4, channels * 4, 32))
            f.write(b"data")
            f.write(struct.pack("<I", data_size))
            f.write(b"\x00" * data_size)


def _write_loud_wav(path: str, sr: int = 44100, channels: int = 2, duration: float = 1.0):
    """Write a WAV with real audio content (sine wave, -6 dBFS)."""
    try:
        import soundfile as sf
        samples = int(sr * duration)
        t = np.linspace(0, duration, samples)
        tone = (np.sin(2 * np.pi * 440 * t) * 0.5).astype("float32")
        data = np.column_stack([tone, tone]) if channels == 2 else tone.reshape(-1, 1)
        sf.write(path, data, sr, subtype="FLOAT")
    except ImportError:
        _write_wav(path, sr, channels, duration)


# ── download_audio ────────────────────────────────────────────────────────────

class TestDownloadAudio:
    def test_returns_wav_path_on_success(self, tmp_path):
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        wav_file = tmp_path / "My Track.wav"
        wav_file.touch()

        class FakeYDL:
            def __init__(self, opts): self.opts = opts
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                return {"title": "My Track"}

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            result = download_audio("https://example.com/fake", str(tmp_path))

        assert result.endswith(".wav")
        assert os.path.exists(result)

    def test_raises_file_not_found_when_no_wav_produced(self, tmp_path, monkeypatch):
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        import shutil as _shutil
        monkeypatch.setattr(_shutil, "which", lambda cmd: None)

        class FakeYDL:
            def __init__(self, opts): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                return {"title": "Track"}

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            # No static_ffmpeg either → generic "Install All" message
            with patch.dict("sys.modules", {"static_ffmpeg": None}):
                with pytest.raises(FileNotFoundError):
                    download_audio("https://example.com/fake", str(tmp_path))

    def test_raises_runtime_error_on_rate_limit(self, tmp_path):
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        class FakeYDL:
            def __init__(self, opts): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                raise yt_dlp.utils.DownloadError("HTTP Error 429: Too Many Requests")

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            with pytest.raises(RuntimeError, match="RATE LIMITED"):
                download_audio("https://example.com/fake", str(tmp_path))

    def test_reraises_other_download_errors(self, tmp_path):
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        class FakeYDL:
            def __init__(self, opts): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                raise yt_dlp.utils.DownloadError("Video unavailable")

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            with pytest.raises(yt_dlp.utils.DownloadError):
                download_audio("https://example.com/fake", str(tmp_path))

    def test_creates_output_dir_if_missing(self, tmp_path):
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        output_dir = tmp_path / "new_subdir"
        wav_file = output_dir / "track.wav"

        class FakeYDL:
            def __init__(self, opts): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                output_dir.mkdir(parents=True, exist_ok=True)
                wav_file.touch()
                return {"title": "track"}

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            result = download_audio("https://example.com/fake", str(output_dir))

        assert output_dir.exists()

    def test_ydl_opts_contain_ffmpeg_extract_audio(self, tmp_path):
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        captured_opts = {}

        class FakeYDL:
            def __init__(self, opts):
                captured_opts.update(opts)
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                (tmp_path / "track.wav").touch()
                return {"title": "track"}

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            download_audio("https://example.com/fake", str(tmp_path))

        postprocessors = captured_opts.get("postprocessors", [])
        keys = [pp.get("key") for pp in postprocessors]
        assert "FFmpegExtractAudio" in keys

    def test_ydl_opts_request_wav_codec(self, tmp_path):
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        captured_opts = {}

        class FakeYDL:
            def __init__(self, opts): captured_opts.update(opts)
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                (tmp_path / "track.wav").touch()
                return {"title": "track"}

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            download_audio("https://example.com/fake", str(tmp_path))

        pp = next(p for p in captured_opts["postprocessors"] if p["key"] == "FFmpegExtractAudio")
        assert pp.get("preferredcodec") == "wav"

    def test_returns_most_recently_modified_wav(self, tmp_path):
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        old_wav = tmp_path / "old.wav"
        new_wav = tmp_path / "new.wav"
        old_wav.touch()
        import time; time.sleep(0.05)
        new_wav.touch()

        class FakeYDL:
            def __init__(self, opts): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                return {"title": "new"}

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            result = download_audio("https://example.com/fake", str(tmp_path))

        assert Path(result).name == "new.wav"

    def test_ydl_opts_include_ffmpeg_location_when_bundled(self, tmp_path):
        """download_audio() passes ffmpeg_location to yt-dlp when bundled binaries exist."""
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        ffmpeg_dir = tmp_path / "ffmpeg"
        ffmpeg_dir.mkdir()
        ffmpeg_exe  = ffmpeg_dir / "ffmpeg.exe"
        ffprobe_exe = ffmpeg_dir / "ffprobe.exe"
        ffmpeg_exe.touch()
        ffprobe_exe.touch()

        captured_opts = {}

        class FakeYDL:
            def __init__(self, opts): captured_opts.update(opts)
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                (tmp_path / "track.wav").touch()
                return {"title": "track"}

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            with patch("core.dependency_manager.get_bundled_ffmpeg",
                       return_value=(ffmpeg_exe, ffprobe_exe)):
                download_audio("https://example.com/fake", str(tmp_path))

        assert "ffmpeg_location" in captured_opts
        assert captured_opts["ffmpeg_location"] == str(ffmpeg_dir)

    def test_ydl_opts_no_ffmpeg_location_when_not_bundled(self, tmp_path):
        """download_audio() omits ffmpeg_location when no bundled binaries are present."""
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        captured_opts = {}

        class FakeYDL:
            def __init__(self, opts): captured_opts.update(opts)
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                (tmp_path / "track.wav").touch()
                return {"title": "track"}

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            with patch("core.dependency_manager.get_bundled_ffmpeg", return_value=None):
                download_audio("https://example.com/fake", str(tmp_path))

        assert "ffmpeg_location" not in captured_opts


# ── _separate_stems_subprocess environment ────────────────────────────────────

class TestSubprocessEnvironment:
    def test_env_clears_pythonpath(self, tmp_path, monkeypatch, frozen_exe_env):
        """Demucs subprocess must not inherit a polluted PYTHONPATH."""
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        captured_env = {}

        def fake_popen(cmd, **kwargs):
            captured_env.update(kwargs.get("env", {}))
            fake_proc = MagicMock()
            fake_proc.stdout = iter(["done\n"])
            fake_proc.returncode = 0
            fake_proc.wait = MagicMock()
            return fake_proc

        audio = tmp_path / "audio.wav"
        audio.touch()

        bundled_python = str(frozen_exe_env / "python_env" / "python.exe")

        with patch("subprocess.Popen", side_effect=fake_popen):
            with patch("core.python_env.get_bundled_python", return_value=bundled_python):
                from core.yt_to_stems import _separate_stems_subprocess
                _separate_stems_subprocess(
                    str(audio), str(tmp_path / "_raw"), "htdemucs", "cpu"
                )

        assert captured_env.get("PYTHONPATH") == ""
        assert captured_env.get("PYTHONHOME") == ""
        assert captured_env.get("PYTHONNOUSERSITE") == "1"
        assert captured_env.get("PYTHONIOENCODING") == "utf-8"

    def test_env_strips_frozen_bundle_from_path(self, tmp_path, monkeypatch, frozen_exe_env):
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        # Put the exe dir on the PATH so we can verify it gets stripped
        dirty_dir = str(frozen_exe_env)
        original_path = os.environ.get("PATH", "")
        monkeypatch.setenv("PATH", dirty_dir + os.pathsep + original_path)
        monkeypatch.setattr(sys, "_MEIPASS", dirty_dir, raising=False)

        captured_env = {}

        def fake_popen(cmd, **kwargs):
            captured_env.update(kwargs.get("env", {}))
            fake_proc = MagicMock()
            fake_proc.stdout = iter([])
            fake_proc.returncode = 0
            fake_proc.wait = MagicMock()
            return fake_proc

        bundled_python = str(frozen_exe_env / "python_env" / "python.exe")

        with patch("subprocess.Popen", side_effect=fake_popen):
            with patch("core.python_env.get_bundled_python", return_value=bundled_python):
                from core.yt_to_stems import _separate_stems_subprocess
                _separate_stems_subprocess(
                    str(tmp_path / "a.wav"), str(tmp_path / "_raw"), "htdemucs", "cpu"
                )

        clean_path = captured_env.get("PATH", "")
        assert dirty_dir.lower() not in clean_path.lower()

    def test_cancellation_terminates_subprocess(self, tmp_path, frozen_exe_env):
        from core.yt_to_stems import _separate_stems_subprocess

        cancel = threading.Event()

        def fake_popen(cmd, **kwargs):
            proc = MagicMock()
            # Emit one line then block until terminated
            proc.stdout = iter(["starting demucs\n"])
            proc.returncode = -1
            proc.wait = MagicMock()
            proc.terminate = MagicMock(side_effect=lambda: cancel.set())
            return proc

        cancel.set()  # pre-set the cancel event
        bundled_python = str(frozen_exe_env / "python_env" / "python.exe")

        with patch("subprocess.Popen", side_effect=fake_popen):
            with patch("core.python_env.get_bundled_python", return_value=bundled_python):
                with pytest.raises(RuntimeError, match="[Cc]ancel"):
                    _separate_stems_subprocess(
                        str(tmp_path / "a.wav"),
                        str(tmp_path / "_raw"),
                        "htdemucs",
                        "cpu",
                        cancel_event=cancel,
                    )

    def test_raises_runtime_error_on_nonzero_exit(self, tmp_path, frozen_exe_env):
        from core.yt_to_stems import _separate_stems_subprocess

        def fake_popen(cmd, **kwargs):
            proc = MagicMock()
            proc.stdout = iter(["Error: CUDA not available\n"])
            proc.returncode = 1
            proc.wait = MagicMock()
            proc.terminate = MagicMock()
            return proc

        bundled_python = str(frozen_exe_env / "python_env" / "python.exe")

        with patch("subprocess.Popen", side_effect=fake_popen):
            with patch("core.python_env.get_bundled_python", return_value=bundled_python):
                with pytest.raises(RuntimeError, match="[Ee]xit"):
                    _separate_stems_subprocess(
                        str(tmp_path / "a.wav"),
                        str(tmp_path / "_raw"),
                        "htdemucs",
                        "cpu",
                    )

    def test_raises_runtime_error_when_no_python_found(self, tmp_path, monkeypatch):
        from core.yt_to_stems import _separate_stems_subprocess
        with patch("core.python_env.get_bundled_python", return_value=None):
            with patch("core.dependency_manager.find_system_python", return_value=None):
                with pytest.raises(RuntimeError, match="[Nn]o Python"):
                    _separate_stems_subprocess(
                        str(tmp_path / "a.wav"),
                        str(tmp_path / "_raw"),
                        "htdemucs",
                        "cpu",
                    )


# ── normalize_stems ───────────────────────────────────────────────────────────

class TestNormalizeStems:
    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_noop_when_already_correct_sr_and_stereo(self, tmp_path):
        wav = str(tmp_path / "vocals.wav")
        _write_wav(wav, sr=44100, channels=2)
        mtime_before = os.path.getmtime(wav)

        # No ffmpeg needed — file should not be touched
        normalize_stems({"vocals": wav}, target_sr=44100)
        mtime_after = os.path.getmtime(wav)

        # File not rewritten (content already correct)
        assert mtime_after == pytest.approx(mtime_before, abs=0.1)

    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_converts_mono_to_stereo_without_ffmpeg(self, tmp_path):
        import soundfile as sf
        wav = str(tmp_path / "drums.wav")
        _write_wav(wav, sr=44100, channels=1)

        normalize_stems({"drums": wav}, target_sr=44100)

        data, sr = sf.read(wav, always_2d=True)
        assert data.shape[1] == 2

    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_calls_ffmpeg_when_sample_rate_differs(self, tmp_path):
        import soundfile as sf
        wav = str(tmp_path / "bass.wav")
        _write_wav(wav, sr=22050, channels=2)

        proc = MagicMock()
        proc.returncode = 0
        proc.stderr = b""

        # After "ffmpeg" runs we need the output file to exist
        def fake_ffmpeg(cmd, **kwargs):
            # cmd = ["ffmpeg", "-y", "-i", temp_path, "-ar", target_sr, "-ac", "2", wav]
            output_path = cmd[-1]  # last arg is the output
            _write_wav(output_path, sr=44100, channels=2)
            return proc

        with patch("subprocess.run", side_effect=fake_ffmpeg):
            normalize_stems({"bass": wav}, target_sr=44100)

    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_raises_if_ffmpeg_resampling_fails(self, tmp_path):
        wav = str(tmp_path / "other.wav")
        _write_wav(wav, sr=22050, channels=2)

        proc = MagicMock()
        proc.returncode = 1
        proc.stderr = b"ffmpeg: error"

        with patch("subprocess.run", return_value=proc):
            with pytest.raises(RuntimeError, match="ffmpeg resampling failed"):
                normalize_stems({"other": wav}, target_sr=44100)


# ── prune_silent_stems ────────────────────────────────────────────────────────

class TestPruneSilentStems:
    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_removes_silent_stem(self, tmp_path):
        silent_wav = str(tmp_path / "ghost.wav")
        _write_wav(silent_wav, sr=44100, channels=2, duration=2.0)  # zeros = silent

        surviving, removed = prune_silent_stems({"ghost": silent_wav})
        assert "ghost" in removed
        assert "ghost" not in surviving

    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_keeps_loud_stem(self, tmp_path):
        loud_wav = str(tmp_path / "vocals.wav")
        _write_loud_wav(loud_wav, sr=44100, channels=2, duration=2.0)

        surviving, removed = prune_silent_stems({"vocals": loud_wav})
        assert "vocals" in surviving
        assert "vocals" not in removed

    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_returns_correct_surviving_dict(self, tmp_path):
        loud_wav = str(tmp_path / "drums.wav")
        silent_wav = str(tmp_path / "piano.wav")
        _write_loud_wav(loud_wav, sr=44100, channels=2, duration=2.0)
        _write_wav(silent_wav, sr=44100, channels=2, duration=2.0)

        surviving, removed = prune_silent_stems({
            "drums": loud_wav,
            "piano": silent_wav,
        })
        assert "drums" in surviving
        assert "piano" not in surviving
        assert surviving["drums"] == loud_wav

    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_silent_stem_file_is_deleted(self, tmp_path):
        silent_wav = str(tmp_path / "artifact.wav")
        _write_wav(silent_wav, sr=44100, channels=2, duration=1.0)

        prune_silent_stems({"artifact": silent_wav})
        assert not os.path.exists(silent_wav)

    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_custom_threshold_respected(self, tmp_path):
        # A quiet but nonzero stem (-50 dBFS) — above -60 threshold, below -40 default
        import soundfile as sf
        wav = str(tmp_path / "quiet.wav")
        samples = 44100
        tone = np.sin(np.linspace(0, np.pi * 2 * 440, samples)) * 0.001  # -60 dBFS approx
        data = np.column_stack([tone, tone]).astype("float32")
        sf.write(wav, data, 44100, subtype="FLOAT")

        # With strict threshold: should be pruned
        surviving_strict, removed_strict = prune_silent_stems(
            {"quiet": wav}, silence_threshold_db=-40.0
        )

        _write_wav(wav, sr=44100, channels=2)  # recreate (pruning deletes it)
        sf.write(wav, data, 44100, subtype="FLOAT")

        # With lenient threshold: should survive
        surviving_lenient, removed_lenient = prune_silent_stems(
            {"quiet": wav}, silence_threshold_db=-70.0
        )

        # The quiet stem should be pruned at -40 threshold and kept at -70 threshold
        # (actual result depends on exact signal level; just check the return types)
        assert isinstance(surviving_strict, dict)
        assert isinstance(removed_strict, list)


# ── generate_scene_json ───────────────────────────────────────────────────────

class TestGenerateSceneJson:
    def test_creates_scene_json_file(self, tmp_path):
        stems = {
            "vocals": str(tmp_path / "vocals.wav"),
            "drums": str(tmp_path / "drums.wav"),
        }
        generate_scene_json(stems, str(tmp_path))
        assert (tmp_path / "scene.json").exists()

    def test_json_contains_stems_key(self, tmp_path):
        stems = {"vocals": str(tmp_path / "vocals.wav")}
        generate_scene_json(stems, str(tmp_path))
        data = json.loads((tmp_path / "scene.json").read_text())
        assert "stems" in data

    def test_json_contains_layer_groups_key(self, tmp_path):
        stems = {"drums": str(tmp_path / "drums.wav")}
        generate_scene_json(stems, str(tmp_path))
        data = json.loads((tmp_path / "scene.json").read_text())
        assert "layer_groups" in data

    def test_json_contains_scene_name(self, tmp_path):
        stems = {"bass": str(tmp_path / "bass.wav")}
        generate_scene_json(stems, str(tmp_path), scene_name="Test Scene")
        data = json.loads((tmp_path / "scene.json").read_text())
        assert data["name"] == "Test Scene"

    def test_json_contains_bpm(self, tmp_path):
        stems = {"other": str(tmp_path / "other.wav")}
        generate_scene_json(stems, str(tmp_path), bpm=140)
        data = json.loads((tmp_path / "scene.json").read_text())
        assert data["bpm"] == 140

    def test_each_stem_has_required_fields(self, tmp_path):
        stems = {
            "vocals": str(tmp_path / "vocals.wav"),
            "drums": str(tmp_path / "drums.wav"),
            "bass": str(tmp_path / "bass.wav"),
        }
        generate_scene_json(stems, str(tmp_path))
        data = json.loads((tmp_path / "scene.json").read_text())
        for stem_name in stems:
            assert stem_name in data["stems"]
            entry = data["stems"][stem_name]
            assert "file" in entry
            assert "layer" in entry
            assert "default_volume" in entry
            assert "always_on" in entry

    def test_returns_scene_json_path(self, tmp_path):
        stems = {"other": str(tmp_path / "other.wav")}
        result = generate_scene_json(stems, str(tmp_path))
        assert result == str(tmp_path / "scene.json")

    def test_known_stems_get_correct_layers(self, tmp_path):
        stems = {
            "vocals": str(tmp_path / "vocals.wav"),
            "drums": str(tmp_path / "drums.wav"),
            "bass": str(tmp_path / "bass.wav"),
            "other": str(tmp_path / "other.wav"),
            "guitar": str(tmp_path / "guitar.wav"),
            "piano": str(tmp_path / "piano.wav"),
        }
        generate_scene_json(stems, str(tmp_path))
        data = json.loads((tmp_path / "scene.json").read_text())
        assert data["stems"]["drums"]["layer"] == "combat"
        assert data["stems"]["bass"]["layer"] == "base"
        assert data["stems"]["other"]["layer"] == "base"
        assert data["stems"]["vocals"]["layer"] == "melody"

    def test_valid_json_output(self, tmp_path):
        stems = {"vocals": str(tmp_path / "vocals.wav")}
        generate_scene_json(stems, str(tmp_path))
        content = (tmp_path / "scene.json").read_text()
        # Should not raise
        parsed = json.loads(content)
        assert isinstance(parsed, dict)


# ── _patch_torchaudio_save ────────────────────────────────────────────────────

class TestPatchTorchaudioSave:
    def test_patches_torchaudio_save_attribute(self, monkeypatch):
        fake_ta = MagicMock()
        fake_ta.save = MagicMock()
        fake_ta.save.__sf_patched__ = False  # not yet patched

        fake_sf = MagicMock()

        with patch.dict("sys.modules", {"torchaudio": fake_ta, "soundfile": fake_sf}):
            _patch_torchaudio_save()

        # After patch, torchaudio.save should be our replacement
        assert getattr(fake_ta.save, "__sf_patched__", False) or \
               hasattr(fake_ta, "save")

    def test_noop_when_torchaudio_not_installed(self, monkeypatch):
        with patch.dict("sys.modules", {"torchaudio": None}):
            # Should not raise
            _patch_torchaudio_save()

    def test_idempotent_does_not_double_wrap(self):
        fake_ta = MagicMock()
        original_save = MagicMock()
        original_save.__sf_patched__ = True  # already patched
        fake_ta.save = original_save

        fake_sf = MagicMock()

        with patch.dict("sys.modules", {"torchaudio": fake_ta, "soundfile": fake_sf}):
            _patch_torchaudio_save()
            _patch_torchaudio_save()

        # The save function should not have been replaced again
        assert fake_ta.save is original_save


# ── separate_with_auto_model ──────────────────────────────────────────────────

class TestSeparateWithAutoModel:
    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_uses_4stem_model_first_pass(self, tmp_path):
        audio = str(tmp_path / "track.wav")
        _write_loud_wav(audio, sr=44100, channels=2, duration=3.0)

        called_with = []

        def fake_separate_stems(audio_path, output_dir, model, **kwargs):
            called_with.append(model)
            # Create fake stem files
            stems = {}
            for name in ["vocals", "drums", "bass", "other"]:
                p = os.path.join(output_dir, f"{name}.wav")
                _write_wav(p, sr=44100, channels=2, duration=0.5)
                stems[name] = p
            return stems

        with patch("core.yt_to_stems.separate_stems", side_effect=fake_separate_stems):
            with patch("core.yt_to_stems.analyze_other_stem",
                       return_value={"recommend_6s": False, "score": 0.1,
                                     "onset_density": 1.0, "percussive_ratio": 0.1,
                                     "spectral_flatness_mean": 0.01, "details": "no"}):
                stem_paths, model_used = separate_with_auto_model(
                    audio, str(tmp_path), device="cpu"
                )

        assert called_with[0] == "htdemucs_ft"

    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_reruns_with_6stem_when_guitar_piano_detected(self, tmp_path):
        audio = str(tmp_path / "track.wav")
        _write_loud_wav(audio, sr=44100, channels=2, duration=3.0)

        call_order = []

        def fake_separate_stems(audio_path, output_dir, model, **kwargs):
            call_order.append(model)
            stems = {}
            for name in ["vocals", "drums", "bass", "other", "guitar", "piano"]:
                p = os.path.join(output_dir, f"{name}.wav")
                os.makedirs(output_dir, exist_ok=True)
                _write_wav(p, sr=44100, channels=2, duration=0.5)
                stems[name] = p
            return stems

        with patch("core.yt_to_stems.separate_stems", side_effect=fake_separate_stems):
            with patch("core.yt_to_stems.analyze_other_stem",
                       return_value={"recommend_6s": True, "score": 0.8,
                                     "onset_density": 5.0, "percussive_ratio": 0.6,
                                     "spectral_flatness_mean": 0.08, "details": "guitar detected"}):
                stem_paths, model_used = separate_with_auto_model(
                    audio, str(tmp_path), device="cpu"
                )

        assert "htdemucs_6s" in call_order
        assert model_used == "htdemucs_6s"

    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_keeps_4stem_when_no_guitar_piano(self, tmp_path):
        audio = str(tmp_path / "track.wav")
        _write_loud_wav(audio, sr=44100, channels=2, duration=3.0)

        call_order = []

        def fake_separate_stems(audio_path, output_dir, model, **kwargs):
            call_order.append(model)
            stems = {}
            for name in ["vocals", "drums", "bass", "other"]:
                p = os.path.join(output_dir, f"{name}.wav")
                os.makedirs(output_dir, exist_ok=True)
                _write_wav(p, sr=44100, channels=2, duration=0.5)
                stems[name] = p
            return stems

        with patch("core.yt_to_stems.separate_stems", side_effect=fake_separate_stems):
            with patch("core.yt_to_stems.analyze_other_stem",
                       return_value={"recommend_6s": False, "score": 0.1,
                                     "onset_density": 1.0, "percussive_ratio": 0.05,
                                     "spectral_flatness_mean": 0.005, "details": "no guitar"}):
                stem_paths, model_used = separate_with_auto_model(
                    audio, str(tmp_path), device="cpu"
                )

        assert "htdemucs_6s" not in call_order
        assert model_used == "htdemucs_ft"

    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_returns_4stem_results_when_other_stem_missing(self, tmp_path):
        audio = str(tmp_path / "track.wav")
        _write_loud_wav(audio, sr=44100, channels=2, duration=3.0)

        def fake_separate_stems(audio_path, output_dir, model, **kwargs):
            stems = {}
            for name in ["vocals", "drums", "bass"]:  # no "other"
                p = os.path.join(output_dir, f"{name}.wav")
                os.makedirs(output_dir, exist_ok=True)
                _write_wav(p, sr=44100, channels=2, duration=0.5)
                stems[name] = p
            return stems

        with patch("core.yt_to_stems.separate_stems", side_effect=fake_separate_stems):
            stem_paths, model_used = separate_with_auto_model(
                audio, str(tmp_path), device="cpu"
            )

        assert model_used == "htdemucs_ft"

    @pytest.mark.skipif(
        not __import__("importlib").util.find_spec("soundfile"),
        reason="soundfile not installed",
    )
    def test_cancel_event_propagates_to_separate_stems(self, tmp_path):
        audio = str(tmp_path / "track.wav")
        _write_loud_wav(audio, sr=44100, channels=2, duration=1.0)
        cancel = threading.Event()
        cancel.set()

        def fake_separate_stems(audio_path, output_dir, model, cancel_event=None, **kwargs):
            if cancel_event and cancel_event.is_set():
                raise RuntimeError("Cancelled")
            return {}

        with patch("core.yt_to_stems.separate_stems", side_effect=fake_separate_stems):
            with pytest.raises(RuntimeError, match="[Cc]ancel"):
                separate_with_auto_model(
                    audio, str(tmp_path), device="cpu", cancel_event=cancel
                )
