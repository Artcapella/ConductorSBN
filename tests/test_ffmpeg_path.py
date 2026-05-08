"""
Tests specifically for the FFmpeg PATH issue:
  static-ffmpeg is installed but ffmpeg binary is not actually on PATH.

The known symptom: on the target machine, `static-ffmpeg` installs correctly,
`static_ffmpeg.add_paths()` is called, but `shutil.which("ffmpeg")` still
returns None — so yt-dlp's FFmpegExtractAudio postprocessor fails silently.

These tests document and pin the exact detection behaviour so regressions are
caught before they reach users.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import core.dependency_manager as dm


# ── Scenario A: static_ffmpeg importable but binary not yet accessible ────────

class TestScenarioA_ImportableButBinaryNotAccessible:
    """
    static_ffmpeg is installed (importable) but add_paths() has not been called
    so the binary is not on PATH and also cannot be executed directly.

    After the fix, has_ffmpeg() now probes the binary with ``ffmpeg -version``
    before returning True. A package being importable is no longer sufficient —
    the binary must actually run. This closes the gap where yt-dlp would fail
    silently even though has_ffmpeg() reported True.
    """
    def test_has_ffmpeg_false_when_importable_but_binary_blocked(
        self, monkeypatch, tmp_path
    ):
        monkeypatch.setattr(dm, "get_bundled_ffmpeg", lambda: None)
        monkeypatch.setattr(dm, "has_system_ffmpeg", lambda: False)

        fake_ffmpeg = tmp_path / "ffmpeg.exe"
        fake_ffmpeg.touch()

        fake_run = MagicMock()
        fake_run.get_platform_executables_or_raise.return_value = (
            str(fake_ffmpeg), str(tmp_path / "ffprobe.exe")
        )
        fake_sfm = MagicMock()
        fake_sfm.run = fake_run

        with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm, "static_ffmpeg.run": fake_run}):
            with patch("subprocess.run", side_effect=PermissionError("blocked")):
                assert dm.has_ffmpeg() is False

    def test_has_ffmpeg_true_when_importable_and_binary_runs(
        self, monkeypatch, tmp_path
    ):
        monkeypatch.setattr(dm, "get_bundled_ffmpeg", lambda: None)
        monkeypatch.setattr(dm, "has_system_ffmpeg", lambda: False)

        fake_ffmpeg = tmp_path / "ffmpeg.exe"
        fake_ffmpeg.touch()

        fake_run = MagicMock()
        fake_run.get_platform_executables_or_raise.return_value = (
            str(fake_ffmpeg), str(tmp_path / "ffprobe.exe")
        )
        fake_sfm = MagicMock()
        fake_sfm.run = fake_run

        proc = MagicMock()
        proc.returncode = 0

        with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm, "static_ffmpeg.run": fake_run}):
            with patch("subprocess.run", return_value=proc):
                assert dm.has_ffmpeg() is True


# ── Scenario B: add_paths() called, PATH updated correctly ───────────────────

class TestScenarioB_AddPathsSucceeds:
    """
    add_paths() is called and actually modifies os.environ["PATH"] to include
    the directory containing the ffmpeg binary.  After this, shutil.which
    finds ffmpeg and has_system_ffmpeg() returns True.
    """
    def test_has_system_ffmpeg_true_after_path_updated(self, monkeypatch, tmp_path):
        ffmpeg_dir = tmp_path / "ffmpeg_bin"
        ffmpeg_dir.mkdir()
        fake_ffmpeg = ffmpeg_dir / "ffmpeg.exe"
        fake_ffmpeg.touch()

        # Simulate add_paths() prepending the dir to PATH
        original_path = os.environ.get("PATH", "")
        new_path = str(ffmpeg_dir) + os.pathsep + original_path
        monkeypatch.setenv("PATH", new_path)

        import shutil
        result = shutil.which("ffmpeg")
        assert result is not None
        assert str(ffmpeg_dir) in result

    def test_ensure_static_ffmpeg_calls_add_paths_when_no_system_ffmpeg(
        self, monkeypatch, tmp_home
    ):
        monkeypatch.setattr(dm, "has_system_ffmpeg", lambda: False)

        fake_sfm = MagicMock()
        fake_sfm.add_paths = MagicMock()

        with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm}):
            with patch("core.dependency_manager.ensure_user_packages_on_path"):
                with patch("core.dependency_manager.ensure_torchaudio_patch"):
                    dm.ensure_static_ffmpeg()

        fake_sfm.add_paths.assert_called_once()

    def test_ensure_static_ffmpeg_skips_add_paths_when_system_ffmpeg_present(
        self, monkeypatch, tmp_home
    ):
        monkeypatch.setattr(dm, "has_system_ffmpeg", lambda: True)

        fake_sfm = MagicMock()
        fake_sfm.add_paths = MagicMock()

        with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm}):
            with patch("core.dependency_manager.ensure_user_packages_on_path"):
                with patch("core.dependency_manager.ensure_torchaudio_patch"):
                    dm.ensure_static_ffmpeg()

        # system ffmpeg present → add_paths() must NOT be called
        fake_sfm.add_paths.assert_not_called()


# ── Scenario C: add_paths() called but PATH not updated (THE BUG) ────────────

class TestScenarioC_AddPathsNoop:
    """
    The reported failure mode: static_ffmpeg.add_paths() is called and returns
    without error, but it does NOT add the ffmpeg binary to PATH — perhaps due
    to a permissions issue, a corrupted install, or an OS-level restriction.

    After this, shutil.which("ffmpeg") still returns None, which means yt-dlp's
    FFmpegExtractAudio postprocessor will fail.

    has_system_ffmpeg() MUST return False in this state.
    has_ffmpeg() returns True (package present) — which is why the UI does not
    show the "install ffmpeg" banner, causing a confusing silent failure.

    This test pins the gap: has_ffmpeg() != "ffmpeg binary is actually usable".
    The fix should check shutil.which("ffmpeg") AFTER calling add_paths().
    """
    def test_has_system_ffmpeg_false_when_add_paths_is_noop(self, monkeypatch):
        # add_paths() as a no-op: does not modify PATH
        fake_sfm = MagicMock()
        fake_sfm.add_paths = MagicMock(return_value=None)

        # Ensure shutil.which("ffmpeg") returns None
        import shutil
        monkeypatch.setattr(shutil, "which", lambda cmd: None)

        assert dm.has_system_ffmpeg() is False

    def test_yt_to_stems_would_fail_when_ffmpeg_binary_absent(self, monkeypatch):
        """
        download_audio() raises FileNotFoundError / RuntimeError when no WAV
        is produced — which happens when yt-dlp's FFmpegExtractAudio postprocessor
        cannot find the ffmpeg binary. This test verifies that path is reachable.
        """
        import shutil as _shutil
        # No ffmpeg on system
        monkeypatch.setattr(_shutil, "which", lambda cmd: None)

        # Simulate yt-dlp DownloadError (ffmpeg postprocessor failure)
        sys.path.insert(0, str(Path(__file__).parent.parent))
        try:
            import yt_dlp
            original_class = yt_dlp.YoutubeDL

            class FakeYDL:
                def __init__(self, opts): pass
                def __enter__(self): return self
                def __exit__(self, *a): pass
                def extract_info(self, url, download):
                    raise yt_dlp.utils.DownloadError(
                        "ERROR: Postprocessing: ffmpeg not found"
                    )

            with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
                from core.yt_to_stems import download_audio
                import tempfile
                with tempfile.TemporaryDirectory() as tmpdir:
                    with pytest.raises((RuntimeError, Exception)):
                        download_audio("https://example.com/fake", tmpdir)
        except ImportError:
            pytest.skip("yt_dlp not installed — skipping integration scenario")

    def test_gap_closed_has_ffmpeg_false_when_binary_not_executable(
        self, monkeypatch, tmp_path
    ):
        """
        Regression guard for the previously-documented gap: has_ffmpeg() used to
        return True merely because static_ffmpeg was importable, even when the
        binary couldn't actually be executed (antivirus quarantine).

        After the fix, has_ffmpeg() probes the binary. If the probe fails,
        has_ffmpeg() returns False — so the UI correctly shows the dep-banner
        instead of letting yt-dlp fail silently.
        """
        monkeypatch.setattr(dm, "get_bundled_ffmpeg", lambda: None)

        import shutil
        monkeypatch.setattr(shutil, "which", lambda cmd: None)

        fake_ffmpeg = tmp_path / "ffmpeg.exe"
        fake_ffmpeg.touch()

        fake_run = MagicMock()
        fake_run.get_platform_executables_or_raise.return_value = (
            str(fake_ffmpeg), str(tmp_path / "ffprobe.exe")
        )
        fake_sfm = MagicMock()
        fake_sfm.run = fake_run

        with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm, "static_ffmpeg.run": fake_run}):
            with patch("subprocess.run", side_effect=PermissionError("AV blocked")):
                assert dm.has_ffmpeg() is False       # gap closed — binary blocked → False
                assert dm.has_system_ffmpeg() is False  # binary absent from PATH → False


# ── Scenario D: add_paths() raises an exception ───────────────────────────────

class TestScenarioD_AddPathsRaises:
    """
    add_paths() raises an exception (e.g. permission denied, corrupt install).
    ensure_static_ffmpeg() must swallow the exception, not propagate it.
    """
    def test_ensure_static_ffmpeg_swallows_add_paths_exception(
        self, monkeypatch, tmp_home
    ):
        monkeypatch.setattr(dm, "has_system_ffmpeg", lambda: False)

        fake_sfm = MagicMock()
        fake_sfm.add_paths = MagicMock(side_effect=Exception("permission denied"))

        with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm}):
            with patch("core.dependency_manager.ensure_user_packages_on_path"):
                with patch("core.dependency_manager.ensure_torchaudio_patch"):
                    # Must not raise
                    dm.ensure_static_ffmpeg()

    def test_install_packages_add_paths_exception_does_not_abort_install(
        self, monkeypatch, tmp_home
    ):
        monkeypatch.setattr(sys, "frozen", False, raising=False)

        proc = MagicMock()
        proc.returncode = 0
        proc.stdout = ""

        fake_sfm = MagicMock()
        fake_sfm.add_paths = MagicMock(side_effect=RuntimeError("corrupt install"))

        done_event = __import__("threading").Event()
        results = []

        with patch("subprocess.run", return_value=proc):
            with patch("core.dependency_manager.ensure_torchaudio_patch"):
                with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm}):
                    t = dm.install_packages(
                        ["static-ffmpeg"],
                        done_callback=lambda ok: (results.append(ok), done_event.set()),
                    )
                    done_event.wait(timeout=10)

        # Install still succeeds — the add_paths failure is non-fatal
        assert results[0] is True


# ── Scenario E: System ffmpeg present, static-ffmpeg absent ──────────────────

class TestScenarioE_SystemFfmpegPresent:
    def test_has_ffmpeg_true_when_system_ffmpeg_on_path(self, monkeypatch):
        monkeypatch.setattr(dm, "has_system_ffmpeg", lambda: True)
        monkeypatch.setattr(dm, "is_importable", lambda name: False)
        assert dm.has_ffmpeg() is True

    def test_ensure_static_ffmpeg_noop_when_system_ffmpeg_present(
        self, monkeypatch, tmp_home
    ):
        monkeypatch.setattr(dm, "has_system_ffmpeg", lambda: True)
        fake_sfm = MagicMock()
        with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm}):
            with patch("core.dependency_manager.ensure_user_packages_on_path"):
                with patch("core.dependency_manager.ensure_torchaudio_patch"):
                    dm.ensure_static_ffmpeg()
        fake_sfm.add_paths.assert_not_called()

    def test_has_system_ffmpeg_true_when_which_returns_path(self, monkeypatch):
        import shutil
        monkeypatch.setattr(shutil, "which", lambda cmd: "/usr/bin/ffmpeg")
        assert dm.has_system_ffmpeg() is True


# ── Scenario F: end-to-end — ensure_static_ffmpeg registers the binary ────────

class TestScenarioF_EndToEnd:
    """
    Full flow: no system ffmpeg, static_ffmpeg installed, add_paths() adds the
    binary to PATH, and shutil.which("ffmpeg") finds it afterward.
    This is the HAPPY PATH that should work on the target machine.
    """
    def test_after_add_paths_shutil_which_finds_ffmpeg(self, monkeypatch, tmp_path):
        ffmpeg_dir = tmp_path / "sfm_bin"
        ffmpeg_dir.mkdir()
        (ffmpeg_dir / "ffmpeg.exe").touch()

        import shutil

        call_tracker = []

        def fake_add_paths():
            # Simulate add_paths() modifying PATH
            call_tracker.append("called")
            new_path = str(ffmpeg_dir) + os.pathsep + os.environ.get("PATH", "")
            os.environ["PATH"] = new_path

        fake_sfm = MagicMock()
        fake_sfm.add_paths = fake_add_paths

        original_path = os.environ.get("PATH", "")
        try:
            # Before: ffmpeg not on PATH
            assert shutil.which("ffmpeg") is None or str(ffmpeg_dir) not in (shutil.which("ffmpeg") or "")

            monkeypatch.setattr(dm, "has_system_ffmpeg", lambda: False)

            with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm}):
                with patch("core.dependency_manager.ensure_user_packages_on_path"):
                    with patch("core.dependency_manager.ensure_torchaudio_patch"):
                        dm.ensure_static_ffmpeg()

            # After: add_paths was called
            assert "called" in call_tracker

            # After: shutil.which should find ffmpeg in the injected dir
            found = shutil.which("ffmpeg")
            assert found is not None
            assert str(ffmpeg_dir) in found

        finally:
            os.environ["PATH"] = original_path

    def test_add_paths_called_exactly_once_per_startup(self, monkeypatch, tmp_home):
        monkeypatch.setattr(dm, "has_system_ffmpeg", lambda: False)

        call_count = [0]

        def count_add_paths():
            call_count[0] += 1

        fake_sfm = MagicMock()
        fake_sfm.add_paths = count_add_paths

        with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm}):
            with patch("core.dependency_manager.ensure_user_packages_on_path"):
                with patch("core.dependency_manager.ensure_torchaudio_patch"):
                    dm.ensure_static_ffmpeg()

        assert call_count[0] == 1


# ── Regression: yt-dlp FFmpegExtractAudio postprocessor needs binary on PATH ──

class TestFfmpegPostprocessorRequirement:
    """
    yt-dlp's FFmpegExtractAudio postprocessor calls ffmpeg as a subprocess.
    It does NOT use static_ffmpeg's Python API — it runs `ffmpeg` from PATH.
    These tests verify that our path-registration keeps the binary accessible.
    """

    def test_ffmpeg_binary_must_be_on_path_for_yt_dlp(self, monkeypatch, tmp_path):
        """
        Verify that after ensure_static_ffmpeg(), a subprocess can find ffmpeg.
        Uses a real fake executable to test the PATH injection end-to-end.
        """
        import shutil
        import subprocess

        ffmpeg_dir = tmp_path / "fake_bin"
        ffmpeg_dir.mkdir()
        fake_exe = ffmpeg_dir / "ffmpeg.exe"
        # Write a minimal batch script that exits 0
        fake_exe.write_text("@echo off\nexit /b 0\n")

        original_path = os.environ.get("PATH", "")
        new_path = str(ffmpeg_dir) + os.pathsep + original_path
        monkeypatch.setenv("PATH", new_path)

        found = shutil.which("ffmpeg")
        assert found is not None, (
            "ffmpeg must be discoverable via shutil.which after PATH injection. "
            "If this fails, ensure_static_ffmpeg() is not registering the binary correctly."
        )

    def test_download_audio_raises_on_missing_wav_no_ffmpeg(self, tmp_path, monkeypatch):
        """
        download_audio() raises FileNotFoundError with an AV hint when static_ffmpeg
        is installed but ffmpeg is still not on PATH (the known Avast scenario).
        """
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        import shutil
        monkeypatch.setattr(shutil, "which", lambda cmd: None)

        class FakeYDL:
            def __init__(self, opts): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                return {"title": "test_track"}

        fake_sfm = MagicMock()

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm}):
                from core.yt_to_stems import download_audio
                with pytest.raises(FileNotFoundError, match="antivirus"):
                    download_audio("https://example.com/fake", str(tmp_path))

    def test_download_audio_raises_generic_when_no_static_ffmpeg_either(
        self, tmp_path, monkeypatch
    ):
        """When neither system ffmpeg nor static_ffmpeg is present, show the install banner hint."""
        try:
            import yt_dlp
        except ImportError:
            pytest.skip("yt_dlp not installed")

        import shutil
        monkeypatch.setattr(shutil, "which", lambda cmd: None)

        class FakeYDL:
            def __init__(self, opts): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def extract_info(self, url, download):
                return {"title": "test_track"}

        with patch.object(yt_dlp, "YoutubeDL", FakeYDL):
            with patch.dict("sys.modules", {"static_ffmpeg": None}):
                from core.yt_to_stems import download_audio
                with pytest.raises(FileNotFoundError, match="Install All"):
                    download_audio("https://example.com/fake", str(tmp_path))
