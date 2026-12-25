"""
core/startup_checks.py — First-run and periodic health checks.

Checks:
  1. python_env integrity  — python_env/python.exe exists next to the exe
  2. PyTorch smoke test    — cached subprocess probe (re-runs if >24h or failed)
  3. Audio input device    — at least one input device via sounddevice
  4. VC++ runtime DLLs     — MSVCP140.dll + VCRUNTIME140.dll loadable (frozen only)

Severity:
  OK       — everything fine
  WARNING  — degraded but usable (e.g. no mic)
  CRITICAL — a core feature (YT→Stems) will definitely fail

The torch probe is the expensive check (~5–60 s). Its result is cached in
%APPDATA%\\ConductorSBN\\health_cache.json and re-used for 24 hours.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path


class Severity(Enum):
    OK       = auto()
    WARNING  = auto()
    CRITICAL = auto()


@dataclass
class CheckResult:
    name:     str
    severity: Severity
    message:  str
    detail:   str = ""


# ── Cache helpers ─────────────────────────────────────────────────────────────

_CACHE_PATH = Path(os.environ.get("APPDATA", str(Path.home()))) / "ConductorSBN" / "health_cache.json"
_CACHE_TTL  = 86_400  # 24 hours


def _load_cache() -> dict:
    try:
        return json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_cache(data: dict) -> None:
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _CACHE_PATH.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        pass


# ── Individual checks ─────────────────────────────────────────────────────────

def check_python_env() -> CheckResult:
    from core.python_env import app_base_dirs, get_bundled_python
    python = get_bundled_python()
    if python and os.path.isfile(python):
        return CheckResult("Bundled Python", Severity.OK, f"Found: {python}")
    if getattr(sys, "frozen", False):
        expected = "\n".join(
            os.path.join(base, "python_env", "python.exe") for base in app_base_dirs()
        )
        return CheckResult(
            "Bundled Python", Severity.CRITICAL,
            "python_env/ is missing — YT\u2192Stems will not work.",
            detail=(
                f"Looked for:\n{expected}\n\n"
                "Re-install ConductorSBN. If the problem persists, "
                "run the installer as Administrator."
            ),
        )
    return CheckResult("Bundled Python", Severity.OK, "Dev mode — using sys.executable")


def check_torch_importable() -> CheckResult:
    """Probe bundled Python for torch. Result cached for 24 hours."""
    from core.python_env import get_bundled_python

    if not getattr(sys, "frozen", False):
        return CheckResult("PyTorch (bundled)", Severity.OK, "Dev mode — skipped")

    python = get_bundled_python()
    if python is None:
        return CheckResult(
            "PyTorch (bundled)", Severity.CRITICAL,
            "Skipped — python_env missing."
        )

    cache = _load_cache()
    entry = cache.get("torch_probe", {})
    age   = time.time() - entry.get("ts", 0)
    if entry.get("ok") and age < _CACHE_TTL:
        return CheckResult(
            "PyTorch (bundled)", Severity.OK,
            f"torch {entry.get('ver', '?')} — cached OK"
        )

    try:
        result = subprocess.run(
            [python, "-c", "import torch; print(torch.__version__)"],
            capture_output=True, text=True, timeout=60,
            env={**os.environ, "PYTHONPATH": "", "PYTHONHOME": "", "PYTHONNOUSERSITE": "1"},
        )
        if result.returncode == 0:
            ver = result.stdout.strip()
            _save_cache({**cache, "torch_probe": {"ok": True, "ts": time.time(), "ver": ver}})
            return CheckResult("PyTorch (bundled)", Severity.OK, f"torch {ver} — OK")
        _save_cache({**cache, "torch_probe": {"ok": False, "ts": time.time()}})
        return CheckResult(
            "PyTorch (bundled)", Severity.WARNING,
            "torch failed to import in bundled Python.",
            detail=(
                f"Exit code {result.returncode}\n"
                f"{result.stderr[:400]}\n\n"
                "Try reinstalling ConductorSBN."
            ),
        )
    except subprocess.TimeoutExpired:
        return CheckResult(
            "PyTorch (bundled)", Severity.WARNING,
            "torch import probe timed out (60 s).",
            detail="This may indicate a corrupt python_env/. Try reinstalling.",
        )
    except Exception as exc:
        return CheckResult("PyTorch (bundled)", Severity.WARNING, f"Probe error: {exc}")


def check_audio_device() -> CheckResult:
    try:
        import sounddevice as sd
        inputs = [d for d in sd.query_devices() if d.get("max_input_channels", 0) > 0]
        if inputs:
            return CheckResult("Audio Input", Severity.OK, f"{len(inputs)} input device(s) found.")
        return CheckResult(
            "Audio Input", Severity.WARNING,
            "No audio input devices found.",
            detail=(
                "Voice recognition and audio capture will not work.\n"
                "Connect a microphone and restart ConductorSBN."
            ),
        )
    except Exception as exc:
        return CheckResult("Audio Input", Severity.WARNING, f"Could not query audio: {exc}")


def check_vc_runtime() -> CheckResult:
    import ctypes
    missing = []
    for dll in ("MSVCP140.dll", "VCRUNTIME140.dll"):
        try:
            ctypes.WinDLL(dll)
        except OSError:
            missing.append(dll)
    if not missing:
        return CheckResult("VC++ Runtime", Severity.OK, "MSVCP140 + VCRUNTIME140 present.")
    return CheckResult(
        "VC++ Runtime", Severity.CRITICAL,
        f"Missing: {', '.join(missing)}",
        detail=(
            "The Visual C++ 2015\u20132022 Redistributable is required.\n"
            "Download: https://aka.ms/vs/17/release/vc_redist.x64.exe\n"
            "After installing, restart ConductorSBN."
        ),
    )


# ── Public API ────────────────────────────────────────────────────────────────

def run_all_checks() -> list[CheckResult]:
    results: list[CheckResult] = []
    results.append(check_python_env())
    results.append(check_torch_importable())
    results.append(check_audio_device())
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        results.append(check_vc_runtime())
    return results


def has_critical(results: list[CheckResult]) -> bool:
    return any(r.severity == Severity.CRITICAL for r in results)


def has_any_problem(results: list[CheckResult]) -> bool:
    return any(r.severity != Severity.OK for r in results)
