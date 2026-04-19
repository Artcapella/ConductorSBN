"""
Runtime hook: runs before any application code when ConductorSBN.exe starts.

Responsibilities
----------------
1. Set the working directory to the bundle root so that relative paths
   (sounds/, config/, vosk-model-*/, ...) resolve correctly.
2. Pre-register DLL directories so packages that call os.add_dll_directory
   in their __init__ (e.g. vosk) can load their native libraries.
3. Add the bundled ``packages/`` directory (next to the exe, populated by
   build.bat) to sys.path so that yt-dlp, demucs, torch, librosa, soundfile,
   etc. are importable on first run — without any internet access or Install All.
4. Add ``~/.conductorsbn/packages/`` to sys.path so user-installed updates
   (via the in-app dep banner) take precedence over the bundled copies.

Layout note (PyInstaller 6 one-folder mode)
-------------------------------------------
PyInstaller 6 places its collected internals in a separate ``_internal/``
subdirectory, so ``sys._MEIPASS`` points to ``<exe_dir>/_internal/``, NOT
to the exe directory itself.  The build script installs the runtime packages
alongside the exe (``<exe_dir>/packages/``), so we must use
``os.path.dirname(sys.executable)`` — not ``sys._MEIPASS`` — to find them.
"""
import os
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    # _internal/ subdir (PyInstaller 6+) — home of bundled .pyd/.dll files
    # and the data files declared in conductor.spec.
    internal_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))

    # Directory that contains ConductorSBN.exe.  In PyInstaller 6+ this is the
    # parent of _internal/.  The build script installs packages/ here.
    exe_dir = os.path.dirname(sys.executable)

    # ── 1. Working directory ──────────────────────────────────────────────
    # Point CWD at _internal/ so relative paths to data files bundled by
    # PyInstaller (config/, models/, assets/textures, etc.) resolve correctly.
    os.chdir(internal_dir)

    # ── 2. DLL directories ────────────────────────────────────────────────
    if hasattr(os, "add_dll_directory"):
        # _internal/ — DLLs/pyds collected by PyInstaller live here
        os.add_dll_directory(internal_dir)

        # exe_dir — some DLLs land next to the exe rather than in _internal/
        if exe_dir != internal_dir:
            os.add_dll_directory(exe_dir)

        # vosk ships libvosk.dll inside the vosk/ subfolder of _internal/
        vosk_dir = os.path.join(internal_dir, "vosk")
        if os.path.isdir(vosk_dir):
            os.add_dll_directory(vosk_dir)

    # ── 3. Bundled packages directory ────────────────────────────────────────
    # build.bat runs `pip install --target dist/ConductorSBN/packages/ ...`
    # AFTER PyInstaller completes, so the packages/ folder lands next to the
    # exe (exe_dir/packages/), NOT inside _internal/.
    #
    # Appended (not prepended) so PyInstaller-frozen packages (numpy, scipy,
    # etc. baked into _internal/) still take precedence over any copies that
    # pip may have installed here using a different Python version.
    # User packages (section 4) are appended after this, allowing the user to
    # override individual packages with newer versions via "Install All".
    bundled_pkg_dir = os.path.join(exe_dir, "packages")
    if os.path.isdir(bundled_pkg_dir):
        if bundled_pkg_dir not in sys.path:
            sys.path.append(bundled_pkg_dir)
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(bundled_pkg_dir)
            # torch stores its native DLLs in torch/lib/
            _torch_lib = os.path.join(bundled_pkg_dir, "torch", "lib")
            if os.path.isdir(_torch_lib):
                os.add_dll_directory(_torch_lib)

    # ── 4. User packages directory ────────────────────────────────────────
    # Packages installed at runtime by the dep-banner go here so they survive
    # app restarts.  Appended after the bundled dir so user-installed updates
    # take precedence over the bundled copies.
    user_pkg_dir = str(Path.home() / ".conductorsbn" / "packages")
    if os.path.isdir(user_pkg_dir):
        if user_pkg_dir not in sys.path:
            sys.path.append(user_pkg_dir)
        # Also register as a DLL search directory so that native extensions
        # installed here (e.g. cffi _cffi_backend, soundfile libsndfile) load
        # their DLLs correctly on Windows.
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(user_pkg_dir)

    # ── 5. python_env DLL directories ────────────────────────────────────
    # Register torch's native DLLs from the bundled Python env so that any
    # future in-process torch import can find them. (Demucs runs out-of-process
    # via python_env/python.exe, but this is a belt-and-suspenders safety net.)
    python_env_dir = os.path.join(exe_dir, "python_env")
    if os.path.isdir(python_env_dir) and hasattr(os, "add_dll_directory"):
        os.add_dll_directory(python_env_dir)
        _torch_env_lib = os.path.join(
            python_env_dir, "Lib", "site-packages", "torch", "lib"
        )
        if os.path.isdir(_torch_env_lib):
            os.add_dll_directory(_torch_env_lib)
