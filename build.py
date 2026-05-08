#!/usr/bin/env python3
"""
ConductorSBN build script.
Run via:    build.bat
Or directly: python build.py
"""
import argparse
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


def _force_rmtree(path: Path) -> None:
    """Remove a directory tree, forcing read-only files writable first (Windows)."""
    import stat

    def _on_error(func, fpath, _exc):
        try:
            os.chmod(fpath, stat.S_IWRITE)
            func(fpath)
        except Exception:
            pass

    shutil.rmtree(str(path), onerror=_on_error)

    # If the directory still exists (locked DLLs, etc.), use rd /s /q as a
    # nuclear fallback — the Windows shell can remove files that Python can't.
    if path.exists() and sys.platform == "win32":
        subprocess.run(["cmd", "/c", "rd", "/s", "/q", str(path)], check=False)
    if path.exists():
        raise RuntimeError(
            f"Could not remove {path}\n"
            "  Close ConductorSBN.exe (or any process using its DLLs) and retry."
        )


def clean() -> None:
    header("Cleaning previous build")
    for name in ("build", "dist", "_internal", "ConductorSBN"):
        p = ROOT / name
        if p.is_dir():
            _force_rmtree(p)
            print(f"  Removed {name}/")
    for name in ("ConductorSBN.zip",):
        p = ROOT / name
        if p.exists():
            p.unlink()
            print(f"  Removed {name}")
    installer_out = ROOT / "installer" / "Output"
    if installer_out.is_dir():
        _force_rmtree(installer_out)
        print("  Removed installer/Output/")


def build_exe() -> None:
    header("Running PyInstaller")
    run([find_pyinstaller(), "--noconfirm", "conductor.spec"], cwd=ROOT)
    exe = ROOT / "dist" / "ConductorSBN" / "ConductorSBN.exe"
    if not exe.exists():
        print(f"\n[ERROR] Build seemed to succeed but exe not found: {exe}")
        print("  Tip: set console=True in conductor.spec to see runtime errors.")
        sys.exit(1)
    print(f"\n  Built: dist/ConductorSBN/ConductorSBN.exe")


def fetch_ffmpeg() -> None:
    header("Fetching bundled FFmpeg binaries")
    fetch_script = ROOT / "installer" / "fetch_ffmpeg.py"
    if not fetch_script.exists():
        print("  [SKIP] installer/fetch_ffmpeg.py not found — ffmpeg will not be bundled.")
        print("         yt-dlp will fall back to system PATH / static-ffmpeg at runtime.")
        return
    run([sys.executable, str(fetch_script)])


def copy_python_env() -> None:
    header("Copying bundled Python environment")
    env_src = ROOT / "python_env"
    env_dst = ROOT / "dist" / "ConductorSBN" / "python_env"

    if not env_src.exists():
        print(f"\n[ERROR] python_env/ not found at {env_src}")
        print("  Run   python setup_python_env.py   first to build the portable Python env.")
        sys.exit(1)

    if env_dst.exists():
        shutil.rmtree(env_dst)
    print(f"  Copying python_env/ → dist/ConductorSBN/python_env/  (may take a moment ...)")
    shutil.copytree(str(env_src), str(env_dst))
    total_bytes = sum(f.stat().st_size for f in env_dst.rglob("*") if f.is_file())
    print(f"  Copied  ({total_bytes / 1e9:.1f} GB)")


def compress() -> None:
    header("Creating distribution archive")
    out_stem = str(ROOT / "ConductorSBN")
    shutil.make_archive(out_stem, "zip", ROOT / "dist", "ConductorSBN")
    zip_path = ROOT / "ConductorSBN.zip"
    size_gb = zip_path.stat().st_size / 1e9
    print(f"  ConductorSBN.zip  ({size_gb:.2f} GB)")


def compile_installer(dev: bool = False) -> None:
    header("Compiling Inno Setup installer")
    try:
        sys.path.insert(0, str(ROOT))
        from installer.build_installer import compile_installer as _compile
        _compile(dev=dev)
    except ImportError:
        print("  [SKIP] installer/build_installer.py not found")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="ConductorSBN build script")
    parser.add_argument("--no-installer", action="store_true",
                        help="Skip Inno Setup compilation (produce zip only)")
    parser.add_argument("--no-zip",       action="store_true",
                        help="Skip zip archive creation")
    parser.add_argument("--dev",          action="store_true",
                        help="Relaxed checks — skip vc_redist requirement for installer")
    args = parser.parse_args()

    header("ConductorSBN - Build")
    print(f"  Python:   {sys.executable}")
    print(f"  Version:  {sys.version.split()[0]}")
    print(f"  Root:     {ROOT}")

    ensure_build_deps()
    clean()
    build_exe()
    copy_python_env()
    fetch_ffmpeg()

    if not args.no_zip:
        compress()

    if not args.no_installer:
        compile_installer(dev=args.dev)
    else:
        print("\n  [--no-installer] Skipping Inno Setup compilation.")

    header("Build complete")
    if not args.no_zip:
        print(f"  Archive:   ConductorSBN.zip")
    if not args.no_installer:
        print(f"  Installer: installer/Output/ConductorSBN_Setup.exe")
    print()


if __name__ == "__main__":
    main()
