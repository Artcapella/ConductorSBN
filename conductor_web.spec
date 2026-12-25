# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for ConductorSBN Web GUI (browser-based interface)
# Run via:  build.py --web   OR directly: pyinstaller conductor_web.spec

import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

block_cipher = None
_here = os.path.abspath(SPECPATH)  # noqa: F821


# ---------------------------------------------------------------------------
# Data files
# ---------------------------------------------------------------------------
datas = []

# The entire gui_web/static directory — HTML, CSS, JSX served by Flask
_static_src = os.path.join(_here, "gui_web", "static")
datas.append((_static_src, "gui_web/static"))

# Flask template/static internals
datas += collect_data_files("flask")

# Core project modules that server.py imports at runtime
for folder in ("config", "sounds"):
    p = os.path.join(_here, folder)
    if os.path.exists(p):
        datas.append((p, folder))

# Collect data files for optional audio/gesture backends (if installed)
def _safe_collect(pkg):
    try:
        return collect_data_files(pkg)
    except Exception:
        return []

for _pkg in ("sounddevice", "mediapipe", "pedalboard", "scipy", "pygame"):
    datas += _safe_collect(_pkg)


# ---------------------------------------------------------------------------
# Hidden imports
# ---------------------------------------------------------------------------
import sys as _sys
_stdlib = sorted(_sys.stdlib_module_names) if hasattr(_sys, "stdlib_module_names") else []

def _available(*names):
    """Return names that are importable in this environment."""
    out = []
    for n in names:
        try:
            __import__(n)
            out.append(n)
        except ImportError:
            pass
    return out

hiddenimports = _stdlib + [
    # Flask stack
    "flask",
    "flask.json",
    "flask.json.provider",
    "werkzeug",
    "werkzeug.serving",
    "werkzeug.debug",
    "werkzeug.routing",
    "click",
    "jinja2",
    "jinja2.ext",
    "markupsafe",
    "itsdangerous",
    # Project core (for python-env / dependency lookups)
    "core.dependency_manager",
    "core.python_env",
    "core.yt_to_stems",
    "core.sound_manager",
    "core.voice_effects",
    "core.gesture_detector",
    # Web backend singletons
    "gui_web",
    "gui_web.server",
    "gui_web.backend",
    # Adaptive mixer (if installed alongside the app)
    "adaptive_mixer",
    "adaptive_mixer.mixer",
    "adaptive_mixer.scene_manager",
    # Windows registry (used by dependency_manager to find Python)
    "winreg",
    "importlib.util",
    "importlib.metadata",
    # Misc
    "yaml",
    "typing_extensions",
    "uuid",
    "queue",
    "threading",
] + _available(
    # Audio / gesture backend deps — bundled only if installed in this env.
    # GracefulBackend.available() will return False at runtime if missing.
    "sounddevice",
    "numpy", "numpy.core", "numpy.core._multiarray_umath",
    "soundfile",
    "pygame", "pygame.mixer",
    "scipy", "scipy.signal",
    "pedalboard",
    "mediapipe",
    "cv2",
    "pynput", "pynput.keyboard", "pynput.mouse",
    "vosk", "srt", "tqdm", "requests", "_cffi_backend",
)


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
import os as _os
_os.environ["_CONDUCTORSBN_ANALYSIS"] = "1"

a = Analysis(
    ["web_main.py"],
    pathex=[_here],
    # Offline speech (SpeechBackend): libvosk.dll + its MinGW runtime DLLs
    # must sit in _internal/vosk/, where vosk.open_dll() looks for them.
    binaries=collect_dynamic_libs("vosk"),
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["_pyinstaller_hook.py"] if os.path.exists(
        os.path.join(_here, "_pyinstaller_hook.py")) else [],
    excludes=[
        # Heavy ML stack — handled by bundled Python env subprocess at runtime
        "torch", "torchaudio", "torchvision",
        "demucs", "librosa",
        "yt_dlp", "static_ffmpeg",
        # Desktop GUI toolkit (not needed in web mode)
        "customtkinter", "darkdetect", "tkinter",
        # NOTE: do not exclude matplotlib — `import mediapipe` (0.10.3x) imports
        # it, so excluding it silently disables gesture detection.
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ConductorSBNWeb",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    # console=True so users see the server URL and can Ctrl+C to stop
    console=True,
    icon="assets/icon.ico" if os.path.exists(
        os.path.join(_here, "assets", "icon.ico")) else None,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="ConductorSBNWeb",
)
