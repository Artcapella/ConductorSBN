"""
Runtime hook: fix working directory and pre-register DLL directories so that
packages like vosk (which call os.add_dll_directory on their own folder) can
find their native libraries when frozen by PyInstaller.
"""
import sys
import os

if getattr(sys, "frozen", False):
    base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))

    # Set CWD so relative paths (sounds/, config/, vosk-model-*/...) resolve.
    os.chdir(base)

    # Pre-register DLL search directories.
    # vosk/__init__.py calls os.add_dll_directory(os.path.dirname(__file__))
    # which maps to _internal/vosk/ – make sure it physically exists and is
    # registered before any import tries to load libvosk.dll.
    if hasattr(os, "add_dll_directory"):
        # Register _MEIPASS root (catches DLLs collected at the top level)
        os.add_dll_directory(base)

        # Register _internal/vosk/ if it was collected there
        vosk_dir = os.path.join(base, "vosk")
        if os.path.isdir(vosk_dir):
            os.add_dll_directory(vosk_dir)
