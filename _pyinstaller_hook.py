"""
Runtime hook: runs before any application code when ConductorSBN.exe starts.

Responsibilities
----------------
1. Set the working directory to the bundle root so that relative paths
   (sounds/, config/, vosk-model-*/, ...) resolve correctly.
2. Pre-register DLL directories so packages that call os.add_dll_directory
   in their __init__ (e.g. vosk) can load their native libraries.
3. Add ``~/.conductorsbn/packages/`` to sys.path so any packages that the
   user previously installed through the YT→Stems dependency banner are
   importable immediately — without requiring a restart after install.
"""
import os
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))

    # ── 1. Working directory ──────────────────────────────────────────────
    # Set CWD so all project-relative paths (sounds/, config/, assets/, ...)
    # resolve to the bundle root rather than wherever the exe was launched from.
    os.chdir(base)

    # ── 2. DLL directories ────────────────────────────────────────────────
    if hasattr(os, "add_dll_directory"):
        # Bundle root — catches any DLLs collected at the top level
        os.add_dll_directory(base)

        # vosk ships libvosk.dll inside the vosk/ subfolder
        vosk_dir = os.path.join(base, "vosk")
        if os.path.isdir(vosk_dir):
            os.add_dll_directory(vosk_dir)

    # ── 3. User packages directory ────────────────────────────────────────
    # Packages installed at runtime by the dep-banner go here so they survive
    # app restarts.
    #
    # IMPORTANT: append to the END of sys.path, not insert(0, ...).
    # The PyInstaller bundle already contains numpy, scipy, sounddevice, etc.
    # compiled for the *exact* Python version frozen into the exe.  If the user's
    # machine has a different Python (e.g. 3.11) and pip installed cp311 wheels
    # into this directory as demucs/librosa dependencies, inserting at index 0
    # would shadow the bundled cp313 extensions with incompatible cp311 .pyd
    # files — causing "No module named numpy._core._multiarray_umath".
    # By appending, bundled packages always win; runtime-only packages (torch,
    # demucs, yt_dlp, etc. — all excluded from the bundle) are still found here.
    user_pkg_dir = str(Path.home() / ".conductorsbn" / "packages")
    if os.path.isdir(user_pkg_dir):
        if user_pkg_dir not in sys.path:
            sys.path.append(user_pkg_dir)
        # Also register as a DLL search directory so that native extensions
        # installed here (e.g. cffi _cffi_backend, soundfile libsndfile) load
        # their DLLs correctly on Windows.
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(user_pkg_dir)
