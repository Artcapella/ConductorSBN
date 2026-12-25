#!/usr/bin/env python3
"""
setup_python_env.py — One-time dev-machine setup for the portable Python environment.

Run this ONCE before building the distribution:
    python setup_python_env.py

What it does:
  1. Downloads the Python 3.11 Windows embeddable package (64-bit)
  2. Edits python311._pth to enable site-packages (uncomment "import site")
  3. Bootstraps pip via get-pip.py
  4. pip-installs torch, torchaudio, demucs, yt-dlp, librosa, soundfile, static-ffmpeg
     into the env's own site-packages

The result is a self-contained python_env/ directory (~2-4 GB due to torch) that
build.py then copies into dist/ConductorSBN/ alongside the PyInstaller exe.
"""

import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ENV_DIR = "python_env"
PY_VERSION = "3.11.9"
PY_ZIP = f"python-{PY_VERSION}-embed-amd64.zip"
PY_URL = f"https://www.python.org/ftp/python/{PY_VERSION}/{PY_ZIP}"
GET_PIP_URL = "https://bootstrap.pypa.io/get-pip.py"

# Use CPU-only torch to keep the env portable (no CUDA requirement on user machines).
# Swap the index URL for cu121/cu124 if you want GPU support.
TORCH_INDEX = "https://download.pytorch.org/whl/cpu"

PACKAGES = [
    # numpy must be pinned <2 before torch — torch 2.1.2 was compiled against
    # NumPy 1.x and will crash at runtime if NumPy 2.x is present.
    "numpy<2.0",
    # typing_extensions must be installed into the bundled env's own site-packages.
    # Without this, the embeddable Python may pick it up from the dev machine's
    # %APPDATA%\Python\Python311\site-packages — which won't exist on target machines.
    "typing_extensions",
    # torch — largest download, pin versions that are tested together
    f"torch==2.1.2 --index-url {TORCH_INDEX}",
    f"torchaudio==2.1.2 --index-url {TORCH_INDEX}",
    # demucs and its runtime deps
    "demucs==4.1.0",
    "soundfile==0.14.0",
    "librosa==0.11.0",
    # downloader (never pinned: YouTube breaks old versions) + ffmpeg. "[default]" pulls in yt-dlp-ejs (YouTube
    # challenge solver scripts) and deno is the JS runtime that executes them —
    # without both, YouTube rejects downloads with HTTP 403 Forbidden.
    "yt-dlp[default]",
    "deno",
    "static-ffmpeg==3.0",
]


def _download(url: str, dest: str) -> None:
    print(f"  Downloading {os.path.basename(dest)} ...")
    urllib.request.urlretrieve(url, dest)
    print(f"  Saved {dest}")


def setup() -> None:
    root = os.path.dirname(os.path.abspath(__file__))
    env_dir = os.path.join(root, ENV_DIR)
    zip_path = os.path.join(root, PY_ZIP)

    # ── 1. Download embeddable Python zip ─────────────────────────────────────
    if not os.path.exists(zip_path):
        _download(PY_URL, zip_path)
    else:
        print(f"  Found cached {PY_ZIP}")

    # ── 2. Extract ─────────────────────────────────────────────────────────────
    if os.path.exists(env_dir):
        print(f"  Removing existing {ENV_DIR}/")
        shutil.rmtree(env_dir)
    print(f"  Extracting to {ENV_DIR}/")
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(env_dir)

    # ── 3. Enable site-packages ────────────────────────────────────────────────
    # The embeddable zip ships with "import site" commented out in ._pth.
    # Without this, pip's installed packages are invisible to the interpreter.
    pth_file = os.path.join(env_dir, "python311._pth")
    if not os.path.exists(pth_file):
        print(f"  [WARN] {pth_file} not found — skipping site-packages patch")
    else:
        content = open(pth_file).read()
        if "#import site" in content:
            content = content.replace("#import site", "import site")
            with open(pth_file, "w") as f:
                f.write(content)
            print("  Patched python311._pth: uncommented 'import site'")
        else:
            print("  python311._pth already has 'import site' enabled")

    python_exe = os.path.join(env_dir, "python.exe")

    # ── 4. Bootstrap pip via get-pip.py ───────────────────────────────────────
    # ensurepip is present in the embedded zip but can be unreliable;
    # get-pip.py is the officially recommended bootstrap for embeddable packages.
    get_pip = os.path.join(env_dir, "get-pip.py")
    _download(GET_PIP_URL, get_pip)
    print("  Bootstrapping pip ...")
    subprocess.run([python_exe, get_pip], check=True)
    os.remove(get_pip)

    # ── 5. Install packages ────────────────────────────────────────────────────
    print("\n  Installing packages (this will take a while for torch) ...\n")
    for pkg_spec in PACKAGES:
        # Split "package flags" into separate argv elements
        parts = pkg_spec.split()
        print(f"  pip install {' '.join(parts)}")
        pip_env = {**os.environ, "PYTHONNOUSERSITE": "1"}
        subprocess.run(
            [python_exe, "-m", "pip", "install",
             "--no-warn-script-location",
             "--prefer-binary",
             *parts],
            check=True,
            env=pip_env,
        )

    # ── 6. Summary ─────────────────────────────────────────────────────────────
    total_bytes = sum(
        os.path.getsize(os.path.join(dp, f))
        for dp, _, fns in os.walk(env_dir)
        for f in fns
    )
    print(f"\n  python_env/ ready — {total_bytes / 1e9:.1f} GB")
    print(f"  Python exe: {python_exe}")
    print("\n  Next step: run   build.bat   (or python build.py) to build the exe.")


if __name__ == "__main__":
    setup()
