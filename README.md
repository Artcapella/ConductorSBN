# ConductorSBN

**A real-time, gesture-driven audio performance tool for tabletop RPG game masters and live storytellers.**

ConductorSBN puts a full audio control system at your fingertips — literally. Using your webcam, it reads hand gestures via computer vision to mix multi-track music in real time: raise an index finger to fade in the bass, close your fist to cut everything, rotate your hand to sweep the master volume. Alongside gesture control, it offers a speech-reactive soundboard, real-time voice DSP effects, and a multi-track adaptive music mixer — all in a single, compact dark-themed desktop application.

> Built as a personal tool for tabletop RPG sessions. Designed to be used with one hand while GMing with the other.

---

## Highlights

| Capability | Technology |
|---|---|
| Real-time hand gesture recognition | MediaPipe HandLandmarker (ML model, no training required) |
| Per-finger stem mixing | Rule-based landmark geometry classifier |
| Offline speech recognition | Vosk (fully local, no API key) |
| Multi-track audio mixing | sounddevice OutputStream + custom fade engine |
| Global hotkeys (no focus required) | pynput OS-level keyboard listener |
| Real-time voice DSP | pedalboard (Spotify's audio effects library) |
| Persistent theme system | CTK color theme JSON + YAML user config |

---

## Feature Overview

### Hand Gesture Control
Powered by Google's MediaPipe HandLandmarker model with a custom rule-based classifier — no ML training needed, runs fully offline.

- **Open palm** → fade all stems in to their scene-default volumes
- **Fist** → fade all stems out (cut the music)
- **Individual finger raise** → fade in the mapped stem (index → bass, middle → drums, ring → guitar, pinky → other, thumb → piano)
- **Individual finger lower** → fade out the mapped stem
- **Hand rotation** → continuously adjusts master volume (palm-up = louder, palm-down = softer)
- **Push-to-Detect gate**: hold **Left Ctrl** to enable gesture capture — prevents accidental triggers while typing
- Gestures are processed on a background thread; all mixer commands are dispatched to the main thread via `after(0, ...)` for thread safety

### Adaptive Music Mixer
A stem-based mixing engine built from scratch on top of `sounddevice` with sub-25ms audio latency.

- Loads "scene" directories containing separated stem files (bass, drums, guitar, vocals, etc.)
- Per-stem volume sliders with real-time fade (configurable fade duration)
- Master volume and intensity controls
- Optional master effects chain (Reverb via pedalboard, gracefully disabled if unavailable)
- Beat clock with configurable BPM and time signature
- Scene browser with library path configuration
- **Motif stems**: add persistent cross-scene stems that stay loaded regardless of scene changes — right-click to rename with custom display names
- **Character stem**: a single exclusive slot from your motif collection — selecting a new one auto-removes the previous, designed for NPC musical themes
- Stem slot assignments auto-populate from stem filename keywords (bass/drum/guitar/etc.) with keyword-based fuzzy matching

### Global Hotkeys
Hotkeys fire even when the app is not the focused window — essential for use alongside other tools at the table.

- **Ctrl + key**: toggle (fade in/out) a mapped stem by name, shown directly next to each stem control
- **Bare key presses**: trigger soundboard sounds without needing the app in focus
- Implemented via `pynput`'s OS-level keyboard listener running on a dedicated background thread; all callbacks routed to the main thread

### Soundboard
- Visual grid of up to 26 sound cards, each bound to a keyboard key (A–Z)
- Hotkeys work globally — no need to click the app window first
- Cards flash when triggered (manually or via speech recognition)
- Add/remove bindings through a dialog; all config auto-saved to YAML

### Speech-Reactive Sound Triggers
- Offline keyword detection via [Vosk](https://alphacephei.com/vosk/) — no internet, no API key
- Speaks a keyword → matching sound effect fires instantly
- Configurable keyword-to-sound mappings with per-sound volume
- Built-in de-duplicate guard prevents the same sound retriggering mid-phrase
- Toggle listening on/off independently of the soundboard

### Real-Time Voice Effects
Live microphone DSP processing via [pedalboard](https://github.com/spotify/pedalboard) (Spotify's open-source audio library), with graceful fallback to NumPy-based processing if unavailable.

- **TUNNEL** — tight, echoey reverb
- **CATHEDRAL** — large hall reverb with long tail
- **CHOIR** — layered chorus effect
- **DEMON** — pitch shift down with distortion
- **WHISPER** — low-pass filtered, intimate tone
- **UNDERWATER** — heavy low-pass with chorus
- Full-duplex sounddevice stream; latency-optimized for real-time use

### Visual Theme System
9 built-in themes plus a live theme editor for custom palettes.

- **Steel Blue · Dark / Light** (default)
- **Forest · Dark / Light**
- **Crimson · Dark**
- **Amethyst · Dark**
- **Sunset · Dark**
- **Monochrome · Dark / Light**
- Custom themes: pick accent, hover, success, and danger colors via color picker; saved to `config/themes/user_themes.yaml`
- Theme preference persists across sessions
- Theme must be applied before widgets are created; enforced in `main()` before `ConductorApp` instantiation

### Keyword Editor
- Browse, search, add, and remove all keyword-to-sound mappings
- Assign sounds via file browser with live preview
- Per-sound volume control
- All changes auto-save to `config/sound_config.yaml`

---

## Architecture

```
ConductorSBN/
├── web_main.py                      # Browser UI (primary)
├── desktop_main.py                  # Same UI in a native window
├── gui_main.py                      # Classic CustomTkinter GUI
├── setup.ps1                        # Sets up a fresh clone
├── gui_web/                         # Flask backend + React frontend
├── core/
│   ├── gesture_detector.py          # MediaPipe HandLandmarker + gesture classifier
│   │                                # + StemHotkeyManager (pynput global listener)
│   │                                # + PushToDetectManager
│   ├── music_controller.py          # Background music playback with fade
│   ├── voice_effects.py             # Real-time DSP via pedalboard / numpy
│   ├── sound_manager.py             # Threaded sound effect playback
│   └── yt_to_stems.py               # YouTube download + Demucs stem separation
├── adaptive_mixer/
│   ├── mixer.py                     # sounddevice OutputStream mixing engine
│   ├── stem_player.py               # Per-stem looping audio player with fade
│   ├── scene_manager.py             # Scene directory discovery and loading
│   ├── beat_clock.py                # BPM/time-signature clock
│   ├── gesture_controller.py        # Gesture → mixer command translation
│   └── keyboard_controller.py       # Keyboard → mixer command translation
├── gui/
│   ├── app.py                       # Root window, sidebar, subsystem wiring
│   ├── adaptive_mixer_view.py       # Stem mixer UI (sliders, scenes, motifs)
│   ├── gesture_view.py              # Gesture config, stem↔finger mapping
│   ├── soundboard_view.py           # Sound card grid
│   ├── effects_view.py              # Voice effects presets
│   ├── keyword_view.py              # Keyword editor
│   ├── music_view.py                # Background music library
│   └── theme_manager.py             # Theme system + live editor
├── config/
│   ├── sound_config.yaml            # Keyword → sound mappings
│   ├── soundboard_config.yaml       # Key → sound bindings
│   ├── motif_stems.yaml             # Persisted motif stem assignments
│   ├── mixer_config.yaml            # Music library path
│   └── themes/                      # User theme persistence
├── models/
│   └── hand_landmarker.task         # MediaPipe model (auto-downloaded)
├── assets/music/scenes/             # Stem directories (scene.json + FLAC/WAV stems)
└── sounds/                          # ~70 fantasy-themed sound effects (MP3/WAV)
```

### Key Design Decisions

**Lazy MediaPipe import** — importing mediapipe at module level triggers matplotlib's docstring parser, which hangs on Python 3.13 due to a regex bug. The import is deferred to the background thread's first `start()` call so app startup is instant.

**Dual hotkey system** — both `pynput` (OS-level, works without focus) and tkinter `bind_all` (catches events within the app) handle Ctrl+key combos. Bare-key soundboard triggers use pynput exclusively for the global-focus guarantee.

**Thread safety model** — all gesture and hotkey callbacks run on background threads. Every callback dispatches to the tkinter main thread via `self.after(0, ...)` before touching any UI state or mixer state.

**Stem classification** — the finger gesture classifier separates thumb detection from the other four fingers entirely. The thumb tip naturally floats above the wrist threshold when other fingers are raised, which caused false positives in a unified check. Treating it as a separate detection path (only checked when no other finger is active) eliminated the issue without any threshold tuning.

**CTK theme timing** — CustomTkinter requires `set_default_color_theme()` to be called before any widget is instantiated. `ThemeManager.apply()` is called in `main()` before `ConductorApp()` is constructed.

---

## Prerequisites

- 64-bit Python 3.13 (`winget install --id Python.Python.3.13 --exact`)
- A working webcam (for gesture control)
- A working microphone (for speech recognition and voice effects)
- Windows 10/11 (primary development platform)

---

## Installation

```powershell
git clone https://github.com/Artcapella/ConductorSBN.git
cd ConductorSBN
powershell -ExecutionPolicy Bypass -File setup.ps1
```

This builds both Python environments and checks that every feature is ready. Add
`-SkipStems` to leave out YouTube → Stems, which is the largest download.

**Core dependencies:**
- `customtkinter` — modern GUI framework
- `pygame` — soundboard audio playback
- `flask` — local web UI server
- `soundfile` — loads stem files
- `sounddevice` — low-latency audio I/O for mixer and voice effects
- `vosk` — offline speech recognition
- `mediapipe` — hand landmark detection
- `opencv-python` — webcam capture
- `pynput` — OS-level global keyboard listener
- `PyYAML` — config persistence
- `numpy` — audio buffer math

**Optional (gracefully disabled if missing):**
- `pedalboard` — Spotify's audio DSP library for voice effects and mixer reverb

---

## Running

```powershell
.venv\Scripts\python.exe web_main.py       # browser UI
.venv\Scripts\python.exe desktop_main.py   # same UI in a native window
```

`run.bat` starts the classic GUI (`gui_main.py`).

---

## Quick Start

1. Launch the app — the **Adaptive Mixer** tab opens by default
2. Select a scene from the dropdown and click **Play**
3. Switch to the **Gestures** tab and assign stems to finger slots
4. Hold **Left Ctrl** and raise a finger in front of your webcam to fade a stem
5. Switch to the **Soundboard** tab, press a bound key to fire a sound effect
6. Try the **Voice FX** tab to apply a real-time voice preset to your mic

---

## Configuration

### Scenes — `assets/music/scenes/<scene-name>/`

Each scene is a directory containing:
- `scene.json` — BPM, key, stem metadata, default volumes
- One FLAC or WAV file per stem (e.g., `bass.flac`, `drums.flac`, `vocals.flac`), 44.1 kHz

Stems are auto-assigned to finger slots by matching filename keywords (`bass`, `drum`, `guitar`, `vocal`, etc.).

### Motif Stems — `config/motif_stems.yaml`

Persists cross-scene stems with optional custom display names. Right-click any motif button in the UI to rename it.

### Soundboard — `config/soundboard_config.yaml`

Key → sound mappings managed through the Soundboard tab's "Add Binding" dialog.

### Keyword Mappings — `config/sound_config.yaml`

Over 100 fantasy-themed entries included (fireballs, sword clashes, spells, ambience). Managed through the Keywords tab or edited directly.

---

## Gesture Reference

| Gesture | Action |
|---|---|
| Open palm (all fingers up) | Fade all stems in |
| Closed fist | Fade all stems out |
| Index finger up | Fade in bass stem |
| Middle finger up | Fade in drums stem |
| Ring finger up | Fade in guitar stem |
| Pinky finger up | Fade in other stem |
| Thumb up (alone) | Fade in piano stem |
| Any finger pointed down | Fade out that stem |
| Hand rotate palm-up | Increase master volume |
| Hand rotate palm-down | Decrease master volume |
| Hold Left Ctrl | Enable gesture capture (push-to-detect) |
