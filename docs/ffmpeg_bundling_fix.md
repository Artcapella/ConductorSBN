# Fixing the FFmpeg-on-PATH Problem in ConductorSBN

## What's actually broken

`has_ffmpeg()` returns `True` when `static_ffmpeg` is merely *importable*, but yt-dlp invokes ffmpeg as a CLI subprocess that searches `PATH` — and `static_ffmpeg`'s binary lives at `<packages>/static_ffmpeg/bin/win32/ffmpeg.exe`, which only ends up on `PATH` if `add_paths()` has actually run *and* survived the subprocess PATH-stripping logic.

Three independent failure modes are layered on top of each other:
1. **Detection bug** — importable ≠ on PATH
2. **PATH-injection bug** — the subprocess sanitizer can strip the binary's directory
3. **Environmental bug** — AV blocks unsigned `.exe` in AppData

---

## Approach 1 — Skip PATH entirely, pass `ffmpeg_location` to yt-dlp

The cleanest single fix for the yt-dlp half of the problem. yt-dlp's Python API takes an explicit `ffmpeg_location` parameter, and if you pass it, yt-dlp does not consult `PATH` at all.

```python
from static_ffmpeg import run as sf_run
ffmpeg_path, ffprobe_path = sf_run.get_or_fetch_platform_executables_else_raise()

ydl_opts = {
    # ... existing opts ...
    "ffmpeg_location": str(Path(ffmpeg_path).parent),  # directory, not file
    "postprocessors": [{"key": "FFmpegExtractAudio", ...}],
}
```

Pass the **directory** containing both `ffmpeg.exe` and `ffprobe.exe`, not the executable itself — passing the file path directly is a known foot-gun (yt-dlp will warn "ffmpeg-location ./ffmpeg.exe does not exist").

**Pros:** No PATH manipulation, no subprocess inheritance issues, deterministic. Works regardless of antivirus PATH visibility. Survives the subprocess env-stripping because yt-dlp passes the path through to its own ffmpeg subprocess.

**Cons:** Only fixes yt-dlp. Doesn't fix the AV-blocking-AppData issue.

---

## Approach 2 — Bundle ffmpeg.exe in the installer, alongside the .exe (Recommended)

Stop treating ffmpeg as a runtime-installed dep and ship it the same way `python_env/` is shipped. This is what almost every successful Windows yt-dlp wrapper does — the yt-dlp install docs explicitly recommend "Place ffmpeg.exe next to yt-dlp.exe in the same folder."

**Build-time:**
1. Download a static ffmpeg build from BtbN's builds (the canonical Windows static ffmpeg source).
2. Drop `ffmpeg.exe` and `ffprobe.exe` into `dist/ConductorSBN/ffmpeg/`.
3. In `conductor_installer.iss`, add a `[Files]` entry to copy that directory to `{app}\ffmpeg\` in Program Files.

**Pros:** Eliminates the AppData/AV class of bugs entirely — Program Files is a trusted location and AV is far less aggressive there. Eliminates the runtime download and all its failure modes (no internet, corporate proxy, GitHub URL changes). Faster first-run UX. Simpler `has_ffmpeg()` logic. Inno Setup is already configured for admin/Program Files install, so this costs nothing extra.

**Cons:** Adds ~80 MB to the installer. ffmpeg must be updated manually on rebuilds (a CI script that fetches the latest BtbN release fixes this). GPL license compliance: bundled ffmpeg builds require LICENSE/source-availability links shipped alongside.

---

## Approach 3 — Fix `has_ffmpeg()` to actually verify executability

Whatever else is done, the current detection logic is wrong and should be fixed regardless. Replace the importable-package check with a real probe:

```python
def has_ffmpeg() -> bool:
    # 1. Check PATH
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return True
    # 2. Check static_ffmpeg's actual binary path
    try:
        from static_ffmpeg import run as sf_run
        ffmpeg, ffprobe = sf_run.get_platform_executables_or_raise()
        if Path(ffmpeg).is_file() and Path(ffprobe).is_file():
            # Verify it actually runs -- catches AV quarantine
            subprocess.run([ffmpeg, "-version"], capture_output=True, timeout=5, check=True)
            return True
    except Exception:
        pass
    return False
```

The `subprocess.run([ffmpeg, "-version"])` step is what catches the antivirus case: if Defender/Avast quarantined the binary, `is_file()` may still return `True` (the file exists on disk) but the exec call will fail with a permission error or `FileNotFoundError`. That's the only way to show the user something useful instead of "all good" followed by silent yt-dlp failure.

---

## Approach 4 — Use `imageio-ffmpeg` instead of `static-ffmpeg`

`imageio-ffmpeg` ships the ffmpeg binary inside the wheel itself (no separate download step from a GitHub release at runtime), exposes `IMAGEIO_FFMPEG_EXE` as an environment variable override, and provides `get_ffmpeg_exe()` which returns the binary path.

The "wheel ships the binary" bit is the meaningful difference: with `static-ffmpeg`, users hit a separate download step on first run that can fail behind corporate proxies, get blocked by AV mid-download, or 404 if the upstream release URL changes. `imageio-ffmpeg`'s wheel is ~60 MB and the binary is already in it the moment `pip install` finishes.

**Pros:** Removes one whole class of runtime failures (the post-pip download). More widely used and battle-tested. `IMAGEIO_FFMPEG_EXE` env var is a clean override mechanism.

**Cons:** Still installs into AppData, so AV concerns persist. If bundling a binary anyway, Approach 2 is strictly better.

---

## Recommended Layered Solution

1. **Approach 2 (bundle ffmpeg in the installer)** as the primary fix — eliminates AV and runtime-download problems in one move.
2. **Approach 1 (`ffmpeg_location` to yt-dlp)** on top — belt-and-suspenders, even if PATH gets weird yt-dlp still works.
3. **Approach 3 (real `has_ffmpeg()` probe)** — lying to users about dependency state is its own bug regardless of how the rest gets resolved.
4. Keep `static-ffmpeg` only as a **fallback** for users who somehow don't have the bundled binary.

The AV/AppData problem is fundamentally not solvable from inside the app — code-signing with an EV certificate is the long-term answer, but moving the binary to Program Files sidesteps the AV trigger almost completely in the meantime.

---

## Implementation

### 1. Build-time fetch script (`installer/fetch_ffmpeg.py`)

Run this after PyInstaller, before `iscc`. Idempotent — re-running won't re-download if binaries are already present.

```python
"""Fetch ffmpeg/ffprobe from BtbN's static Windows builds.

Drops ffmpeg.exe and ffprobe.exe into dist/ConductorSBN/ffmpeg/.
Run this after PyInstaller, before iscc.
"""
from __future__ import annotations

import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

# "latest" is a floating tag BtbN maintains -- always points at the most recent autobuild.
# We use the "gpl" (not "gpl-shared") variant: ffmpeg.exe is a single self-contained binary,
# no extra DLLs to ship. This is the right tradeoff for a desktop app installer.
URL = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"

REPO_ROOT = Path(__file__).resolve().parent.parent
DIST_DIR  = REPO_ROOT / "dist" / "ConductorSBN"
TARGET    = DIST_DIR / "ffmpeg"
CACHE     = REPO_ROOT / ".build-cache"
ZIP_PATH  = CACHE / "ffmpeg-master-latest-win64-gpl.zip"


def download() -> None:
    CACHE.mkdir(exist_ok=True)
    if ZIP_PATH.exists():
        print(f"[fetch_ffmpeg] using cached {ZIP_PATH.name}")
        return
    print(f"[fetch_ffmpeg] downloading {URL}")
    urllib.request.urlretrieve(URL, ZIP_PATH)
    size_mb = ZIP_PATH.stat().st_size / (1024 * 1024)
    print(f"[fetch_ffmpeg] downloaded {size_mb:.1f} MB")


def extract() -> None:
    if (TARGET / "ffmpeg.exe").exists() and (TARGET / "ffprobe.exe").exists():
        print(f"[fetch_ffmpeg] binaries already present in {TARGET}")
        return
    TARGET.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH) as z:
        # The zip extracts to ffmpeg-master-latest-win64-gpl/bin/{ffmpeg,ffprobe,ffplay}.exe
        # Pull just ffmpeg.exe and ffprobe.exe and flatten them into TARGET/.
        wanted = {"bin/ffmpeg.exe", "bin/ffprobe.exe"}
        for member in z.namelist():
            tail = "/".join(member.split("/")[1:])  # strip top-level dir
            if tail in wanted:
                with z.open(member) as src, (TARGET / Path(tail).name).open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                print(f"[fetch_ffmpeg] extracted {Path(tail).name}")
    # Drop the LICENSE.txt -- BtbN builds are GPL, you must ship it
    with zipfile.ZipFile(ZIP_PATH) as z:
        for member in z.namelist():
            if member.endswith("LICENSE.txt"):
                with z.open(member) as src, (TARGET / "LICENSE.txt").open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                break


def verify() -> None:
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        p = TARGET / name
        if not p.exists() or p.stat().st_size < 1_000_000:
            print(f"[fetch_ffmpeg] FAILED: {p} missing or suspiciously small")
            sys.exit(1)
    print(f"[fetch_ffmpeg] ok: ffmpeg + ffprobe in {TARGET}")


if __name__ == "__main__":
    download()
    extract()
    verify()
```

> **Note on the floating `latest` tag:** BtbN's CI overwrites it on every nightly. For reproducibility, pin to a dated autobuild URL like `releases/download/autobuild-2026-05-07-13-30/ffmpeg-n8.0-latest-win64-gpl-8.0.zip` and bump it explicitly. For a hobby project the floating URL is fine.
>
> **License:** `win64-gpl` (static, not `gpl-shared`) is one ~80 MB self-contained `.exe`. GPL means you must redistribute the LICENSE.txt — the script extracts it. Switch to `win64-lgpl` to avoid GPL if needed.

---

### 2. Inno Setup `[Files]` entries

Add to `installer/conductor_installer.iss`:

```ini
[Files]
; --- existing entries stay as-is ---

; FFmpeg + FFprobe, bundled at build time by installer/fetch_ffmpeg.py.
; Shipped to {app}\ffmpeg\ in Program Files -- avoids AppData/antivirus issues.
Source: "..\dist\ConductorSBN\ffmpeg\ffmpeg.exe";  DestDir: "{app}\ffmpeg"; Flags: ignoreversion
Source: "..\dist\ConductorSBN\ffmpeg\ffprobe.exe"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion
Source: "..\dist\ConductorSBN\ffmpeg\LICENSE.txt"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion
```

Do **not** add it to the system `PATH` from the installer — modifying global PATH creates uninstall headaches and pollutes the user's environment for every other app on the machine. The app finds its own ffmpeg at runtime instead.

---

### 3. Runtime detection changes (`core/dependency_manager.py`)

```python
def get_bundled_ffmpeg() -> tuple[Path, Path] | None:
    """Return (ffmpeg_path, ffprobe_path) if installer-bundled binaries exist."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).parent
    else:
        # Dev mode -- look in dist/
        exe_dir = Path(__file__).resolve().parent.parent / "dist" / "ConductorSBN"

    ffmpeg  = exe_dir / "ffmpeg" / "ffmpeg.exe"
    ffprobe = exe_dir / "ffmpeg" / "ffprobe.exe"
    if ffmpeg.is_file() and ffprobe.is_file():
        return ffmpeg, ffprobe
    return None


def has_ffmpeg() -> bool:
    # 1. Bundled ffmpeg next to the exe (preferred -- installer puts it here)
    if get_bundled_ffmpeg() is not None:
        return True
    # 2. System ffmpeg on PATH
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return True
    # 3. static_ffmpeg fallback (legacy -- new installs shouldn't need this)
    try:
        from static_ffmpeg import run as sf_run
        ffmpeg, ffprobe = sf_run.get_platform_executables_or_raise()
        if Path(ffmpeg).is_file() and Path(ffprobe).is_file():
            subprocess.run([ffmpeg, "-version"], capture_output=True, timeout=5, check=True)
            return True
    except Exception:
        pass
    return False
```

In the yt-dlp call site, pass `ffmpeg_location` explicitly so PATH never enters the picture:

```python
bundled = get_bundled_ffmpeg()
if bundled:
    ydl_opts["ffmpeg_location"] = str(bundled[0].parent)  # directory
```

---

### 4. CI snippet (GitHub Actions)

```yaml
name: build-installer

on:
  push:
    tags: ['v*']
  workflow_dispatch:

jobs:
  build:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install Python build deps
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
          pip install pyinstaller

      # Cache the ffmpeg zip -- it's ~80 MB and the "latest" URL changes daily.
      # Invalidate by editing fetch_ffmpeg.py (e.g., bump a comment).
      - name: Cache ffmpeg download
        uses: actions/cache@v4
        with:
          path: .build-cache
          key: ffmpeg-btbn-latest-${{ hashFiles('installer/fetch_ffmpeg.py') }}

      - name: Build .exe with PyInstaller
        run: pyinstaller conductor.spec --noconfirm

      - name: Fetch and bundle ffmpeg
        run: python installer/fetch_ffmpeg.py

      - name: Install Inno Setup
        run: choco install innosetup --no-progress -y

      - name: Compile installer
        run: iscc installer\conductor_installer.iss

      - name: Upload installer artifact
        uses: actions/upload-artifact@v4
        with:
          name: ConductorSBN-installer
          path: installer\Output\*.exe
```

---

## What You Can Drop Afterward

Once this is shipping:

- `static-ffmpeg` can move from "required" to "fallback only" in `dependency_manager.py`, or be removed entirely if dev-mode-without-build isn't needed.
- The `ensure_static_ffmpeg()` startup hook can be deleted.
- All `static_ffmpeg.add_paths()` calls disappear.
- The whole AppData/antivirus failure mode stops being a thing users hit.

The **torchaudio → soundfile patch** (the *other* ffmpeg problem) is unrelated and stays as-is — bundling the CLI binary doesn't provide the shared-library DLLs that torchcodec wants, and the soundfile patch is the correct fix for that regardless.
