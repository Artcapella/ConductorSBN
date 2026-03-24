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

# Package assets that live inside site-packages
datas += collect_data_files("customtkinter")
datas += collect_data_files("mediapipe")

# Project data folders
_here = os.path.abspath(SPECPATH)  # noqa: F821 – SPECPATH is injected by PyInstaller

def _dir(name):
    src = os.path.join(_here, name)
    return (src, name) if os.path.exists(src) else None

for folder in ("sounds", "config", "assets", "models", "music",
               "vosk-model-small-en-us-0.15"):
    entry = _dir(folder)
    if entry:
        datas.append(entry)

# ---------------------------------------------------------------------------
# Hidden imports that PyInstaller's static analysis tends to miss
# ---------------------------------------------------------------------------
hiddenimports = [
    # audio / speech
    "vosk",
    "sounddevice",
    "sounddevice._sounddevice",
    "numpy",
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
    # stdlib
    "ctypes",
    "yaml",
    "json",
    "threading",
]

# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
a = Analysis(
    ["gui_main.py"],
    pathex=[_here],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["_pyinstaller_hook.py"],
    excludes=["spotipy"],          # optional dep – skip if not installed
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
    console=False,           # no console window (GUI app)
    icon=None,               # set to e.g. "assets/icon.ico" if you have one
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
