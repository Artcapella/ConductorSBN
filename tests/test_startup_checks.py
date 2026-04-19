"""
Tests for core/startup_checks.py

Covers: check_python_env, check_torch_importable (probe_torch),
        check_audio_device, check_vc_runtime, run_all_checks.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.startup_checks import (
    CheckResult,
    Severity,
    _load_cache,
    _save_cache,
    check_audio_device,
    check_python_env,
    check_torch_importable,
    check_vc_runtime,
    has_any_problem,
    has_critical,
    run_all_checks,
)


# ── check_python_env ──────────────────────────────────────────────────────────

class TestCheckPythonEnv:
    def test_ok_when_bundled_python_exists(self, frozen_exe_env, monkeypatch):
        bundled = str(frozen_exe_env / "python_env" / "python.exe")
        with patch("core.python_env.get_bundled_python", return_value=bundled):
            with patch("os.path.isfile", return_value=True):
                result = check_python_env()
        assert result.severity == Severity.OK
        assert bundled in result.message

    def test_critical_when_frozen_and_python_env_missing(
        self, frozen_exe_no_python_env, monkeypatch
    ):
        with patch("core.python_env.get_bundled_python", return_value=None):
            result = check_python_env()
        assert result.severity == Severity.CRITICAL
        assert "python_env" in result.message.lower() or "YT" in result.message

    def test_ok_in_dev_mode_even_without_python_env(self, monkeypatch):
        monkeypatch.setattr(sys, "frozen", False, raising=False)
        with patch("core.python_env.get_bundled_python", return_value=None):
            result = check_python_env()
        assert result.severity == Severity.OK

    def test_critical_detail_contains_reinstall_guidance(
        self, frozen_exe_no_python_env, monkeypatch
    ):
        with patch("core.python_env.get_bundled_python", return_value=None):
            result = check_python_env()
        assert result.severity == Severity.CRITICAL
        assert result.detail != ""


# ── check_torch_importable ────────────────────────────────────────────────────

class TestCheckTorchImportable:
    def test_ok_in_dev_mode_skips_probe(self, monkeypatch):
        monkeypatch.setattr(sys, "frozen", False, raising=False)
        result = check_torch_importable()
        assert result.severity == Severity.OK
        assert "dev" in result.message.lower() or "skip" in result.message.lower()

    def test_ok_when_subprocess_returns_version(
        self, frozen_exe_env, monkeypatch, appdata_dir
    ):
        bundled = str(frozen_exe_env / "python_env" / "python.exe")
        with patch("core.python_env.get_bundled_python", return_value=bundled):
            with patch("core.startup_checks._load_cache", return_value={}):
                with patch("core.startup_checks._save_cache"):
                    proc = MagicMock()
                    proc.returncode = 0
                    proc.stdout = "2.1.2\n"
                    proc.stderr = ""
                    with patch("subprocess.run", return_value=proc):
                        result = check_torch_importable()
        assert result.severity == Severity.OK
        assert "2.1.2" in result.message

    def test_warning_on_non_zero_exit(self, frozen_exe_env, monkeypatch):
        bundled = str(frozen_exe_env / "python_env" / "python.exe")
        with patch("core.python_env.get_bundled_python", return_value=bundled):
            with patch("core.startup_checks._load_cache", return_value={}):
                with patch("core.startup_checks._save_cache"):
                    proc = MagicMock()
                    proc.returncode = 1
                    proc.stdout = ""
                    proc.stderr = "ModuleNotFoundError: No module named 'torch'"
                    with patch("subprocess.run", return_value=proc):
                        result = check_torch_importable()
        assert result.severity == Severity.WARNING

    def test_warning_on_timeout(self, frozen_exe_env, monkeypatch):
        bundled = str(frozen_exe_env / "python_env" / "python.exe")
        with patch("core.python_env.get_bundled_python", return_value=bundled):
            with patch("core.startup_checks._load_cache", return_value={}):
                with patch("core.startup_checks._save_cache"):
                    with patch(
                        "subprocess.run",
                        side_effect=__import__("subprocess").TimeoutExpired(["python"], 60),
                    ):
                        result = check_torch_importable()
        assert result.severity == Severity.WARNING
        assert "timeout" in result.message.lower() or "timed out" in result.message.lower()

    def test_uses_fresh_cache_within_ttl(self, frozen_exe_env, monkeypatch):
        bundled = str(frozen_exe_env / "python_env" / "python.exe")
        fresh_cache = {
            "torch_probe": {"ok": True, "ts": time.time(), "ver": "2.1.2"}
        }
        with patch("core.python_env.get_bundled_python", return_value=bundled):
            with patch("core.startup_checks._load_cache", return_value=fresh_cache):
                with patch("subprocess.run") as mock_run:
                    result = check_torch_importable()
        mock_run.assert_not_called()
        assert result.severity == Severity.OK
        assert "cached" in result.message.lower()

    def test_reprobes_when_cache_stale(self, frozen_exe_env, monkeypatch):
        bundled = str(frozen_exe_env / "python_env" / "python.exe")
        stale_cache = {
            "torch_probe": {"ok": True, "ts": time.time() - 90_000, "ver": "2.1.2"}
        }
        proc = MagicMock()
        proc.returncode = 0
        proc.stdout = "2.1.2+cpu\n"
        proc.stderr = ""
        with patch("core.python_env.get_bundled_python", return_value=bundled):
            with patch("core.startup_checks._load_cache", return_value=stale_cache):
                with patch("core.startup_checks._save_cache"):
                    with patch("subprocess.run", return_value=proc) as mock_run:
                        result = check_torch_importable()
        mock_run.assert_called_once()

    def test_saves_cache_after_successful_probe(self, frozen_exe_env, monkeypatch):
        bundled = str(frozen_exe_env / "python_env" / "python.exe")
        saved = {}

        def capture_save(data):
            saved.update(data)

        proc = MagicMock()
        proc.returncode = 0
        proc.stdout = "2.1.2\n"
        proc.stderr = ""
        with patch("core.python_env.get_bundled_python", return_value=bundled):
            with patch("core.startup_checks._load_cache", return_value={}):
                with patch("core.startup_checks._save_cache", side_effect=capture_save):
                    with patch("subprocess.run", return_value=proc):
                        check_torch_importable()

        assert "torch_probe" in saved
        assert saved["torch_probe"]["ok"] is True
        assert saved["torch_probe"]["ver"] == "2.1.2"

    def test_critical_when_python_env_missing_in_frozen(self, monkeypatch):
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        with patch("core.python_env.get_bundled_python", return_value=None):
            result = check_torch_importable()
        assert result.severity == Severity.CRITICAL


# ── check_audio_device ────────────────────────────────────────────────────────

class TestCheckAudioDevice:
    def test_ok_when_input_devices_found(self, monkeypatch):
        fake_devices = [
            {"max_input_channels": 2, "name": "Microphone"},
            {"max_input_channels": 0, "name": "Speakers"},
        ]
        with patch("sounddevice.query_devices", return_value=fake_devices):
            result = check_audio_device()
        assert result.severity == Severity.OK
        assert "1 input" in result.message

    def test_warning_when_no_input_devices(self, monkeypatch):
        fake_devices = [
            {"max_input_channels": 0, "name": "Speakers"},
        ]
        with patch("sounddevice.query_devices", return_value=fake_devices):
            result = check_audio_device()
        assert result.severity == Severity.WARNING
        assert "No audio input" in result.message

    def test_warning_when_query_raises(self, monkeypatch):
        with patch("sounddevice.query_devices", side_effect=Exception("PortAudio error")):
            result = check_audio_device()
        assert result.severity == Severity.WARNING

    def test_warning_when_sounddevice_not_importable(self, monkeypatch):
        with patch.dict("sys.modules", {"sounddevice": None}):
            result = check_audio_device()
        assert result.severity == Severity.WARNING

    def test_ok_with_multiple_input_devices(self):
        fake_devices = [
            {"max_input_channels": 2, "name": "Mic1"},
            {"max_input_channels": 1, "name": "Mic2"},
            {"max_input_channels": 0, "name": "Speakers"},
        ]
        with patch("sounddevice.query_devices", return_value=fake_devices):
            result = check_audio_device()
        assert result.severity == Severity.OK
        assert "2 input" in result.message


# ── check_vc_runtime ──────────────────────────────────────────────────────────

@pytest.mark.skipif(sys.platform != "win32", reason="VC++ check is Windows-only")
class TestCheckVcRuntime:
    def test_ok_when_both_dlls_load(self):
        import ctypes
        mock_windll = MagicMock()
        with patch.object(ctypes, "WinDLL", return_value=MagicMock()):
            result = check_vc_runtime()
        assert result.severity == Severity.OK

    def test_critical_when_msvcp140_missing(self):
        import ctypes

        def fail_on_msvcp(name):
            if "MSVCP140" in name:
                raise OSError("DLL not found")
            return MagicMock()

        with patch.object(ctypes, "WinDLL", side_effect=fail_on_msvcp):
            result = check_vc_runtime()
        assert result.severity == Severity.CRITICAL
        assert "MSVCP140" in result.message

    def test_critical_when_vcruntime140_missing(self):
        import ctypes

        def fail_on_vcrt(name):
            if "VCRUNTIME140" in name:
                raise OSError("DLL not found")
            return MagicMock()

        with patch.object(ctypes, "WinDLL", side_effect=fail_on_vcrt):
            result = check_vc_runtime()
        assert result.severity == Severity.CRITICAL
        assert "VCRUNTIME140" in result.message

    def test_critical_when_both_dlls_missing(self):
        import ctypes
        with patch.object(ctypes, "WinDLL", side_effect=OSError("DLL not found")):
            result = check_vc_runtime()
        assert result.severity == Severity.CRITICAL
        assert "MSVCP140" in result.message
        assert "VCRUNTIME140" in result.message

    def test_detail_contains_download_url(self):
        import ctypes
        with patch.object(ctypes, "WinDLL", side_effect=OSError("DLL not found")):
            result = check_vc_runtime()
        assert "aka.ms" in result.detail or "visualstudio" in result.detail.lower()


# ── _load_cache / _save_cache ─────────────────────────────────────────────────

class TestCacheHelpers:
    def test_save_then_load(self, appdata_dir, monkeypatch):
        from core import startup_checks
        cache_path = appdata_dir / "ConductorSBN" / "health_cache.json"
        monkeypatch.setattr(startup_checks, "_CACHE_PATH", cache_path)

        data = {"torch_probe": {"ok": True, "ts": 1234567890.0, "ver": "2.1.2"}}
        _save_cache(data)
        loaded = _load_cache()
        assert loaded == data

    def test_load_returns_empty_dict_when_no_cache(self, appdata_dir, monkeypatch):
        from core import startup_checks
        cache_path = appdata_dir / "ConductorSBN" / "health_cache_missing.json"
        monkeypatch.setattr(startup_checks, "_CACHE_PATH", cache_path)
        assert _load_cache() == {}

    def test_load_returns_empty_dict_on_corrupt_json(self, appdata_dir, monkeypatch, tmp_path):
        from core import startup_checks
        cache_path = tmp_path / "corrupt_cache.json"
        cache_path.write_text("{not valid json")
        monkeypatch.setattr(startup_checks, "_CACHE_PATH", cache_path)
        assert _load_cache() == {}


# ── run_all_checks + aggregation helpers ─────────────────────────────────────

class TestRunAllChecks:
    def test_returns_list_of_check_results(self, monkeypatch):
        monkeypatch.setattr(sys, "frozen", False, raising=False)
        with patch("core.startup_checks.check_python_env",
                   return_value=CheckResult("Bundled Python", Severity.OK, "ok")):
            with patch("core.startup_checks.check_torch_importable",
                       return_value=CheckResult("PyTorch", Severity.OK, "ok")):
                with patch("sounddevice.query_devices", return_value=[]):
                    results = run_all_checks()
        assert isinstance(results, list)
        assert all(isinstance(r, CheckResult) for r in results)

    def test_has_critical_true_when_critical_present(self):
        results = [
            CheckResult("A", Severity.OK, "ok"),
            CheckResult("B", Severity.CRITICAL, "bad"),
        ]
        assert has_critical(results) is True

    def test_has_critical_false_when_only_warnings(self):
        results = [
            CheckResult("A", Severity.OK, "ok"),
            CheckResult("B", Severity.WARNING, "warn"),
        ]
        assert has_critical(results) is False

    def test_has_any_problem_true_for_warning(self):
        results = [CheckResult("A", Severity.WARNING, "warn")]
        assert has_any_problem(results) is True

    def test_has_any_problem_false_when_all_ok(self):
        results = [CheckResult("A", Severity.OK, "ok"), CheckResult("B", Severity.OK, "ok")]
        assert has_any_problem(results) is False

    @pytest.mark.skipif(sys.platform != "win32", reason="VC++ only on Windows")
    def test_vc_runtime_included_only_in_frozen_windows(self, monkeypatch, frozen_exe_env):
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "executable", str(frozen_exe_env / "ConductorSBN.exe"))

        with patch("core.startup_checks.check_python_env",
                   return_value=CheckResult("Bundled Python", Severity.OK, "ok")):
            with patch("core.startup_checks.check_torch_importable",
                       return_value=CheckResult("PyTorch", Severity.OK, "ok")):
                with patch("sounddevice.query_devices", return_value=[]):
                    import ctypes
                    with patch.object(ctypes, "WinDLL", return_value=MagicMock()):
                        results = run_all_checks()

        names = [r.name for r in results]
        assert "VC++ Runtime" in names
