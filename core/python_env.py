"""
core/python_env.py — Locate the bundled portable Python interpreter.

In the frozen exe, python_env/ sits next to ConductorSBN.exe.
In dev mode, it sits at the project root (one level above this file's directory).
"""

from __future__ import annotations

import os
import sys


def get_bundled_python() -> str | None:
    """
    Return the path to the bundled portable Python executable, or None if it
    cannot be found in frozen mode (caller should fall back to find_system_python).

    - Frozen exe:  <exe_dir>/python_env/python.exe
    - Dev mode:    <project_root>/python_env/python.exe, or sys.executable as
                   a final fallback so dev runs work without the env present.
    """
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        # core/ lives one level below the project root
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    bundled = os.path.join(base, "python_env", "python.exe")
    if os.path.exists(bundled):
        return bundled

    if not getattr(sys, "frozen", False):
        # Dev machine without python_env/ built yet — use the running interpreter
        return sys.executable

    # Frozen exe with missing python_env/ — log for diagnostics then let caller decide
    try:
        from core.app_logger import get_logger
        get_logger("python_env").critical(
            "python_env/ not found at %s\\python_env\\ — re-install ConductorSBN.", base
        )
    except Exception:
        pass
    return None
