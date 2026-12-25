# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for ConductorSBN
# Run via:  build.bat   (or directly: pyinstaller conductor.spec)

import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_all

block_cipher = None

# ---------------------------------------------------------------------------
# Data files – (source, dest_folder_in_bundle)
# ---------------------------------------------------------------------------
datas = []
binaries = []

# vosk: must be collected as physical files (not compressed into PYZ) so that
# vosk's __init__.py can call os.add_dll_directory() on the real folder and
# load libvosk.dll at runtime.
_vosk_d, _vosk_b, _vosk_h = collect_all("vosk")
datas    += _vosk_d
binaries += _vosk_b

# numpy: collect all binaries explicitly so the .pyd version matches the
# Python interpreter baked into the frozen exe (avoids cp311 vs cp313 mismatch).
_np_d, _np_b, _np_h = collect_all("numpy")
datas    += _np_d
binaries += _np_b

# Package assets that live inside site-packages
datas += collect_data_files("customtkinter")
datas += collect_data_files("mediapipe")

# Project data folders
_here = os.path.abspath(SPECPATH)  # noqa: F821 – SPECPATH is injected by PyInstaller

def _dir(src_rel, dest=None):
    src = os.path.join(_here, src_rel)
    return (src, dest or src_rel) if os.path.exists(src) else None

# Bundle entire small directories
for folder in ("config", "models"):
    entry = _dir(folder)
    if entry:
        datas.append(entry)

# Bundle only the necessary subdirectories of assets/ — NOT music/scenes (user
# stem files, 4+ GB) and NOT soundfonts/ (large .sf2 files, 142 MB).
for sub in ("textures", "leitmotifs"):
    entry = _dir(f"assets/{sub}", f"assets/{sub}")
    if entry:
        datas.append(entry)

# NOTE: "sounds", "music", "vosk-model-small-en-us-0.15", "assets/music", and
# "assets/soundfonts" are intentionally excluded from the bundle.
# Users download assets via the in-app Setup view.

# ---------------------------------------------------------------------------
# Hidden imports that PyInstaller's static analysis tends to miss
# ---------------------------------------------------------------------------

# ── Entire stdlib ──────────────────────────────────────────────────────────
# Runtime-installed packages (demucs, torch, yt_dlp, librosa …) import
# arbitrary stdlib modules that PyInstaller's static analyser never sees
# (they're only reachable through the runtime-installed code).  Rather than
# playing whack-a-mole every time a new "No module named <stdlib>" surfaces,
# we pull in the complete stdlib in one shot.
#
# sys.stdlib_module_names  →  frozenset of every top-level stdlib name
# (available since Python 3.10; the venv used to build this exe is 3.10+)
import sys as _sys
_stdlib_hidden = sorted(_sys.stdlib_module_names) if hasattr(_sys, "stdlib_module_names") else []

hiddenimports = _stdlib_hidden + [
    # audio / speech
    "vosk",
    "sounddevice",
    "sounddevice._sounddevice",
    "numpy",
    # NumPy 2.x reorganised internals from numpy.core → numpy._core
    "numpy._core",
    "numpy._core._multiarray_umath",
    "numpy._core._multiarray_tests",
    "numpy._core.multiarray",
    "numpy._core.umath",
    "numpy._core._methods",
    "numpy._core.fromnumeric",
    "numpy._core.numeric",
    "numpy._core.numerictypes",
    # Keep legacy paths for NumPy <2 compatibility
    "numpy.core._methods",
    "numpy.lib.format",
    "pygame",
    "pygame.mixer",
    "scipy",
    "scipy.signal",
    "pedalboard",
    # UI
    "customtkinter",
    "darkdetect",
    # vision
    "mediapipe",
    "cv2",
    "PIL",
    "PIL.Image",
    "PIL.ImageTk",
    # input
    "pynput",
    "pynput.keyboard",
    "pynput.mouse",
    # third-party extras that static analysis misses
    "yaml",
    "typing_extensions",
    "winreg",          # used by dependency_manager to find Python on Windows
    "importlib.util",
    "importlib.metadata",
    # ConductorSBN new modules — must be explicit so PyInstaller bundles them
    "core.dependency_manager",
    "core.model_manager",
    "core.asset_manager",
    "gui.stems_view",
    "gui.setup_view",
    "core.yt_to_stems",   # bundled so `from core import yt_to_stems` works frozen
    "core.batch_run",
]

# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
# Tell gui_main.py not to launch the GUI if PyInstaller executes it as
# __main__ during module collection. The env var is inherited by any
# subprocess PyInstaller spawns, so the guard in gui_main.py fires reliably.
import os as _os
_os.environ["_CONDUCTORSBN_ANALYSIS"] = "1"

a = Analysis(
    ["gui_main.py"],
    pathex=[_here],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["_pyinstaller_hook.py"],
    excludes=[
        "spotipy",       # optional dep – skip if not installed
        # Runtime-install packages (managed by dependency_manager) — must NOT be
        # auto-discovered from the venv or the bundle balloons to 5+ GB.
        "torch", "torchaudio", "torchvision",
        "demucs", "librosa", "soundfile",
        "yt_dlp", "static_ffmpeg",
        # NOTE: do not exclude matplotlib — `import mediapipe` (0.10.3x) imports
        # it, so excluding it silently disables gesture detection.
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)  # noqa: F821

# ---------------------------------------------------------------------------
# EXE  (set console=True temporarily if you need to see startup errors)
# ---------------------------------------------------------------------------
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,   # keeps binaries separate → much faster startup
    name="ConductorSBN",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon="assets/icon.ico" if os.path.exists("assets/icon.ico") else None,
)

# ---------------------------------------------------------------------------
# COLLECT  – bundles exe + binaries + data into dist/ConductorSBN/
# ---------------------------------------------------------------------------
coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="ConductorSBN",
)

# ---------------------------------------------------------------------------
# NOTE: To build a true single-file EXE (much slower to launch – it must
# extract the vosk model + all sounds to a temp dir on every run), replace
# the EXE + COLLECT blocks above with the single-file variant below and
# remove the   exclude_binaries=True   line from the EXE block.
#
#   exe = EXE(pyz, a.scripts, a.binaries, a.zipfiles, a.datas, [],
#             name='ConductorSBN', debug=False, strip=False, upx=True,
#             console=False, runtime_tmpdir=None)
# ---------------------------------------------------------------------------
