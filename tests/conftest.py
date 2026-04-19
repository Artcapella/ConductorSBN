"""
Shared pytest fixtures for ConductorSBN YTtoStems test suite.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest


# ── Home / user-packages dir ──────────────────────────────────────────────────

@pytest.fixture
def tmp_home(tmp_path, monkeypatch):
    """
    Redirect Path.home() to a temporary directory.

    Creates the .conductorsbn/packages/ tree so dependency_manager helpers
    that call get_user_packages_dir() write to the temp dir, not the real home.
    """
    home = tmp_path / "home"
    home.mkdir()
    pkg_dir = home / ".conductorsbn" / "packages"
    pkg_dir.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", staticmethod(lambda: home))
    return home


@pytest.fixture
def appdata_dir(monkeypatch, tmp_path):
    """Redirect %APPDATA% to a temp directory."""
    ad = tmp_path / "appdata"
    ad.mkdir()
    monkeypatch.setenv("APPDATA", str(ad))
    return ad


# ── Frozen-exe environment ────────────────────────────────────────────────────

@pytest.fixture
def frozen_exe_env(monkeypatch, tmp_path):
    """
    Simulate running inside a PyInstaller frozen exe.

    Sets sys.frozen = True and sys.executable to a fake .exe path.
    Creates python_env/python.exe next to the exe so python_env checks pass.
    Returns the exe directory path.
    """
    exe_dir = tmp_path / "dist" / "ConductorSBN"
    exe_dir.mkdir(parents=True)
    fake_exe = exe_dir / "ConductorSBN.exe"
    fake_exe.touch()

    python_env_dir = exe_dir / "python_env"
    python_env_dir.mkdir()
    fake_python = python_env_dir / "python.exe"
    fake_python.touch()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    return exe_dir


@pytest.fixture
def frozen_exe_no_python_env(monkeypatch, tmp_path):
    """
    Simulate a frozen exe where python_env/ is MISSING.
    Used to test CRITICAL health-check paths.
    """
    exe_dir = tmp_path / "dist" / "ConductorSBN"
    exe_dir.mkdir(parents=True)
    fake_exe = exe_dir / "ConductorSBN.exe"
    fake_exe.touch()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    return exe_dir


# ── Subprocess helpers ────────────────────────────────────────────────────────

def make_completed_process(returncode=0, stdout="", stderr=""):
    """Return a mock subprocess.CompletedProcess with the given fields."""
    cp = MagicMock()
    cp.returncode = returncode
    cp.stdout = stdout
    cp.stderr = stderr
    return cp


@pytest.fixture
def real_python():
    """Return the current interpreter path (for integration-style tests)."""
    return sys.executable
