"""
core/app_logger.py — Persistent rotating log for the frozen (windowed) exe.

In console=False mode sys.stderr is None, so print() and stderr output
silently disappear. This provides a durable diagnostic channel that survives
restarts and can be sent as a bug report.

Log location: %APPDATA%\\ConductorSBN\\logs\\conductorsbn.log
"""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_logger: logging.Logger | None = None


def get_logger(name: str = "ConductorSBN") -> logging.Logger:
    global _logger
    if _logger is not None:
        return _logger.getChild(name) if name != "ConductorSBN" else _logger

    log_dir = Path(os.environ.get("APPDATA", str(Path.home()))) / "ConductorSBN" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "conductorsbn.log"

    root = logging.getLogger("ConductorSBN")
    root.setLevel(logging.DEBUG)

    fh = RotatingFileHandler(
        log_path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    fh.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-8s  %(message)s"))
    root.addHandler(fh)

    if not getattr(sys, "frozen", False):
        sh = logging.StreamHandler()
        sh.setFormatter(logging.Formatter("%(levelname)-8s %(message)s"))
        root.addHandler(sh)

    _logger = root
    return root.getChild(name) if name != "ConductorSBN" else root
