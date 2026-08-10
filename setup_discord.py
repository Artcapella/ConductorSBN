#!/usr/bin/env python3
"""
setup_discord.py — One-time setup for ConductorSBN Discord voice integration.

Run once after installing requirements:
    pip install "discord.py[voice]" soxr
    python setup_discord.py
"""
from __future__ import annotations

import ctypes.util
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent.resolve()
LIBS_DIR = ROOT / "libs"

# Pre-built Windows x64 opus DLL from the opus-tools Windows release.
# If this URL stops working, get the DLL from any of:
#   - https://opus-codec.org/downloads/
#   - An ffmpeg Windows build (extract opus.dll from the bin/ folder)
#   - winget install xiph.OpusCodec  (then find opus.dll in the install path)
OPUS_DLL_URL = (
    "https://github.com/xiph/opus/releases/download/v1.5.2/"
    "opus-1.5.2-win32.zip"
)
OPUS_DLL_NAME = "libopus.x64.dll"


def _check(label: str, ok: bool, hint: str = "") -> bool:
    mark = "OK" if ok else "FAIL"
    print(f"  [{mark}] {label}")
    if not ok and hint:
        print(f"        → {hint}")
    return ok


def check_dependencies() -> bool:
    print("\n── Dependencies ────────────────────────────────────")
    ok = True
    try:
        import discord
        _check(f"discord.py {discord.__version__}", True)
    except ImportError:
        ok = _check("discord.py", False,
                    'pip install "discord.py[voice]"')

    try:
        import nacl
        _check(f"PyNaCl {nacl.__version__}", True)
    except ImportError:
        ok = _check("PyNaCl", False,
                    'pip install "discord.py[voice]"  (pulls PyNaCl automatically)')

    try:
        import soxr
        _check(f"soxr {soxr.__version__}", True)
    except ImportError:
        ok = _check("soxr", False, "pip install soxr")

    return ok


def check_opus() -> bool:
    print("\n── libopus ──────────────────────────────────────────")
    try:
        import discord

        # 1. Try discord's built-in search (works if opus is on PATH or system)
        try:
            discord.opus._load_default()
            if discord.opus.is_loaded():
                _check("libopus (system / PATH)", True)
                return True
        except Exception:
            pass

        # 2. Check project libs/ directory
        local = LIBS_DIR / OPUS_DLL_NAME
        if local.exists():
            discord.opus.load_opus(str(local))
            if discord.opus.is_loaded():
                _check(f"libopus ({local})", True)
                return True

        # 3. Try ctypes auto-discovery
        found = ctypes.util.find_library("opus")
        if found:
            try:
                discord.opus.load_opus(found)
                if discord.opus.is_loaded():
                    _check(f"libopus ({found})", True)
                    return True
            except Exception:
                pass

        _check("libopus", False)
        return False
    except ImportError:
        _check("libopus (discord.py missing)", False)
        return False


def download_opus() -> bool:
    """Attempt to download a pre-built opus DLL for Windows x64."""
    print("\n── Downloading libopus ──────────────────────────────")
    if sys.platform != "win32":
        print("  [SKIP] Not on Windows — install opus via your package manager")
        print("         e.g. brew install opus  /  apt install libopus0")
        return False

    LIBS_DIR.mkdir(exist_ok=True)
    dest = LIBS_DIR / OPUS_DLL_NAME

    # The release zip contains the DLL; we need to extract it.
    import io, zipfile, tempfile

    zip_path = LIBS_DIR / "_opus_download.zip"
    print(f"  Downloading {OPUS_DLL_URL} …")
    try:
        urllib.request.urlretrieve(OPUS_DLL_URL, str(zip_path))
    except Exception as e:
        print(f"  [FAIL] Download failed: {e}")
        _print_manual_instructions(dest)
        return False

    try:
        with zipfile.ZipFile(zip_path) as zf:
            # Find any .dll file in the zip
            dll_entries = [n for n in zf.namelist()
                           if n.lower().endswith(".dll") and "x64" in n.lower()]
            if not dll_entries:
                dll_entries = [n for n in zf.namelist() if n.lower().endswith(".dll")]
            if not dll_entries:
                raise RuntimeError("No DLL found in downloaded zip")
            entry = dll_entries[0]
            with zf.open(entry) as src, open(dest, "wb") as out:
                out.write(src.read())
        print(f"  [OK] Saved to {dest}")
        zip_path.unlink(missing_ok=True)
        return True
    except Exception as e:
        print(f"  [FAIL] Extraction failed: {e}")
        zip_path.unlink(missing_ok=True)
        _print_manual_instructions(dest)
        return False


def _print_manual_instructions(dest: Path) -> None:
    print()
    print("  ┌─ Manual install ──────────────────────────────────────┐")
    print("  │ 1. Get a Windows x64 opus DLL via one of:             │")
    print("  │    a) winget install xiph.OpusCodec                   │")
    print("  │       Then find opus.dll in its install folder        │")
    print("  │    b) Download an ffmpeg Windows build from           │")
    print("  │       https://github.com/BtbN/FFmpeg-Builds/releases  │")
    print("  │       Extract bin/opus.dll from the zip               │")
    print(f" │ 2. Rename the file to:  {OPUS_DLL_NAME}              │")
    print(f" │ 3. Place it at:         {dest}  │")
    print("  │ 4. Re-run this script to verify                       │")
    print("  └───────────────────────────────────────────────────────┘")


def main() -> None:
    print("ConductorSBN — Discord integration setup")
    print("=" * 52)

    deps_ok = check_dependencies()
    if not deps_ok:
        print('\nInstall missing packages first, then re-run this script.')
        sys.exit(1)

    opus_ok = check_opus()
    if not opus_ok:
        print()
        answer = input("  Attempt automatic download of libopus? [y/N] ").strip().lower()
        if answer == "y":
            opus_ok = download_opus()
            if opus_ok:
                opus_ok = check_opus()  # verify it loads
        if not opus_ok:
            _print_manual_instructions(LIBS_DIR / OPUS_DLL_NAME)

    print()
    if deps_ok and opus_ok:
        print("All checks passed. Discord integration is ready.")
        print("Start ConductorSBN and open the Discord Voice panel.")
    else:
        print("Some checks failed — see above for instructions.")
        sys.exit(1)


if __name__ == "__main__":
    main()
