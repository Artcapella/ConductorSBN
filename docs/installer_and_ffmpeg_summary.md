# ConductorSBN — Installer & FFmpeg Dependency Summary

## What the app is
ConductorSBN is a Windows desktop app (PyInstaller `.exe`) that downloads YouTube audio and separates it into stems (vocals, drums, bass, etc.) using **yt-dlp + Demucs + PyTorch**. The app ships without heavy ML dependencies bundled — they are installed at runtime by the user.

---

## Build & Packaging

**PyInstaller spec (`conductor.spec`):**
- Produces a **one-folder** layout: `dist/ConductorSBN/ConductorSBN.exe` + `dist/ConductorSBN/_internal/` (PyInstaller internals).
- Explicitly **excludes** from the bundle: `torch`, `torchaudio`, `demucs`, `librosa`, `soundfile`, `yt_dlp`, `static_ffmpeg` — these are too large or handled at runtime.
- Bundles a **portable Python** at `dist/ConductorSBN/python_env/python.exe` — a full Python install used to run Demucs as a subprocess (because torch DLLs can't load in-process inside a frozen exe on Windows).

**Inno Setup (`installer/conductor_installer.iss`):**
- Installs to `%ProgramFiles%\ConductorSBN\`.
- Copies `python_env\` alongside the exe.
- Installs VC++ 2015–2022 redistributable silently.
- Requires admin (for Program Files write + VC++ install).

---

## Runtime Dependency System

**At startup (`_pyinstaller_hook.py` — runs before any app code):**
1. Sets CWD to `_internal/` (PyInstaller 6+ layout).
2. Registers DLL directories (`os.add_dll_directory`) for `_internal/`, `exe_dir`, `vosk/`, `packages/`, `python_env/`.
3. Appends `<exe_dir>/packages/` to `sys.path` — runtime-installed packages land here.
4. Appends `~/.conductorsbn/packages/` to `sys.path` — user-installed via in-app installer.

**In-app installer (`core/dependency_manager.py`):**

When user clicks "Install All":
- Calls `pip install --target ~/.conductorsbn/packages/ --upgrade --no-user --prefer-binary <pkg>` using the **bundled `python_env/python.exe`** (falls back to `find_system_python()` if missing).
- Packages installed: `yt-dlp`, `soundfile`, `librosa`, `demucs`, `torch`, and `static-ffmpeg`.
- After installing `static-ffmpeg`, immediately calls `static_ffmpeg.add_paths()` to register the binary on PATH for the current session.

---

## The FFmpeg Problem

**Two separate FFmpeg requirements exist (often confused):**

| Need | What's required | Who uses it |
|---|---|---|
| Audio download/conversion | ffmpeg **CLI binary** on `PATH` | `yt-dlp` (via `FFmpegExtractAudio` postprocessor) |
| Stem saving | ffmpeg **shared-library DLLs** (`libavcodec.dll`, etc.) | `torchaudio >= 2.9` via `torchcodec` |

**The solution for stem saving:** Patch `torchaudio.save` to use `soundfile` instead (soundfile ships its own `libsndfile`, no external DLLs needed). This patch is applied three ways:
1. In-process in dev mode (`_patch_torchaudio_save()` in `yt_to_stems.py`).
2. Via an inline script prepended to the demucs subprocess command.
3. Via `sitecustomize.py` written to `~/.conductorsbn/packages/` (auto-executed by Python at startup whenever that dir is on `PYTHONPATH`).

**The unsolved problem — ffmpeg CLI not on PATH:**

`has_ffmpeg()` in `dependency_manager.py` returns `True` if either:
- `shutil.which("ffmpeg") is not None` (system ffmpeg on PATH), OR
- `importlib.util.find_spec("static_ffmpeg") is not None` (package is importable)

**The bug:** The second condition only checks that `static_ffmpeg` is *importable*, not that its binary is actually *on PATH*. `static_ffmpeg.add_paths()` must be called to add the binary to `PATH`, but this only happens:
- At app startup in `ensure_static_ffmpeg()` (if `static_ffmpeg` was already installed from a previous session), OR
- During the install flow after `pip install static-ffmpeg` completes.

**Failure scenario:** If `static_ffmpeg` is installed but `add_paths()` hasn't been called yet (e.g., new session, `ensure_static_ffmpeg()` failed silently, or antivirus blocked the binary), then `has_ffmpeg()` returns `True` (because the package is importable), the dep-banner shows "all good", but `yt-dlp` fails to produce a WAV because ffmpeg isn't actually executable on PATH.

**Antivirus issue:** `static_ffmpeg` downloads and places `ffmpeg.exe` inside `~/.conductorsbn/packages/static_ffmpeg/` (or similar AppData path). Antivirus (Avast, Defender) frequently blocks execution of unsigned executables placed in AppData. `ensure_static_ffmpeg()` detects this and prints a warning, but the user sees no WAV output.

**The subprocess environment:** When demucs runs as a subprocess via `python_env/python.exe`, the env is carefully cleaned:
- `PYTHONPATH=""`, `PYTHONHOME=""`, `PYTHONNOUSERSITE=1` — isolate the bundled Python.
- PATH is stripped of the frozen exe's `_MEIPASS` and `exe_dir` to prevent DLL conflicts.
- `SetDllDirectoryW(None)` is called to reset PyInstaller's DLL directory injection.

**Consequence:** Even if `static_ffmpeg.add_paths()` registered ffmpeg on `PATH` in the main process, that modified `PATH` is what gets inherited by the subprocess — but it's then *filtered* to remove exe-adjacent paths. Whether `static_ffmpeg`'s path survives this filter depends on where it placed its binary. If the binary is inside `exe_dir` or `_MEIPASS`, it gets stripped out.

---

## Key Files

| File | Purpose |
|---|---|
| `core/dependency_manager.py` | Dep detection, pip install, `has_ffmpeg()`, `ensure_static_ffmpeg()` |
| `core/yt_to_stems.py` | Download + demucs pipeline, `_separate_stems_subprocess()`, `download_audio()` |
| `core/python_env.py` | Locates `python_env/python.exe` |
| `_pyinstaller_hook.py` | Startup PATH/sys.path setup |
| `conductor.spec` | PyInstaller build config |
| `installer/conductor_installer.iss` | Inno Setup installer config |
