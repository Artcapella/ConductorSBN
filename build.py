#!/usr/bin/env python3
"""
ConductorSBN build script.
Run via:    build.bat
Or directly: python build.py
"""
import os
import sys
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.resolve()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def header(msg: str) -> None:
    bar = "=" * 60
    print(f"\n{bar}\n  {msg}\n{bar}")


def run(cmd: list, **kwargs) -> subprocess.CompletedProcess:
    """Run a command and exit the build if it fails."""
    print("[>] " + " ".join(str(c) for c in cmd))
    result = subprocess.run(cmd, **kwargs)
    if result.returncode != 0:
        print(f"\n[ERROR] Command failed with exit code {result.returncode}")
        sys.exit(result.returncode)
    return result


def pip(*args) -> None:
    run([sys.executable, "-m", "pip"] + list(args))


def find_pyinstaller() -> str:
    """Return the pyinstaller script from the active venv, falling back to PATH."""
    scripts = Path(sys.executable).parent
    for name in ("pyinstaller.exe", "pyinstaller"):
        p = scripts / name
        if p.exists():
            return str(p)
    return "pyinstaller"


# ---------------------------------------------------------------------------
# Build steps
# ---------------------------------------------------------------------------

def ensure_build_deps() -> None:
    header("Checking build dependencies")
    pip("install", "--quiet", "--upgrade", "pyinstaller")
    # Force-reinstall numpy so the .pyd files match this exact Python version.
    # A .pyd version mismatch causes cryptic import errors in the frozen exe.
    pip("install", "--quiet", "--force-reinstall", "numpy")


def clean() -> None:
    header("Cleaning previous build")
    for name in ("build", "dist", "_internal", "ConductorSBN"):
        p = ROOT / name
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
            print(f"  Removed {name}/")
    for name in ("ConductorSBN.zip",):
        p = ROOT / name
        if p.exists():
            p.unlink()
            print(f"  Removed {name}")


def build_exe() -> None:
    header("Running PyInstaller")
    run([find_pyinstaller(), "--noconfirm", "conductor.spec"], cwd=ROOT)
    exe = ROOT / "dist" / "ConductorSBN" / "ConductorSBN.exe"
    if not exe.exists():
        print(f"\n[ERROR] Build seemed to succeed but exe not found: {exe}")
        print("  Tip: set console=True in conductor.spec to see runtime errors.")
        sys.exit(1)
    print(f"\n  Built: dist/ConductorSBN/ConductorSBN.exe")


def bundle_packages() -> None:
    header("Bundling runtime packages")
    pkg = ROOT / "dist" / "ConductorSBN" / "packages"
    print("  Packages: yt-dlp  soundfile  librosa  demucs  static-ffmpeg")
    print("  NOTE: demucs pulls torch (~2 GB) - first build is slow.")
    print("        Subsequent builds reuse pip's wheel cache.\n")
    pip(
        "install",
        "--target", str(pkg),
        "--prefer-binary",
        "yt-dlp",
        "soundfile",
        "librosa",
        "demucs",
        "static-ffmpeg",
    )
    print(f"\n  Installed to: dist/ConductorSBN/packages/")


def compress() -> None:
    header("Creating distribution archive")
    out_stem = str(ROOT / "ConductorSBN")
    shutil.make_archive(out_stem, "zip", ROOT / "dist", "ConductorSBN")
    zip_path = ROOT / "ConductorSBN.zip"
    size_gb = zip_path.stat().st_size / 1e9
    print(f"  ConductorSBN.zip  ({size_gb:.2f} GB)")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    header("ConductorSBN - Build")
    print(f"  Python:   {sys.executable}")
    print(f"  Version:  {sys.version.split()[0]}")
    print(f"  Root:     {ROOT}")

    ensure_build_deps()
    clean()
    build_exe()
    bundle_packages()
    compress()

    header("Build complete")
    print(f"  Archive:  ConductorSBN.zip")
    print("  Copy ConductorSBN.zip to the target machine.")
    print("  On target: extract the zip and run ConductorSBN.exe")
    print()


if __name__ == "__main__":
    main()
