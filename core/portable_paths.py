"""
core/portable_paths.py — Keep saved config paths valid on any PC.

Config files are committed to git and shared between machines, so a path inside
the project is stored relative to the project root ("assets/music/scenes/X").
Paths outside it stay absolute.
"""

from __future__ import annotations

from pathlib import Path


def to_portable(path: str, root: "str | Path" = ".") -> str:
    """Return *path* relative to *root* with forward slashes, if it is inside it."""
    if not path:
        return path
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return str(path)


def from_portable(path: str, root: "str | Path" = ".") -> str:
    """Inverse of to_portable(): return an absolute path."""
    return str(Path(root).resolve() / path) if path else path
