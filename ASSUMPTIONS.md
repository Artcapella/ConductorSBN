# ConductorSBN — Design Assumptions

This document captures the load-bearing assumptions baked into the architecture.
Violating any of these without updating the surrounding code will likely cause silent
failures, build breaks, or runtime crashes.

---

## Platform

**Windows is the only target.**
Path separators, DLL loading, `ctypes.windll`, PyInstaller frozen-exe detection,
and the Inno Setup installer are all Windows-specific. There is no Linux/macOS
compatibility layer and no CI for those platforms. Do not add cross-platform
abstractions unless you intend to maintain them.

**The installed layout differs from the source layout.**
`server.py` and `backend.py` both branch on `sys.frozen` to resolve paths.
In dev mode, `ROOT` is the project directory. In the frozen exe, `ROOT` is the
directory containing the `.exe` (e.g. `{app}\web\`), and shared assets like
`core\` and `assets\` are one level up. Any code that resolves file paths must
use the `ROOT` / `DATA_DIR` / `CORE_DIR` constants from `server.py`, or mirror
the same `sys.frozen` detection — never use `__file__`-relative paths without
accounting for the frozen layout.

**User-writable data goes to `~/ConductorSBN/`, never next to the exe.**
Writing into `Program Files` is blocked by Windows UAC. All runtime output
(stems, downloads) goes under `DATA_DIR = Path.home() / "ConductorSBN"`.

---

## Process Architecture

**Torch and Demucs are never imported in the main process.**
Importing torch in a PyInstaller-frozen exe causes DLL version conflicts between
PyInstaller's bundled runtime and torch's own native libs. Demucs separation
always runs in a separate subprocess via `python_env/python.exe`
(see `core/yt_to_stems.py` and `core/python_env.py`). The main process only
reads stdout from that subprocess line-by-line.

**`python_env/` is a bundled portable Python, not a venv.**
It is a pre-built artifact containing demucs, torch, torchaudio, yt-dlp, and
soundfile. It is resolved by `core/python_env.py` at runtime. Do not import
from it directly; do not add packages to it by hand — regenerate it via
`setup_python_env.py`. In dev mode without `python_env/` present,
`get_bundled_python()` falls back to `sys.executable`.

**`torchaudio.save` is monkey-patched to `soundfile` inside the subprocess.**
Torchaudio's default save backend requires torchcodec, which pulls in FFmpeg
DLLs that conflict in the frozen env. The subprocess script patches this at
startup before importing demucs. Do not remove or work around this patch.

---

## Web Stack

**No frontend build step — ever.**
React is loaded via Babel CDN. JSX files are served directly as static files by
Flask and transpiled in-browser. Do not introduce webpack, Vite, npm, or any
compile step. The deployment artifact is the raw `.jsx` source.

**SSE, not WebSockets.**
Real-time updates flow over a single Server-Sent Events stream at `/api/events`.
Flask runs with `threaded=True`; SSE connections are long-lived request threads.
Do not add WebSocket support — the SSE design is intentional and ties into the
`_EventBus` publish/subscribe model in `server.py`.

**The SSE event envelope is `data: <json>\n\n`.**
Frontend consumers in `app.jsx` key off `event.type`. The defined types are:
`mixer`, `gesture_event`, `hotkey`, `voicefx`, `music`. Adding a new event type
requires updating both the `_EventBus.publish()` call site and the SSE handler
in the React component.

**The SSE bus samples state at 10 Hz.**
`_EventBus._sampler()` fires every 100 ms. Consumers should not assume
sub-100 ms update latency. If a feature requires tighter timing than this,
it must use a direct Python API call rather than waiting for an SSE event.

**Static file caching is disabled globally.**
`app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0` — this is intentional for
development iteration. If you ever need production caching, make it conditional
on a flag rather than removing the line unconditionally.

---

## Audio Engine

**The sounddevice callback runs in a C-level real-time thread.**
`AdaptiveMixer._audio_callback()` in `adaptive_mixer/mixer.py` must never:
allocate Python objects, acquire a non-trivial lock, do file I/O, call `print`,
or block. Violations will cause audio dropouts. The block size is 1024 frames
at 44100 Hz (~23 ms latency). Do not increase it for "safety" — that raises
audible latency.

**Audio format is fixed: 44100 Hz, stereo, float32.**
Stem WAV files written by the Demucs subprocess are expected to match this
format. The `StemPlayer` does not resample. If you add a source with a different
sample rate or channel count, you must resample before loading.

---

## Backend Singletons

**All backends are lazy and degrade silently when deps are missing.**
`MixerBackend`, `SoundBackend`, `VoiceFXBackend`, `GestureBackend`,
`MusicBackend`, and `HotkeyBackend` in `backend.py` check whether their
required packages are importable before initialising. If a package is absent,
`get()` returns `None`. Flask routes check for `None` and return HTTP 503
rather than crashing. Do not eagerly import heavy deps (mediapipe, sounddevice,
pedalboard) at module level in `backend.py`.

**Singletons are never torn down and recreated during a session.**
Once `_avail` is set (True or False), it is not re-evaluated. If a dependency
becomes available after startup, it will not be picked up until the server
restarts. This is intentional — reinitialising audio devices mid-session
causes glitches.

---

## Config & Storage

**All config is YAML, stored in `config/`.**
There is no database. Persistence is a synchronous YAML write via PyYAML.
Do not introduce SQLite, JSON-only config, or a settings service. The YAML
files are human-readable and version-controlled as defaults.

**Config writes are not atomic.**
`SoundBackend.save_sound_config()` writes the full file with `yaml.dump`.
If the process is killed mid-write the file may be corrupt. For now this is
accepted. Do not add locking unless you have a concrete corruption incident to
fix.

**Demucs models are never bundled.**
They download to `~/.cache/huggingface/hub/` on first use. The `_model_cached()`
helper in `server.py` checks for their presence to display a status indicator.
Do not add model files to the repo or the installer.

---

## Entry Points & Build Targets

**There are three distinct executables, built from three PyInstaller specs.**

| Spec | exe | Entry point | Notes |
|---|---|---|---|
| `conductor.spec` | `ConductorSBN.exe` | `gui_main.py` → `gui/app.py` | CustomTkinter + Vosk |
| `conductor_web.spec` | `ConductorSBNWeb.exe` | `web_main.py` | Browser-only web UI |
| `conductor_desktop.spec` | `ConductorSBNDesktop.exe` | `desktop_main.py` | PyWebView native window |

All three are active and maintained. `build.py` builds the CustomTkinter exe by
default; use `--web` / `--desktop` flags to include the others. Do not assume
that code reachable from one entry point is reachable from all three.

**Hotkey actions are handled entirely in the Python backend.**
`HotkeyBackend._dispatch` always calls `MixerKeyboardController.handle_ctrl_key`
(or the appropriate mixer method) directly, regardless of window focus. An SSE
`hotkey` event is still published afterwards as a notification, but the React UI
must NOT re-execute the action from that event — the 10 Hz `mixer` state SSE
updates the UI. In browser mode (app focused), the `keydown` handler in `app.jsx`
still routes Ctrl+key presses through `window.__conductorHotkey` → fetch, which
works because browser focus is guaranteed.

---

## Gesture Detection

**Gesture detection is offline and rule-based.**
MediaPipe HandLandmarker runs locally with no network calls. The finger
classifier is a hand-coded ruleset in `core/gesture_detector.py`, not a neural
net. Do not add a model download or training step.

**The push-to-detect gate is intentional, not a bug.**
Gestures only fire while the user holds Ctrl. This prevents accidental triggers
during normal typing. The gate is implemented by `PushToDetectManager` and
defaults to enabled. Do not remove it without adding an equivalent false-positive
guard.

**Speech recognition in the web UI uses the browser Web Speech API.**
This is the browser's built-in API, not Vosk. It requires a network connection
in most browsers (Chrome sends audio to Google for recognition). The CustomTkinter
GUI uses Vosk locally via `gui/soundboard_view.py`. These are two separate
recognition pipelines with different latency and accuracy characteristics.
