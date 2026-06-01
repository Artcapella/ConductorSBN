# ConductorSBN — Project Manual

## Core Context

- **Product:** Windows desktop app for live music performance. Separates YouTube/local audio into stems (vocals, drums, bass, other) via Demucs, then provides real-time mixing, gesture control, voice FX, and a soundboard.
- **Audience:** Streamers, performers, DMs — offline-first, no cloud dependencies except initial YouTube download.
- **Distribution:** Windows installer (`ConductorSBN_Setup.exe`) + standalone zip. Web UI runs in-browser or inside a PyWebView native window.
- **Key constraint:** Must work in a PyInstaller frozen exe. Demucs/torch are always run in a **separate subprocess** — never imported in-process in the main exe.

---

## Essential Commands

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
| `main.py` | CLI speech-only mode |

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

### Stem Separation Pipeline (`core/yt_to_stems.py`)
1. yt-dlp downloads audio → WAV via FFmpeg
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
- Browser mode (app window focused): `keydown` handler in `app.jsx` still handles Ctrl+key via `window.__conductorHotkey` → fetch
- Fixed: Ctrl+1–9 (stem toggle), Ctrl+Space (panic), Ctrl+arrows (vol/intensity)
- Configurable per-finger hotkeys in gesture config

### Frozen Exe Handling
- `sys.frozen` + `sys._MEIPASS` detection throughout `core/`
- `python_env/` contains a bundled portable Python for subprocess calls (demucs, yt-dlp)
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
- **SSE event format:** `data: <json>\n\n` — consumers in `app.jsx` key off `event.type` values: `mixer`, `gesture_event`, `hotkey`, `voicefx`, `music`.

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
| Build orchestration | `build.py` |
| Installer script | `installer/conductor_installer.iss` |
| Test suite | `tests/` (pytest, ~135 tests) |
