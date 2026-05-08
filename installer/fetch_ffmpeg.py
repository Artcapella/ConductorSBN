#!/usr/bin/env python3
"""
installer/fetch_ffmpeg.py — Fetch ffmpeg/ffprobe from BtbN's static Windows builds.

Called automatically by build.py after PyInstaller runs, before iscc.
Drops ffmpeg.exe and ffprobe.exe into dist/ConductorSBN/ffmpeg/ so the
Inno Setup installer can bundle them alongside the exe.

Why bundle ffmpeg here instead of using static-ffmpeg at runtime?
  - Binaries land in Program Files (trusted by AV) instead of AppData
    (frequently blocked by Avast / Windows Defender for unsigned exes)
  - No network download at user first-run — yt-dlp works immediately
  - yt-dlp receives an explicit ffmpeg_location so PATH is never consulted

Source: BtbN's autobuild — the canonical Windows static ffmpeg distribution.
  "win64-gpl" variant: single self-contained exe, no companion DLLs.
  GPL license: you must ship LICENSE.txt alongside the binaries (done below).

To pin to a specific build instead of the floating "latest" tag, replace URL
with a dated release like:
  .../releases/download/autobuild-2026-05-07-13-30/ffmpeg-n8.0-latest-win64-gpl-8.0.zip
and bump it manually when you want a newer ffmpeg.
"""
from __future__ import annotations

import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = (
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/"
    "ffmpeg-master-latest-win64-gpl.zip"
)

REPO_ROOT = Path(__file__).resolve().parent.parent
DIST_DIR  = REPO_ROOT / "dist" / "ConductorSBN"
TARGET    = DIST_DIR / "ffmpeg"
CACHE     = REPO_ROOT / ".build-cache"
ZIP_PATH  = CACHE / "ffmpeg-master-latest-win64-gpl.zip"


def download() -> None:
    CACHE.mkdir(exist_ok=True)
    if ZIP_PATH.exists():
        size_mb = ZIP_PATH.stat().st_size / (1024 * 1024)
        print(f"  [cache] using {ZIP_PATH.name}  ({size_mb:.0f} MB)")
        return
    print(f"  Downloading {URL}")
    print("  (this is ~80 MB — first build only; subsequent builds use the cache)")
    urllib.request.urlretrieve(URL, ZIP_PATH)
    size_mb = ZIP_PATH.stat().st_size / (1024 * 1024)
    print(f"  Downloaded {size_mb:.0f} MB → {ZIP_PATH}")


def extract() -> None:
    if (TARGET / "ffmpeg.exe").exists() and (TARGET / "ffprobe.exe").exists():
        print(f"  Already present: {TARGET}")
        return
    TARGET.mkdir(parents=True, exist_ok=True)
    print(f"  Extracting ffmpeg.exe + ffprobe.exe → {TARGET}")
    with zipfile.ZipFile(ZIP_PATH) as z:
        # Zip layout: ffmpeg-master-latest-win64-gpl/bin/{ffmpeg,ffprobe,ffplay}.exe
        # Flatten into TARGET/ — we only need ffmpeg and ffprobe.
        wanted = {"bin/ffmpeg.exe", "bin/ffprobe.exe"}
        for member in z.namelist():
            tail = "/".join(member.split("/")[1:])  # strip top-level dir
            if tail in wanted:
                with z.open(member) as src, (TARGET / Path(tail).name).open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                print(f"    extracted {Path(tail).name}")

    # GPL compliance: ship the license alongside the binaries.
    with zipfile.ZipFile(ZIP_PATH) as z:
        for member in z.namelist():
            if member.endswith("LICENSE.txt"):
                with z.open(member) as src, (TARGET / "LICENSE.txt").open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                print("    extracted LICENSE.txt")
                break


def verify() -> None:
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        p = TARGET / name
        if not p.exists():
            print(f"\n[ERROR] {p} not found after extraction")
            sys.exit(1)
        if p.stat().st_size < 1_000_000:
            print(f"\n[ERROR] {p} is suspiciously small ({p.stat().st_size} bytes) — "
                  "possible corrupt download. Delete .build-cache/ and retry.")
            sys.exit(1)
    size_total = sum((TARGET / n).stat().st_size for n in ("ffmpeg.exe", "ffprobe.exe"))
    print(f"  OK — ffmpeg + ffprobe  ({size_total / 1_000_000:.0f} MB total)")


if __name__ == "__main__":
    download()
    extract()
    verify()
