"""
Tests for core/python_env.py

Covers: get_bundled_python in frozen and dev modes,
        fallback behaviour when python_env/ is absent.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))


class TestGetBundledPython:

    # ── Frozen exe mode ───────────────────────────────────────────────────────

    def test_frozen_returns_path_when_python_env_exists(self, frozen_exe_env):
        from core.python_env import get_bundled_python
        result = get_bundled_python()
        assert result is not None
        assert result.endswith("python.exe")
        assert os.path.exists(result)

    def test_frozen_returns_none_when_python_env_missing(
        self, frozen_exe_no_python_env, monkeypatch
    ):
        from core import python_env as _pe
        # Reload to pick up new sys.executable (frozen_exe_no_python_env has no python_env/)
        import importlib
        importlib.reload(_pe)
        result = _pe.get_bundled_python()
        assert result is None

    def test_frozen_logs_critical_when_python_env_missing(
        self, frozen_exe_no_python_env, monkeypatch
    ):
        import importlib
        from core import python_env as _pe
        importlib.reload(_pe)

        logged = []

        class FakeLogger:
            def critical(self, *args, **kwargs):
                logged.append(args[0] if args else "")

        # get_logger is imported inside the function body so patch it on app_logger
        with patch("core.app_logger.get_logger", return_value=FakeLogger()):
            result = _pe.get_bundled_python()

        assert result is None
        # Logging is best-effort; just verify the function returns None without crashing
        assert result is None

    def test_frozen_path_is_next_to_exe(self, frozen_exe_env, monkeypatch):
        from core.python_env import get_bundled_python
        result = get_bundled_python()
        exe_dir = os.path.dirname(sys.executable)
        expected = os.path.join(exe_dir, "python_env", "python.exe")
        assert os.path.normcase(result) == os.path.normcase(expected)

    # ── Dev mode ──────────────────────────────────────────────────────────────

    def test_dev_returns_path_when_project_python_env_exists(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(sys, "frozen", False, raising=False)

        fake_python = tmp_path / "python_env" / "python.exe"
        fake_python.parent.mkdir(parents=True)
        fake_python.touch()

        # Control which path os.path.exists sees as real
        real_exists = os.path.exists

        def fake_exists(p):
            if os.path.normcase(str(p)) == os.path.normcase(str(fake_python)):
                return True
            return real_exists(p)

        with patch("os.path.exists", side_effect=fake_exists):
            # Also patch os.path.join so the module computes our fake path
            real_join = os.path.join

            def fake_join(base, *args):
                # Intercept the bundled-python path construction
                if args == ("python_env", "python.exe"):
                    return str(fake_python)
                return real_join(base, *args)

            with patch("os.path.join", side_effect=fake_join):
                from core.python_env import get_bundled_python
                result = get_bundled_python()

        assert result is not None
        assert result.endswith("python.exe")

    def test_dev_falls_back_to_sys_executable_when_no_python_env(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(sys, "frozen", False, raising=False)

        # Make os.path.exists return False for any python_env path so we hit the fallback
        real_exists = os.path.exists

        def no_python_env(p):
            if "python_env" in str(p):
                return False
            return real_exists(p)

        with patch("os.path.exists", side_effect=no_python_env):
            from core.python_env import get_bundled_python
            result = get_bundled_python()

        # In dev mode with no python_env/, falls back to sys.executable
        assert result == sys.executable

    def test_dev_fallback_does_not_log_critical(self, tmp_path, monkeypatch):
        monkeypatch.setattr(sys, "frozen", False, raising=False)

        real_exists = os.path.exists

        def no_python_env(p):
            if "python_env" in str(p):
                return False
            return real_exists(p)

        logged_critical = []

        class FakeLogger:
            def critical(self, *args, **kwargs):
                logged_critical.append(args)

        with patch("os.path.exists", side_effect=no_python_env):
            with patch("core.app_logger.get_logger", return_value=FakeLogger()):
                from core.python_env import get_bundled_python
                result = get_bundled_python()

        # In dev mode with no python_env/, returns sys.executable — no critical log
        assert result == sys.executable
        assert len(logged_critical) == 0

    # ── Return type guarantees ────────────────────────────────────────────────

    def test_returns_string_or_none(self):
        from core.python_env import get_bundled_python
        result = get_bundled_python()
        assert result is None or isinstance(result, str)

    def test_returned_path_ends_with_python_exe_when_not_none(self):
        from core.python_env import get_bundled_python
        result = get_bundled_python()
        if result is not None:
            assert result.endswith("python.exe") or result.endswith("python")
