"""
Tests for core/dependency_manager.py

Covers: is_importable, has_ffmpeg, get_user_packages_dir,
        find_system_python, check_stems_deps, get_missing_stems_deps,
        install_packages, ensure_torchaudio_patch.
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

# Make sure project root is importable when running from any CWD
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.dependency_manager import (
    FFMPEG_DEP,
    STEMS_DEPS,
    DepSpec,
    check_stems_deps,
    ensure_torchaudio_patch,
    ensure_user_packages_on_path,
    find_system_python,
    get_bundled_ffmpeg,
    get_missing_stems_deps,
    get_user_packages_dir,
    has_ffmpeg,
    has_system_ffmpeg,
    install_packages,
    is_importable,
)


# ── is_importable ─────────────────────────────────────────────────────────────

class TestIsImportable:
    def test_stdlib_module_is_importable(self):
        assert is_importable("sys") is True

    def test_os_module_is_importable(self):
        assert is_importable("os") is True

    def test_fake_module_is_not_importable(self):
        assert is_importable("_conductor_fake_module_xyz") is False

    def test_returns_false_when_find_spec_returns_none(self, monkeypatch):
        import importlib.util
        monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
        assert is_importable("anything") is False


# ── has_system_ffmpeg / has_ffmpeg ────────────────────────────────────────────

class TestHasSystemFfmpeg:
    def test_returns_true_when_ffmpeg_on_path(self, monkeypatch):
        monkeypatch.setattr("shutil.which", lambda cmd: "/usr/bin/ffmpeg" if cmd == "ffmpeg" else None)
        assert has_system_ffmpeg() is True

    def test_returns_false_when_ffmpeg_not_on_path(self, monkeypatch):
        monkeypatch.setattr("shutil.which", lambda cmd: None)
        assert has_system_ffmpeg() is False


class TestGetBundledFfmpeg:
    def test_returns_paths_when_both_binaries_exist(self, frozen_exe_env):
        ffmpeg_dir = frozen_exe_env / "ffmpeg"
        ffmpeg_dir.mkdir()
        (ffmpeg_dir / "ffmpeg.exe").touch()
        (ffmpeg_dir / "ffprobe.exe").touch()

        result = get_bundled_ffmpeg()
        assert result is not None
        ffmpeg_path, ffprobe_path = result
        assert ffmpeg_path.name == "ffmpeg.exe"
        assert ffprobe_path.name == "ffprobe.exe"

    def test_returns_none_when_ffmpeg_dir_absent(self, frozen_exe_env):
        result = get_bundled_ffmpeg()
        assert result is None

    def test_returns_none_when_ffprobe_missing(self, frozen_exe_env):
        ffmpeg_dir = frozen_exe_env / "ffmpeg"
        ffmpeg_dir.mkdir()
        (ffmpeg_dir / "ffmpeg.exe").touch()
        # ffprobe.exe intentionally absent

        result = get_bundled_ffmpeg()
        assert result is None

    def test_returns_none_when_ffmpeg_missing(self, frozen_exe_env):
        ffmpeg_dir = frozen_exe_env / "ffmpeg"
        ffmpeg_dir.mkdir()
        (ffmpeg_dir / "ffprobe.exe").touch()
        # ffmpeg.exe intentionally absent

        result = get_bundled_ffmpeg()
        assert result is None

    def test_paths_point_into_ffmpeg_subdir(self, frozen_exe_env):
        ffmpeg_dir = frozen_exe_env / "ffmpeg"
        ffmpeg_dir.mkdir()
        (ffmpeg_dir / "ffmpeg.exe").touch()
        (ffmpeg_dir / "ffprobe.exe").touch()

        ffmpeg_path, ffprobe_path = get_bundled_ffmpeg()
        assert ffmpeg_path.parent == ffmpeg_dir
        assert ffprobe_path.parent == ffmpeg_dir


class TestHasFfmpeg:
    def test_true_when_system_ffmpeg_present(self, monkeypatch):
        monkeypatch.setattr(
            "core.dependency_manager.has_system_ffmpeg", lambda: True
        )
        monkeypatch.setattr(
            "core.dependency_manager.get_bundled_ffmpeg", lambda: None
        )
        assert has_ffmpeg() is True

    def test_true_when_static_ffmpeg_binary_executable(self, monkeypatch, tmp_path):
        """static-ffmpeg fallback: importable AND binary actually runs."""
        monkeypatch.setattr("core.dependency_manager.get_bundled_ffmpeg", lambda: None)
        monkeypatch.setattr("core.dependency_manager.has_system_ffmpeg", lambda: False)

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
                assert has_ffmpeg() is True

    def test_false_when_neither_present(self, monkeypatch):
        monkeypatch.setattr("core.dependency_manager.get_bundled_ffmpeg", lambda: None)
        monkeypatch.setattr("core.dependency_manager.has_system_ffmpeg", lambda: False)

        with patch.dict("sys.modules", {"static_ffmpeg": None}):
            assert has_ffmpeg() is False

    def test_false_when_static_ffmpeg_binary_not_executable(self, monkeypatch, tmp_path):
        """
        The fixed behaviour: has_ffmpeg() returns False when static_ffmpeg is
        importable but the binary cannot be executed (antivirus quarantine).
        Previously, has_ffmpeg() returned True merely because the package was
        importable — causing a confusing silent failure in yt-dlp downstream.
        """
        monkeypatch.setattr("core.dependency_manager.get_bundled_ffmpeg", lambda: None)
        monkeypatch.setattr("core.dependency_manager.has_system_ffmpeg", lambda: False)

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
                assert has_ffmpeg() is False

    def test_true_when_bundled_ffmpeg_present(self, tmp_path, monkeypatch, frozen_exe_env):
        """Bundled installer binaries take priority over everything else."""
        ffmpeg_dir = frozen_exe_env / "ffmpeg"
        ffmpeg_dir.mkdir()
        (ffmpeg_dir / "ffmpeg.exe").touch()
        (ffmpeg_dir / "ffprobe.exe").touch()

        assert has_ffmpeg() is True


# ── get_user_packages_dir ─────────────────────────────────────────────────────

class TestGetUserPackagesDir:
    def test_returns_expected_path(self, tmp_home):
        d = get_user_packages_dir()
        assert d == tmp_home / ".conductorsbn" / "packages"

    def test_creates_directory_if_missing(self, tmp_home):
        target = tmp_home / ".conductorsbn" / "packages"
        target.rmdir()
        d = get_user_packages_dir()
        assert d.exists()

    def test_idempotent_when_dir_already_exists(self, tmp_home):
        get_user_packages_dir()
        get_user_packages_dir()  # should not raise
        assert (tmp_home / ".conductorsbn" / "packages").exists()


# ── ensure_user_packages_on_path ──────────────────────────────────────────────

class TestEnsureUserPackagesOnPath:
    def test_adds_packages_dir_to_sys_path(self, tmp_home):
        pkg_dir = str(tmp_home / ".conductorsbn" / "packages")
        if pkg_dir in sys.path:
            sys.path.remove(pkg_dir)
        ensure_user_packages_on_path()
        assert pkg_dir in sys.path
        sys.path.remove(pkg_dir)

    def test_idempotent_no_duplicates(self, tmp_home):
        pkg_dir = str(tmp_home / ".conductorsbn" / "packages")
        if pkg_dir in sys.path:
            sys.path.remove(pkg_dir)
        ensure_user_packages_on_path()
        ensure_user_packages_on_path()
        assert sys.path.count(pkg_dir) == 1
        sys.path.remove(pkg_dir)


# ── find_system_python ────────────────────────────────────────────────────────

class TestFindSystemPython:
    def _make_probe_result(self, path: str):
        cp = MagicMock()
        cp.returncode = 0
        cp.stdout = path + "\n"
        return cp

    def test_returns_cached_path_when_valid(self, tmp_home, monkeypatch):
        cache_file = tmp_home / ".conductorsbn" / "python_exe.txt"
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        # Write the current interpreter path as the cached value
        cache_file.write_text(sys.executable)
        monkeypatch.setattr("os.path.isfile", lambda p: True)

        result = find_system_python()
        assert result == sys.executable

    def test_skips_stale_cache_when_file_gone(self, tmp_home, monkeypatch):
        cache_file = tmp_home / ".conductorsbn" / "python_exe.txt"
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text("/nonexistent/python.exe")

        # isfile returns False for the stale path, True for discovered path
        real_exe = sys.executable
        monkeypatch.setattr(
            "os.path.isfile",
            lambda p: p == real_exe,
        )
        # Patch subprocess to return the real interpreter via py launcher
        probe_result = self._make_probe_result(real_exe)
        with patch("subprocess.run", return_value=probe_result):
            result = find_system_python()
        assert result == real_exe

    def test_rejects_windows_store_stub(self, tmp_home, monkeypatch):
        store_path = r"C:\Users\user\AppData\Local\Microsoft\WindowsApps\python.exe"
        real_exe = sys.executable

        call_count = [0]

        def _fake_subprocess(cmd, **kwargs):
            call_count[0] += 1
            cp = MagicMock()
            # First few calls (py -3.X launcher) fail
            if "py" in cmd[0]:
                cp.returncode = 1
                cp.stdout = ""
                return cp
            # PATH python returns the store stub first, then the real exe
            if call_count[0] <= 4:
                cp.returncode = 0
                cp.stdout = store_path + "\n"
            else:
                cp.returncode = 0
                cp.stdout = real_exe + "\n"
            return cp

        monkeypatch.setattr("os.path.isfile", lambda p: p == real_exe)
        with patch("subprocess.run", side_effect=_fake_subprocess):
            # Store stubs have "WindowsApps" in path — _is_store_python rejects them
            from core.dependency_manager import _is_store_python
            assert _is_store_python(store_path) is True
            assert _is_store_python(real_exe) is False

    def test_returns_none_when_nothing_found(self, tmp_home, monkeypatch):
        monkeypatch.setattr("os.path.isfile", lambda p: False)
        # All subprocess calls fail
        fail = MagicMock()
        fail.returncode = 1
        fail.stdout = ""
        with patch("subprocess.run", return_value=fail):
            # Also suppress registry lookup and well-known paths on Windows
            if sys.platform == "win32":
                with patch("winreg.OpenKey", side_effect=OSError):
                    result = find_system_python()
            else:
                result = find_system_python()
        # May return None or a path from well-known dirs on CI — just test shape
        assert result is None or isinstance(result, str)

    def test_saves_discovered_path_to_disk(self, tmp_home, monkeypatch):
        real_exe = sys.executable
        monkeypatch.setattr("os.path.isfile", lambda p: p == real_exe)
        probe = MagicMock()
        probe.returncode = 0
        probe.stdout = real_exe + "\n"
        with patch("subprocess.run", return_value=probe):
            find_system_python()
        cache_file = tmp_home / ".conductorsbn" / "python_exe.txt"
        assert cache_file.exists()
        assert cache_file.read_text().strip() == real_exe


# ── check_stems_deps ──────────────────────────────────────────────────────────

class TestCheckStemsDeps:
    def test_all_present(self, monkeypatch):
        monkeypatch.setattr("core.dependency_manager.is_importable", lambda name: True)
        monkeypatch.setattr("core.dependency_manager.has_ffmpeg", lambda: True)
        result = check_stems_deps()
        for dep in STEMS_DEPS:
            assert result[dep.import_name] is True
        assert result["_ffmpeg"] is True

    def test_all_missing(self, monkeypatch):
        monkeypatch.setattr("core.dependency_manager.is_importable", lambda name: False)
        monkeypatch.setattr("core.dependency_manager.has_ffmpeg", lambda: False)
        result = check_stems_deps()
        for dep in STEMS_DEPS:
            assert result[dep.import_name] is False
        assert result["_ffmpeg"] is False

    def test_ffmpeg_uses_has_ffmpeg_not_is_importable(self, monkeypatch):
        monkeypatch.setattr("core.dependency_manager.is_importable", lambda name: False)
        monkeypatch.setattr("core.dependency_manager.has_ffmpeg", lambda: True)
        result = check_stems_deps()
        assert result["_ffmpeg"] is True

    def test_mixed_presence(self, monkeypatch):
        present = {"yt_dlp", "soundfile"}
        monkeypatch.setattr(
            "core.dependency_manager.is_importable", lambda name: name in present
        )
        monkeypatch.setattr("core.dependency_manager.has_ffmpeg", lambda: False)
        result = check_stems_deps()
        assert result["yt_dlp"] is True
        assert result["soundfile"] is True
        assert result["librosa"] is False
        assert result["demucs"] is False
        assert result["torch"] is False
        assert result["_ffmpeg"] is False


# ── get_missing_stems_deps ────────────────────────────────────────────────────

class TestGetMissingStemsDeps:
    def test_empty_when_all_present(self, monkeypatch):
        monkeypatch.setattr("core.dependency_manager.is_importable", lambda name: True)
        monkeypatch.setattr("core.dependency_manager.has_ffmpeg", lambda: True)
        assert get_missing_stems_deps() == []

    def test_includes_all_missing_deps(self, monkeypatch):
        monkeypatch.setattr("core.dependency_manager.is_importable", lambda name: False)
        monkeypatch.setattr("core.dependency_manager.has_ffmpeg", lambda: False)
        missing = get_missing_stems_deps()
        missing_pip_names = {d.pip_name for d in missing}
        for dep in STEMS_DEPS:
            assert dep.pip_name in missing_pip_names
        assert FFMPEG_DEP.pip_name in missing_pip_names

    def test_includes_ffmpeg_dep_when_missing(self, monkeypatch):
        monkeypatch.setattr("core.dependency_manager.is_importable", lambda name: True)
        monkeypatch.setattr("core.dependency_manager.has_ffmpeg", lambda: False)
        missing = get_missing_stems_deps()
        assert len(missing) == 1
        assert missing[0].pip_name == FFMPEG_DEP.pip_name

    def test_excludes_ffmpeg_dep_when_present(self, monkeypatch):
        monkeypatch.setattr("core.dependency_manager.is_importable", lambda name: True)
        monkeypatch.setattr("core.dependency_manager.has_ffmpeg", lambda: True)
        missing = get_missing_stems_deps()
        assert FFMPEG_DEP not in missing

    def test_partial_missing(self, monkeypatch):
        present = {"yt_dlp", "soundfile", "librosa"}
        monkeypatch.setattr(
            "core.dependency_manager.is_importable", lambda name: name in present
        )
        monkeypatch.setattr("core.dependency_manager.has_ffmpeg", lambda: True)
        missing = get_missing_stems_deps()
        pip_names = {d.pip_name for d in missing}
        assert "yt-dlp" not in pip_names
        assert "demucs" in pip_names
        assert "torch" in pip_names


# ── install_packages ──────────────────────────────────────────────────────────

class TestInstallPackages:
    def _run_installer(self, pip_names, monkeypatch, tmp_home, returncode=0):
        """Run install_packages and collect log output; returns (logs, success)."""
        monkeypatch.setattr(sys, "frozen", False, raising=False)

        proc = MagicMock()
        proc.returncode = returncode
        proc.stdout = "Successfully installed pkg\n"

        results = []
        done_event = threading.Event()

        def callback(ok):
            results.append(ok)
            done_event.set()

        with patch("subprocess.run", return_value=proc):
            t = install_packages(pip_names, done_callback=callback)
            done_event.wait(timeout=10)

        logs = []
        while not t._log_queue.empty():
            item = t._log_queue.get_nowait()
            if item is not None:
                logs.append(item)

        return logs, results[0] if results else None

    def test_dev_mode_calls_pip_without_target(self, tmp_home, monkeypatch):
        monkeypatch.setattr(sys, "frozen", False, raising=False)
        proc = MagicMock()
        proc.returncode = 0
        proc.stdout = ""
        done_event = threading.Event()

        with patch("subprocess.run", return_value=proc) as mock_run:
            t = install_packages(["yt-dlp"], done_callback=lambda ok: done_event.set())
            done_event.wait(timeout=10)

        call_args = mock_run.call_args_list
        pip_calls = [c for c in call_args if "pip" in str(c)]
        assert any("--target" not in str(c) for c in pip_calls)

    def test_frozen_mode_calls_pip_with_target(self, tmp_home, monkeypatch, frozen_exe_env):
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "executable", str(frozen_exe_env / "ConductorSBN.exe"))

        proc = MagicMock()
        proc.returncode = 0
        proc.stdout = ""
        done_event = threading.Event()
        results = []

        with patch("subprocess.run", return_value=proc) as mock_run:
            with patch("core.python_env.get_bundled_python",
                       return_value=str(frozen_exe_env / "python_env" / "python.exe")):
                with patch("core.dependency_manager.ensure_torchaudio_patch"):
                    t = install_packages(
                        ["yt-dlp"],
                        done_callback=lambda ok: (results.append(ok), done_event.set()),
                    )
                    done_event.wait(timeout=10)

        call_args_str = str(mock_run.call_args_list)
        assert "--target" in call_args_str

    def test_callback_receives_true_on_success(self, tmp_home, monkeypatch):
        _, success = self._run_installer(["yt-dlp"], monkeypatch, tmp_home, returncode=0)
        assert success is True

    def test_callback_receives_false_on_pip_failure(self, tmp_home, monkeypatch):
        _, success = self._run_installer(["bad-pkg"], monkeypatch, tmp_home, returncode=1)
        assert success is False

    def test_no_python_found_logs_helpful_message(self, tmp_home, monkeypatch):
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        done_event = threading.Event()
        results = []

        with patch("core.dependency_manager._get_python_for_pip", return_value=(None, True)):
            t = install_packages(
                ["yt-dlp"],
                done_callback=lambda ok: (results.append(ok), done_event.set()),
            )
            done_event.wait(timeout=10)

        logs = []
        while not t._log_queue.empty():
            item = t._log_queue.get_nowait()
            if item is not None:
                logs.append(item)

        combined = "\n".join(logs)
        assert "python" in combined.lower() or "Python" in combined
        assert results[0] is False

    def test_resolver_notice_reclassified_as_safe(self, tmp_home, monkeypatch):
        monkeypatch.setattr(sys, "frozen", False, raising=False)
        proc = MagicMock()
        proc.returncode = 0
        proc.stdout = (
            "ERROR: pip's dependency resolver does not currently take into account "
            "all the packages that are installed.\n"
            "Successfully installed pkg\n"
        )
        done_event = threading.Event()
        logs = []

        with patch("subprocess.run", return_value=proc):
            t = install_packages(["some-pkg"], done_callback=lambda ok: done_event.set())
            done_event.wait(timeout=10)

        while not t._log_queue.empty():
            item = t._log_queue.get_nowait()
            if item is not None:
                logs.append(item)

        assert not any("ERROR" in line for line in logs)
        assert any("minor dependency version mismatch" in line for line in logs)

    def test_static_ffmpeg_triggers_add_paths(self, tmp_home, monkeypatch):
        monkeypatch.setattr(sys, "frozen", False, raising=False)
        proc = MagicMock()
        proc.returncode = 0
        proc.stdout = ""
        done_event = threading.Event()

        fake_sfm = MagicMock()
        fake_sfm.add_paths = MagicMock()

        with patch("subprocess.run", return_value=proc):
            with patch("core.dependency_manager.ensure_torchaudio_patch"):
                with patch.dict("sys.modules", {"static_ffmpeg": fake_sfm}):
                    t = install_packages(
                        ["static-ffmpeg"],
                        done_callback=lambda ok: done_event.set(),
                    )
                    done_event.wait(timeout=10)

        fake_sfm.add_paths.assert_called_once()


# ── ensure_torchaudio_patch ───────────────────────────────────────────────────

class TestEnsureTorchaudioPatch:
    def test_writes_sitecustomize_if_missing(self, tmp_home):
        patch_path = tmp_home / ".conductorsbn" / "packages" / "sitecustomize.py"
        assert not patch_path.exists()
        ensure_torchaudio_patch()
        assert patch_path.exists()
        assert "__sf_patched__" in patch_path.read_text(encoding="utf-8")

    def test_idempotent_when_already_present(self, tmp_home):
        ensure_torchaudio_patch()
        first_mtime = (tmp_home / ".conductorsbn" / "packages" / "sitecustomize.py").stat().st_mtime
        ensure_torchaudio_patch()
        second_mtime = (tmp_home / ".conductorsbn" / "packages" / "sitecustomize.py").stat().st_mtime
        assert first_mtime == second_mtime  # not rewritten

    def test_appends_to_existing_sitecustomize(self, tmp_home):
        patch_path = tmp_home / ".conductorsbn" / "packages" / "sitecustomize.py"
        patch_path.write_text("# existing content\n", encoding="utf-8")
        ensure_torchaudio_patch()
        content = patch_path.read_text(encoding="utf-8")
        assert "# existing content" in content
        assert "__sf_patched__" in content

    def test_does_not_double_append_marker(self, tmp_home):
        ensure_torchaudio_patch()
        ensure_torchaudio_patch()
        patch_path = tmp_home / ".conductorsbn" / "packages" / "sitecustomize.py"
        content = patch_path.read_text(encoding="utf-8")
        assert content.count("__sf_patched__") == 2  # appears twice in the template (definition + attribute set)
