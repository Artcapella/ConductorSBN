# ConductorSBN — Installer & FFmpeg Summary

## What the app is
ConductorSBN is a Windows desktop app (PyInstaller `.exe`) that downloads YouTube audio and separates it into stems (vocals, drums, bass, etc.) using **yt-dlp + Demucs + PyTorch**. The app ships without heavy ML dependencies bundled — they are installed at runtime by the user clicking "Install All" in the UI.

---

## Build Pipeline

**Full sequence (run once in order on the dev machine):**

1. `python setup_python_env.py` — one-time setup. Downloads the Python 3.11 embeddable package and pip-installs torch, demucs, yt-dlp, librosa, soundfile, static-ffmpeg into `python_env/`. Takes ~30 min due to torch.
2. `build.bat` (or `python build.py`) — runs every time you want a new release:
   - Installs pyinstaller/numpy in the dev venv
   - Cleans `dist/` and `build/`
   - Runs PyInstaller (`conductor.spec`) → `dist/ConductorSBN/`
   - Copies `python_env/` into `dist/ConductorSBN/python_env/`
   - Runs `installer/fetch_ffmpeg.py` → downloads ffmpeg/ffprobe from BtbN into `dist/ConductorSBN/ffmpeg/` (cached in `.build-cache/` after first run)
   - Creates `ConductorSBN.zip`
   - Runs Inno Setup (`iscc`) → `installer/Output/ConductorSBN_Setup.exe`

**Distribution:** Ship only `installer/Output/ConductorSBN_Setup.exe`. The zip is for inspection only.

**Build prerequisites (all present on dev machine):**
- `python_env/` — built by `setup_python_env.py`
- `installer/redist/VC_redist.x64.exe` — from Microsoft
- Inno Setup 6 at `C:\Program Files (x86)\Inno Setup 6\ISCC.exe`

All build steps are hard failures — no soft-skips. If any prerequisite is missing the build errors immediately.

---

## PyInstaller spec (`conductor.spec`)

- Produces a **one-folder** layout: `dist/ConductorSBN/ConductorSBN.exe` + `dist/ConductorSBN/_internal/`
- Explicitly **excludes** from the bundle: `torch`, `torchaudio`, `demucs`, `librosa`, `soundfile`, `yt_dlp`, `static_ffmpeg` — too large or handled at runtime
- Bundles a **portable Python** at `dist/ConductorSBN/python_env/python.exe` — used to run Demucs as a subprocess (torch DLLs cannot load in-process inside a frozen exe on Windows)

## Inno Setup (`installer/conductor_installer.iss`)

- Installs to `%ProgramFiles%\ConductorSBN\`
- Copies: `ConductorSBN.exe`, `_internal/`, `python_env/`, **`ffmpeg/`** (new), `packages/`
- Installs VC++ 2015–2022 redistributable silently
- Requires admin (Program Files write + VC++ install)

---

## Runtime Dependency System

**At startup (`_pyinstaller_hook.py` — runs before any app code):**
1. Sets CWD to `_internal/` (PyInstaller 6+ layout)
2. Registers DLL directories for `_internal/`, `exe_dir`, `vosk/`, `packages/`, `python_env/`
3. Appends `<exe_dir>/packages/` to `sys.path`
4. Appends `~/.conductorsbn/packages/` to `sys.path`

**In-app installer (`core/dependency_manager.py`):**

When user clicks "Install All", pip-installs into `~/.conductorsbn/packages/` using `python_env/python.exe`:
- `yt-dlp`, `soundfile`, `librosa`, `demucs`, `torch`, `static-ffmpeg`

`static-ffmpeg` is now a **fallback only** — new installs with the bundled ffmpeg don't need it.

---

## FFmpeg — Two Separate Requirements

| Need | What's required | Who uses it |
|---|---|---|
| Audio download/conversion | ffmpeg **CLI binary** | `yt-dlp` (FFmpegExtractAudio postprocessor) |
| Stem saving | ffmpeg **shared-library DLLs** | `torchaudio >= 2.9` via `torchcodec` |

**Stem saving is solved separately** by patching `torchaudio.save` to use `soundfile` instead (soundfile ships its own `libsndfile`, no external DLLs needed). This patch runs three ways:
1. In-process in dev mode (`_patch_torchaudio_save()` in `yt_to_stems.py`)
2. Via an inline script prepended to the demucs subprocess command
3. Via `sitecustomize.py` written to `~/.conductorsbn/packages/`

The rest of this document covers the **CLI binary** requirement only.

---

## FFmpeg CLI — Previous Bugs (Fixed)

### Bug 1 — `has_ffmpeg()` lied

Old implementation:
```python
def has_ffmpeg():
    return has_system_ffmpeg() or is_importable("static_ffmpeg")
```

`is_importable("static_ffmpeg")` only checks that the package can be imported — not that the binary can actually be executed. So `has_ffmpeg()` returned `True` even when antivirus had quarantined `ffmpeg.exe` in AppData, causing yt-dlp to fail silently while the UI showed "all good."

### Bug 2 — yt-dlp consulted PATH

yt-dlp's `FFmpegExtractAudio` postprocessor runs ffmpeg as a subprocess using PATH lookup. Even if `static_ffmpeg.add_paths()` had injected the binary into PATH in the main process, the demucs subprocess sanitizer strips exe-adjacent paths from `PATH` to prevent DLL conflicts — potentially removing ffmpeg's directory in the process.

### Bug 3 — AppData binaries blocked by antivirus

`static-ffmpeg` places its `ffmpeg.exe` in `~/.conductorsbn/packages/static_ffmpeg/bin/win32/` (AppData). Antivirus frequently blocks execution of unsigned executables in AppData. The binary exists on disk, `is_file()` returns True, but every exec attempt fails silently.

---

## FFmpeg CLI — Current Solution

### Primary: ffmpeg bundled in the installer

`installer/fetch_ffmpeg.py` downloads `ffmpeg.exe` and `ffprobe.exe` from BtbN's static Windows builds (GPL, single self-contained binary — no companion DLLs) into `dist/ConductorSBN/ffmpeg/`. The Inno Setup installer copies them to `%ProgramFiles%\ConductorSBN\ffmpeg\`.

**Why this fixes the antivirus problem:** Program Files is a trusted location. Antivirus does not block execution of binaries there.

**Why this fixes the PATH problem:** yt-dlp receives an explicit `ffmpeg_location` directory path and never consults PATH at all.

### `get_bundled_ffmpeg()` (new, `core/dependency_manager.py`)

```python
def get_bundled_ffmpeg() -> tuple[Path, Path] | None:
    exe_dir = Path(sys.executable).parent  # frozen
    # (dev mode: <project_root>/dist/ConductorSBN/)
    ffmpeg  = exe_dir / "ffmpeg" / "ffmpeg.exe"
    ffprobe = exe_dir / "ffmpeg" / "ffprobe.exe"
    return (ffmpeg, ffprobe) if ffmpeg.is_file() and ffprobe.is_file() else None
```

### `has_ffmpeg()` — new 3-tier check

```python
def has_ffmpeg() -> bool:
    if get_bundled_ffmpeg() is not None:   # 1. installer-bundled (Program Files)
        return True
    if has_system_ffmpeg():                 # 2. system ffmpeg on PATH
        return True
    try:                                    # 3. static-ffmpeg fallback
        from static_ffmpeg import run as sf_run
        ffmpeg_path, _ = sf_run.get_platform_executables_or_raise()
        if Path(ffmpeg_path).is_file():
            subprocess.run([ffmpeg_path, "-version"],
                           capture_output=True, timeout=5, check=True)
            return True
    except Exception:
        pass
    return False
```

Tier 3 runs `ffmpeg -version` before returning True — this catches the antivirus-quarantine case where the file exists but can't execute.

### `download_audio()` — explicit `ffmpeg_location`

```python
bundled = get_bundled_ffmpeg()
if bundled:
    ydl_opts["ffmpeg_location"] = str(bundled[0].parent)
```

yt-dlp uses this directory directly and never touches PATH.

---

## File Map

| File | Role |
|---|---|
| `core/dependency_manager.py` | `get_bundled_ffmpeg()`, `has_ffmpeg()`, in-app pip installer |
| `core/yt_to_stems.py` | `download_audio()` (ffmpeg_location injection), demucs subprocess |
| `core/python_env.py` | Locates `python_env/python.exe` |
| `_pyinstaller_hook.py` | Startup sys.path / DLL directory setup |
| `conductor.spec` | PyInstaller build config |
| `installer/fetch_ffmpeg.py` | Downloads ffmpeg/ffprobe from BtbN at build time |
| `installer/conductor_installer.iss` | Inno Setup config — bundles ffmpeg/ alongside the exe |
| `installer/build_installer.py` | Invokes iscc; hard-fails if Inno Setup not found |
| `build.py` | Orchestrates the full build sequence |
| `setup_python_env.py` | One-time: builds the portable Python env with torch/demucs |
| `tests/test_dependency_manager.py` | Unit tests for dep detection including `get_bundled_ffmpeg` |
| `tests/test_ffmpeg_path.py` | Scenario tests for all ffmpeg detection paths |
| `tests/test_yt_to_stems.py` | Tests for `ffmpeg_location` injection in `download_audio()` |
