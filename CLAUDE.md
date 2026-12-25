# ConductorSBN — Project Manual

## Core Context

- **Product:** Windows desktop app for live music performance. Separates YouTube/local audio into stems (vocals, drums, bass, other) via Demucs, then provides real-time mixing, gesture control, voice FX, and a soundboard.
- **Audience:** Streamers, performers, DMs — offline-first, no cloud dependencies except initial YouTube download.
- **Distribution:** Windows installer (`ConductorSBN_Setup.exe`) + standalone zip. Web UI runs in-browser or inside a PyWebView native window.
- **Key constraint:** Must work in a PyInstaller frozen exe. Demucs/torch are always run in a **separate subprocess** — never imported in-process in the main exe.

---

## Setting Up on a New PC

Everything the app needs is in git except two Python environments, which `setup.ps1` builds (internet required, several GB of disk).

1. Prerequisites: Windows 10/11 x64, Git, and 64-bit Python 3.13 (`winget install --id Python.Python.3.13 --exact`, then open a new terminal).
2. If the folder came from a USB stick, copy it to the internal drive first; do not run it from the stick.
3. From the project root: `powershell -ExecutionPolicy Bypass -File setup.ps1`
   (`-SkipStems` leaves out YouTube → Stems, the largest download). It is safe to rerun.
4. `setup.ps1` ends with `tools/check_setup.py`, which lists each feature as OK or MISSING with the fix. Rerun it any time.
5. Run `.venv\Scripts\python.exe -m pytest`, then `.venv\Scripts\python.exe web_main.py`.

| Not in git | Where it comes from |
|---|---|
| `.venv/` | `setup.ps1`, from `requirements-lock.txt`. Not movable between PCs — always rebuild |
| `python_env/` | `setup.ps1` → `setup_python_env.py` |
| Demucs models | Downloaded on the first stem separation |
| `libs/` (Opus DLL, optional) | `python setup_discord.py`, only for Discord voice |
| `dist/`, `installer/Output/` | `python build.py --desktop`. The installer also needs Inno Setup 6 (`winget install --id JRSoftware.InnoSetup --exact`) |
| `~/ConductorSBN/` | User data written by the *installed* app; copy by hand if wanted |

---

## Essential Commands

Use the project environment: `.venv\Scripts\python.exe` in place of `python`.

```bash
# Run web UI (primary mode)
python web_main.py

# Run tests
pytest

# Full Windows build (desktop + web + installer)
python build.py

# Web-only build
python build.py --web-only

# Desktop-only build
python build.py --desktop-only

# Skip zip/installer (faster iteration)
python build.py --web --no-zip --no-installer

# Compile installer separately (requires Inno Setup 6 installed)
python installer/build_installer.py
```

No lint step is configured. No type-checking step is configured.

---

## Architecture

### Entry Points
| File | Purpose |
|---|---|
| `web_main.py` | Launches Flask server on port 7842+, opens browser |
| `gui_main.py` | CustomTkinter desktop GUI |
| `desktop_main.py` | PyWebView wrapper around the web UI |

### Web Stack
- **Backend:** Flask (`gui_web/server.py`, ~1900 lines) — REST + SSE
- **Frontend:** React via Babel CDN (no build step, raw JSX in `gui_web/static/`)
- **Real-time:** Single SSE stream at `/api/events`, 10 Hz polling from `_EventBus._sampler()` thread
- **No WebSocket** — SSE is intentional; Flask threading mode handles it

### Backend Singletons (`gui_web/backend.py`)
All backends are lazy singletons — initialized on first use, silently unavailable if deps are missing:
- `MixerBackend` → `adaptive_mixer/mixer.py` (sounddevice OutputStream)
- `SoundBackend` → pygame soundboard
- `VoiceFXBackend` → pedalboard DSP
- `GestureBackend` → MediaPipe HandLandmarker + OpenCV MJPEG
- `MusicBackend` → pygame background music
- `HotkeyBackend` → pynput OS-level Ctrl+key listener (background thread)
- `SpeechBackend` → offline Vosk keyword recognition on the default mic; triggers soundboard sounds in Python and publishes `speech` / `speech_state` SSE events (the UI must not re-trigger). Required for the native window — WebView2 exposes the Web Speech API but it never hears anything, so `soundboard.jsx` only falls back to Web Speech in a regular browser

### Stem Separation Pipeline (`core/yt_to_stems.py`)
1. yt-dlp downloads audio → WAV via FFmpeg. YouTube requires a JS runtime + challenge solver, otherwise media requests fail with **HTTP 403**: `python_env` ships `yt-dlp[default]` (includes `yt-dlp-ejs`) and `deno`, and `_js_runtime_opts()` passes deno's path explicitly (it is not on PATH)
2. Demucs runs in a **separate subprocess** (avoids torch DLL conflicts in frozen exe)
3. `torchaudio.save` is monkey-patched → `soundfile` in that subprocess to avoid torchcodec/FFmpeg DLL issues
4. Progress streamed line-by-line from stdout to SSE subscribers
5. Output: `~/ConductorSBN/stems_output/<name>/` with one WAV per stem + optional `scene.json`

### Gesture Detection
- MediaPipe HandLandmarker (offline, no ML training)
- Rule-based finger classifier — no neural net
- Push-to-detect gate (Ctrl key hold) prevents accidental triggers
- Lazy-imported to avoid matplotlib startup hang on Python 3.13

### Hotkey System
- pynput runs on background thread with a **global** listener — captures keys even when another window has focus
- `HotkeyBackend._dispatch` always calls the mixer directly in Python; SSE `hotkey` event is published after as a notification only
- React must **not** re-execute the action from the SSE `hotkey` event — the 10 Hz `mixer` state SSE updates the UI
- The pynput listener starts unconditionally when `gui_web/server.py` loads (both `web_main.py` and `desktop_main.py` import it), so it's active in browser mode too — `app.jsx`'s and `gesture.jsx`'s `keydown` handlers must NOT re-dispatch these hotkeys (only `e.preventDefault()` to block reserved browser shortcuts); doing so double-fires every toggle
- Fixed: Ctrl+1–9 (stem toggle), Ctrl+Space (panic), Ctrl+arrows (vol/intensity)
- Configurable per-finger hotkeys in gesture config

### Frozen Exe Handling
- `sys.frozen` + `sys._MEIPASS` detection throughout `core/`
- `python_env/` contains a bundled portable Python for subprocess calls (demucs, yt-dlp)
- Installed layout: `ConductorSBNDesktop.exe` lives in `{app}\web\` while `python_env\`, `ffmpeg\`, `core\` are in `{app}\` — resolve runtime files via `core.python_env.app_base_dirs()` (exe dir, then parent), never `dirname(sys.executable)` alone
- YT→Stems dependency status must be probed in the stems interpreter (`dependency_manager.probe_python`), not with in-process `is_importable` — the frozen exe never contains yt-dlp/demucs/torch
- Never add `matplotlib` to PyInstaller `excludes` — `import mediapipe` (0.10.3x) imports it, and the failure is swallowed, so gestures silently report "not available" in the frozen app
- `yt_to_stems.check_dependencies()` must accept the installer-bundled `{app}\ffmpeg\` (a fresh PC has no ffmpeg on PATH)
- Verify a build before shipping by staging the installed layout (`{app}\web\` + `python_env`, `ffmpeg`, `core`, `models`, `vosk-model-…` in `{app}\`) and running the frozen exe with a blank `USERPROFILE` and minimal `PATH`
- `{app}` is under Program Files (read-only at runtime). Writable state goes to `~/ConductorSBN/` (config, downloaded assets, stems); runtime yt-dlp updates go to the `~/.conductorsbn/ytdlp/` overlay, which `yt_to_stems.py` prepends to `sys.path`
- PyInstaller specs: `conductor.spec`, `conductor_web.spec`, `conductor_desktop.spec`
- `core/python_env.py` resolves the correct `python.exe` at runtime

---

## Config & Data Paths

| Path | Contents |
|---|---|
| `config/sound_config.yaml` | Keyword → sound mappings |
| `config/soundboard_config.yaml` | Key → sound bindings |
| `config/motif_stems.yaml` | Persisted cross-scene motifs |
| `config/themes/` | User theme persistence |
| `assets/music/scenes/` | Stem scene directories (loaded by mixer) |
| `assets/leitmotifs/` | Persistent cross-scene stems |
| `sounds/` | ~70 fantasy-themed MP3/WAV effects |
| `models/` | MediaPipe `hand_landmarker.task` |
| `~/ConductorSBN/stems_output/` | Demucs output (user data, not in repo) |

---

## Rules & Constraints

- **Never import torch/demucs in the main process.** Always use subprocess via `python_env/python.exe`.
- **Never add a frontend build step.** React is loaded via Babel CDN; JSX files are served directly. Do not introduce webpack/vite/npm.
- **Flask runs with `threaded=True`** — SSE connections are long-lived; do not block the request thread.
- **All backend init is lazy.** Do not eagerly import heavy dependencies (mediapipe, sounddevice, pedalboard) at module level in `backend.py`.
- **Audio mixing uses sounddevice OutputStream callback** (`adaptive_mixer/mixer.py`) — keep callback code allocation-free and non-blocking.
- **Config files are YAML**, persisted in `config/`. Do not introduce a database.
- **Windows-primary.** Path handling must use `pathlib.Path` or `os.path`; no hardcoded forward slashes.
- **Installer target:** Inno Setup 6 at `C:\Program Files (x86)\Inno Setup 6\ISCC.exe`. Do not change the default path without updating `installer/build_installer.py`.
- **VC++ redistributable** (`installer/redist/VC_redist.x64.exe`) must exist before building installer (skipped with `--dev`).
- **Demucs models** are downloaded to HuggingFace cache (`~/.cache/huggingface/`), not the repo. Do not bundle them.
- **`python_env/`** is a built artifact — do not edit it directly; regenerate via `setup_python_env.py`.
- **SSE event format:** `data: <json>\n\n` — consumers key off `event.type` values: `mixer`, `gesture`, `gesture_event`, `hotkey`, `voicefx`, `music`, `discord`, `speech`, `speech_state`.
- **Stem sync:** scene stems never own a playback cursor — `AdaptiveMixer._position` is the single transport and each stem is read via `StemPlayer.mix_into(out, frame)`. Muted stems must keep time (no "skip read while silent" shortcuts that freeze position); the scene loops at the longest stem. `read_chunk()`'s own cursor is only for independent cross-scene overlays.
- **Scenes in git are FLAC, not WAV.** Demucs writes WAV; before committing a new scene run `python tools/prepare_stems.py compress assets/music/scenes` (lossless, verified, updates `scene.json`). GitHub rejects files over 100 MB. Code that lists stems must accept both extensions.
- **No absolute paths in `config/`.** It is shared between PCs through git. Save paths with `core.portable_paths.to_portable()` and read them back with `from_portable()`.
- **Stem order:** `mixer` state includes `order` (= `AdaptiveMixer.get_stem_names()`, which Ctrl+1–9 index into). The mixer UI must render strips in exactly that order — `STEM_DEFS` only supplies styling.

---

## Key File Locations

| Concern | File |
|---|---|
| All Flask routes | `gui_web/server.py` |
| All backend singletons | `gui_web/backend.py` |
| React app + theme engine | `gui_web/static/app.jsx` |
| Stem mixer engine | `adaptive_mixer/mixer.py` |
| YT download + Demucs | `core/yt_to_stems.py` |
| Gesture detection | `core/gesture_detector.py` |
| Voice DSP effects | `core/voice_effects.py` |
| Global hotkey listener | `gui_web/backend.py` → `HotkeyBackend` |
| New-PC setup / health check | `setup.ps1` / `tools/check_setup.py` |
| Design assumptions, specs | `docs/` (start with `docs/ASSUMPTIONS.md`) |
| Build orchestration | `build.py` |
| Installer script | `installer/conductor_installer.iss` |
| Test suite | `tests/` (pytest, ~183 tests) |
