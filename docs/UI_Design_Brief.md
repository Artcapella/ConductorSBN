# ConductorSBN — UI Design Brief

**For:** Claude Design Team  
**Purpose:** Visual overhaul of the application UI  
**Date:** 2026-05-07  
**Core constraint:** The UI must never block, delay, or compete with real-time audio/gesture updates. Speed and responsiveness are non-negotiable requirements, not quality-of-life improvements.

---

## 1. What Is This App?

**ConductorSBN** is a real-time audio performance tool for tabletop RPG game masters. It lets a GM control music, sound effects, and voice processing using hand gestures over a webcam, hotkeys, and speech recognition — all without breaking immersion at the table. The core value proposition is one-hand operation: the GM's other hand stays free for dice, books, and dramatics.

**Target User:** Tabletop RPG game masters who want cinematic, dynamic audio at the table without constantly alt-tabbing to a DAW or media player.

---

## 2. Current UI Stack

| Concern | Technology |
|---|---|
| UI Framework | **CustomTkinter** (a modern-themed wrapper around Python's Tkinter) |
| Styling | CustomTkinter's built-in theme system (JSON color tokens) + a custom YAML theme registry |
| Layout | Tkinter grid/pack geometry managers |
| Custom Widgets | A single `TexturedFrame` widget; otherwise all stock CTk widgets |

**What this means visually:** The app looks like a well-styled desktop app — dark backgrounds, rounded corners, slider widgets — but it is fundamentally limited by Tkinter's rendering capabilities. No GPU acceleration, no CSS-like styling, no smooth animation, no vector icons, and no responsive/fluid layouts. Everything is pixel-positioned or proportionally weighted in a grid.

---

## 3. Migration Feasibility

**The backend is 100% Python** and relies on Python-native libraries (sounddevice, MediaPipe, pedalboard, pynput, Vosk, pygame). The backend cannot be rewritten in another language without significant effort.

**However, the UI can be decoupled.** The following approaches are realistic:

### Option A — Different Python UI Framework (Low effort, same language)
Replace CustomTkinter with a richer Python GUI library. Best candidates:

- **PyQt6 / PySide6** — Full Qt framework. GPU-accelerated rendering, QSS stylesheets (similar to CSS), rich widget library, proper animation APIs, SVG icons, dockable panels. Largest delta from current code but the best native-desktop result. **Recommended if staying in Python.**
- **Dear PyGui** — Immediate-mode GPU-rendered UI. Excellent for real-time data like audio meters and waveforms. Less conventional for form-based UIs. Good for the mixer view specifically.
- **Kivy** — Touch-oriented, mobile-style. Would feel out of place for a desktop tool.

### Option B — Web Frontend + Python Backend (Medium effort, cross-language UI)
Wrap the Python backend in a local HTTP/WebSocket server and build the UI in HTML/CSS/JS (via **Electron** or **Tauri**). The design team gets full CSS flexibility. This is the path if the goal is a truly premium visual experience.

- **Electron** (Node.js + Chromium): Proven for this pattern (Slack, VS Code, Discord). Easy to theme. Heavy (ships Chromium). **Best design flexibility.**
- **Tauri** (Rust + WebView): Lighter than Electron. Rust backend could wrap the Python process. More complex integration.
- **Flask/FastAPI + browser**: Python serves a localhost web app. GM opens it in a browser. Simple but feels less "app-like."

### Option C — Full Rewrite (High effort, not recommended)
Rewriting the audio/gesture/speech backend in another language (C#, Rust, Go) would require porting or finding equivalents for MediaPipe, pedalboard, Vosk, sounddevice, and pygame. Not recommended given the maturity of the current backend.

**Chosen path: Option B — Electron + FastAPI/WebSocket.**
Python's `gui/app.py` becomes a FastAPI server; Electron is the shell; React (with Jotai for state) renders the UI. This is the only option that satisfies the real-time performance constraint: it keeps all audio/CV processing in Python, provides a GPU-composited rendering surface in Chromium, and gives the design team full CSS flexibility. See Section 3.5 for the full performance architecture that governs how this stack is used.

The `core/` directory is entirely preserved — no Python backend code changes. Only `gui/` is replaced.

---

## 3.5 — Performance Architecture

**The fundamental rule:** React owns structure and slow-changing state. Buffers + `requestAnimationFrame` own anything that updates faster than ~4Hz. The WebSocket handler map is the bridge between them, and it never calls `setState`.

This is not a preference — it is a hard constraint. Any component that violates it will cause dropped frames during gesture-controlled stem animation, meter updates, or beat clock ticks, which is unacceptable during a live session.

---

### 3.5.1 — Rendering Tiers

Every UI element belongs to exactly one tier:

| Tier | Update rate | Mechanism | Examples |
|---|---|---|---|
| **Canvas / rAF** | 4Hz – 60Hz | `requestAnimationFrame` loop reading from a module-level buffer | VU meters, beat clock, gesture confidence, stem sliders during gesture control |
| **Direct DOM** | Event-driven | `element.style.setProperty()` or `classList.toggle()` via a ref, triggered by WebSocket message | Soundboard card flash, mute button state, stem label active state |
| **React state (Jotai atom)** | < 4Hz | `useAtom` / `useSetAtom`; triggers normal reconciliation | Keyword list, selected scene, theme, device dropdowns, setup status |

Never promote a Canvas/rAF element to React state because it is "easier." The performance cost is paid at the worst possible time — mid-session, under gesture control.

---

### 3.5.2 — WebSocket Message Handling

One WebSocket connection per window. Messages are typed. A handler map registered at module startup dispatches them — React's event system is never involved:

```js
// Registered once at app startup, never re-registered
const WS_HANDLERS = {
  meter_update:  (d) => { meterBuf.left = d.left; meterBuf.right = d.right; },
  beat:          (d) => { beatBuf.bar = d.bar; beatBuf.beat = d.beat; },
  stem_volume:   (d) => { stemRefs[d.stem].style.setProperty('--vol', d.value); },
  gesture:       (d) => { gestureBuf.name = d.name; gestureBuf.confidence = d.conf; },
  card_flash:    (d) => { cardRefs[d.key].classList.add('flash'); },
}
ws.onmessage = (e) => {
  const msg = JSON.parse(e.data);
  WS_HANDLERS[msg.type]?.(msg.data);
}
```

The `requestAnimationFrame` loop reads from `meterBuf`, `beatBuf`, and `gestureBuf` each frame and paints. It does not communicate with React.

---

### 3.5.3 — Python-Side Rate Limits

The backend controls update frequency. The frontend never needs to throttle — it trusts the server to be sane.

| Data type | Push strategy | Max rate |
|---|---|---|
| Audio VU meters | Time-based (audio callback) | 30fps (every ~33ms) |
| Beat clock | Event-driven: push on each beat crossing | BPM-dependent; no polling |
| Gesture name / confidence | Delta-triggered: push only when gesture changes or confidence shifts ≥ 2% | As needed |
| Stem volumes | Change-triggered: push only when value changes | As needed |
| Soundboard card flash | Event-driven: push on keypress or voice match | As needed |

Do not poll from the frontend. Do not push from the backend when nothing has changed.

---

### 3.5.4 — CSS Constraints for Animated Elements

Stem sliders animate simultaneously during gesture control (multiple fingers adjusting multiple stems at once). Triggering layout or paint on each frame will drop frames visibly.

**Required:** All animated slider/meter fill elements must use only `transform: scaleX()` or a CSS custom property driving `clip-path`. These are GPU-composited and do not trigger layout or paint.

**Forbidden for animated elements:** changes to `width`, `height`, `left`, `top`, `margin`, `padding`. These force layout recalculation on every frame.

```css
/* Correct — GPU composited */
.stem-fill { transform-origin: left; transform: scaleX(var(--vol, 0)); }

/* Incorrect — triggers layout */
.stem-fill { width: calc(var(--vol, 0) * 100%); }
```

---

### 3.5.5 — Electron Renderer Constraints

The Electron renderer process (where React lives) must stay CPU-lean:

- No file I/O in the renderer. All local file reads (theme assets, sound metadata) go through the Electron main process via IPC preload.
- No audio processing in the renderer. All DSP stays in Python.
- `contextIsolation: true`, `nodeIntegration: false`, preload script for IPC bridge.
- Pop-out windows each maintain their own WebSocket connection to the Python server. Do not share state between windows via `ipcRenderer` — the Python server is the source of truth for all shared state.

---

## 4. Application Structure

The app is a single resizable window with a collapsible sidebar and a content area. Any tab can be "popped out" into a floating window.

```
┌──────────────────────────────────────────────────────┐
│  ┌──────────────┐  ┌───────────────────────────────┐  │
│  │   Sidebar    │  │         Content Area          │  │
│  │              │  │                               │  │
│  │  Keywords    │  │   (active view renders here)  │  │
│  │  Soundboard  │  │                               │  │
│  │  Gestures    │  │                               │  │
│  │  Voice FX    │  │                               │  │
│  │  Mixer       │  │                               │  │
│  │  YT→Stems   │  │                               │  │
│  │  Setup       │  │                               │  │
│  │              │  │                               │  │
│  │  ─────────── │  │                               │  │
│  │  Theme: ▼ ✏  │  │                               │  │
│  └──────────────┘  └───────────────────────────────┘  │
└──────────────────────────────────────────────────────┘
```

**Initial window size:** 1150 × 700 px (resizable)

---

## 5. Screen-by-Screen Breakdown

### 5.1 — Adaptive Mixer (Primary View)
The heart of the app. GM selects a music scene, controls stem volumes, manages intensity, and monitors the beat clock.

**Current layout:**
```
┌─ Scene ─────────────────────────────────────────────┐
│  [Enchanted Forest     ▼]   ▶ Play   ■ Stop         │
│  Library: ./stems_output  [Browse]  [Rescan]         │
├─ Stems ─────────────────────────────────────────────┤
│  bass    ████████░░░░░  0.40   [M]                  │
│  drums   ░░░░░░░░░░░░░  0.00   [M]                  │
│  guitar  ████░░░░░░░░░  0.25   [M]                  │
│  piano   ██░░░░░░░░░░░  0.10   [M]                  │
├─ Controls ──────────────────────────────────────────┤
│  Intensity:  [●────────────────]  1/3                │
│  Master Vol: [────────●────────]  0.80               │
├─ Motifs ────────────────────────────────────────────┤
│  [Aria] [Grimjaw] [Mystery Theme] [Stop All]        │
├─ Info ──────────────────────────────────────────────┤
│  BPM: 90   Key: Dm   Bar 1 | Beat 2                 │
│  Gesture Control: ● ON   [Panic]                    │
└─────────────────────────────────────────────────────┘
```

**Key behaviors:**
- Stem sliders animate smoothly when gesture-controlled
- Mute [M] button greys out the stem row
- Intensity slider has 3 discrete stops (layers of complexity)
- Beat clock ticks in real time
- Motif buttons are persistent cross-scene overlays (right-click to configure)
- Panic button silences everything instantly

**Rendering tiers for this view:**
- **Canvas / rAF:** Beat clock visual pulse, stem fill levels during gesture control
- **Direct DOM:** Mute button state toggle, stem `--vol` custom property on WebSocket message
- **React state:** Scene selection, library path, motif button labels, intensity discrete value

**Design notes:** This is the view the GM stares at during a session. It needs to be readable in dim lighting, at a glance, from 2 feet away. High contrast is critical. The beat clock must never stutter — it is the GM's primary temporal cue during a scene.

---

### 5.2 — Soundboard
26 sound effect slots (A–Z), triggered by keyboard keys or voice commands.

**Current layout:**
```
┌─ Toolbar ───────────────────────────────────────────┐
│  🎙 Start Listening  [Idle]  Hotkeys Alt: ⚪  + Add  │
├─ Card Grid ─────────────────────────────────────────┤
│  ┌───────┐ ┌───────┐ ┌───────┐ ┌───────┐ ┌───────┐ │
│  │   A   │ │   B   │ │   C   │ │   D   │ │   E   │ │
│  │ Sword │ │ Fire  │ │ Heal  │ │ ULT   │ │ Cast  │ │
│  │ Clash │ │  ball │ │       │ │       │ │ Spell │ │
│  │ 🔊  ✕ │ │ 🔊  ✕ │ │ 🔊  ✕ │ │ 🔊  ✕ │ │ 🔊  ✕ │ │
│  └───────┘ └───────┘ └───────┘ └───────┘ └───────┘ │
│  [... 21 more cards ...]                            │
├─ Speech ────────────────────────────────────────────┤
│  Last heard: "cast a spell"                         │
└─────────────────────────────────────────────────────┘
```

**Key behaviors:**
- Pressing a key (A–Z) flashes the card briefly
- Speech recognition highlights the matching card when a keyword is spoken
- Cards without bindings show an empty/dashed placeholder
- Cards can be reordered or reassigned by dragging (future feature candidate)

**Rendering tiers for this view:**
- **Direct DOM:** Card flash — `classList.add('flash')` on WebSocket `card_flash` message; CSS animation removes it automatically (`animation-fill-mode: forwards`). No React involvement.
- **React state:** Card label/binding assignments, listening mode toggle, speech recognition last-heard display (low frequency)

---

### 5.3 — Gesture Control
Live webcam preview + finger-to-stem assignment panel.

**Current layout:**
```
┌─ Preview ──────────────────┬─ Controls ─────────────┐
│                            │ Camera: [Built-in ▼]   │
│   [Webcam Feed 480×360]    │ [▶ Start Detection]    │
│                            │ [■ Stop Detection]     │
│                            │                        │
│                            │ Hold to activate:      │
│                            │  L-Ctrl → Gestures ●  │
│                            │  L-Alt  → Speech   ●  │
│                            │                        │
│                            │ Detected: OPEN_PALM    │
│                            │ Confidence: 94%        │
│                            │                        │
│                            │ Finger → Stem:         │
│                            │  ☝ Index  → bass      │
│                            │  M Middle → drums      │
│                            │  R Ring   → guitar     │
│                            │  P Pinky  → other      │
│                            │  👍 Thumb → piano      │
└────────────────────────────┴────────────────────────┘
```

**Key behaviors:**
- Webcam feed is live (refreshes every frame)
- Detected gesture name and confidence update in real time
- Push-to-Detect key status indicators glow when the key is held
- Finger→Stem dropdowns let the GM remap assignments

**Rendering tiers for this view:**
- **Canvas / rAF:** Landmark overlay drawn on a `<canvas>` layered over a `<video>` element. The browser captures the webcam via `getUserMedia`; Python sends landmark coordinates (21 points, x/y/z) over WebSocket; JS draws the finger-state overlay each frame. This keeps CV logic in Python while giving full CSS control over the overlay style.
- **Canvas / rAF:** Gesture confidence bar and gesture name label (high-frequency, reads from `gestureBuf`)
- **Direct DOM:** Push-to-Detect key glow — `classList.toggle('active')` on keydown/keyup events
- **React state:** Camera device selection, finger→stem assignment dropdowns (low frequency)

---

### 5.4 — Voice FX
Apply real-time audio DSP to the GM's microphone.

**Current layout:**
```
┌─ I/O ──────────────────────────────────────────────┐
│  Input:  [Default Microphone         ▼]             │
│  Output: [Default Speakers           ▼]             │
│  Input Level:  ████░░░░░░░░░░░░░░░░░               │
│  Output Level: ████░░░░░░░░░░░░░░░░░               │
├─ Presets ──────────────────────────────────────────┤
│  ○ None      ○ Tunnel    ● Cathedral               │
│  ○ Choir     ○ Demon     ○ Whisper    ○ Underwater  │
├─ Mix ──────────────────────────────────────────────┤
│  Dry/Wet: [──────────●──────────]  60%              │
│  [Enable Effects]                                   │
└────────────────────────────────────────────────────┘
```

**Key behaviors:**
- Effect preset selection is radio-button style (one active at a time)
- Audio level meters are live-updating bars
- Dry/Wet slider interpolates between clean and processed signal
- Enable toggle bypasses all effects instantly

**Rendering tiers for this view:**
- **Canvas / rAF:** Input and output VU meters with peak hold. Driven by `meterBuf` at 30fps. Must implement peak hold in the rAF loop (decay the peak indicator by a fixed rate per frame), not on the Python side.
- **React state:** Preset selection, Dry/Wet slider value, device dropdowns, enable toggle (all low-frequency)

---

### 5.5 — Keywords
Map spoken phrases to sound effects. The speech recognition engine monitors the microphone and triggers sounds when phrases match.

**Current layout:**
```
┌─ List ─────────────────────┬─ Edit ─────────────────┐
│ Search: [______________]   │ Keyword:               │
│                            │  [sword clash        ] │
│ ▶ arrow hits               │                        │
│ ▶ cast a spell             │ Volume:                │
│ ▶ dragon roars             │  [──────●────] 0.60    │
│ ▶ fireball                 │                        │
│ ▶ healing potion           │ Sound File:            │
│ ▶ lightning bolt           │  [sword-clash.mp3   ]  │
│ ▶ sword clash (selected)   │  [Browse]  [▶ Play]    │
│ [...]                      │                        │
│                            │ [Save]  [Delete]       │
└────────────────────────────┴────────────────────────┘
```

**Key behaviors:**
- ~150 pre-configured fantasy keywords loaded by default
- Search filters the list in real time
- Selecting a keyword populates the edit form
- Play button previews the assigned sound

---

### 5.6 — YT → Stems
Download a YouTube video's audio and split it into instrument stems using Spleeter.

**Current layout:**
```
┌─────────────────────────────────────────────────────┐
│  YouTube URL:                                       │
│  [https://youtube.com/watch?v=...              ]    │
│                                                     │
│  [▶ Start]                                          │
│                                                     │
│  ████████████░░░░░░░░░░░░  Separating stems...      │
│                                                     │
│  Output: ./stems_output/Song Name/                  │
│    ✓ bass.wav                                       │
│    ✓ drums.wav                                      │
│    ✓ other.wav                                      │
│    ✓ piano.wav                                      │
│    ✓ vocals.wav                                     │
└─────────────────────────────────────────────────────┘
```

---

### 5.7 — Setup
Dependency and asset installation wizard. Only relevant on first run or after updates.

**Current layout:**
```
┌─────────────────────────────────────────────────────┐
│  ConductorSBN Setup                                 │
│                                                     │
│  ✓ Python packages       [Install packages]         │
│  ✓ MediaPipe model       [Download model]           │
│  ✗ Music library         [Download library]         │
│  ✓ Speech model          [Download model]           │
│                                                     │
│  Log:                                               │
│  > Checking dependencies...                         │
│  > All packages present.                            │
│  > Downloading hand_landmarker.task...              │
└─────────────────────────────────────────────────────┘
```

---

## 6. Theme System

The app ships with **6 named themes**, all dark-mode, each with a full set of color tokens, a font pairing, and a texture pairing for the sidebar and panel backgrounds.

| Theme Key | Display Name | Mood | Accent | Corner Radius |
|---|---|---|---|---|
| `imperial` | Imperial | Gold and charcoal — regal authority | `#D4AF37` | 4px |
| `blood_ritual` | Blood Ritual | Crimson and shadow — dark ceremony | `#DC143C` | 0px (sharp) |
| `feywild` | Feywild | Emerald and twilight — enchanted forest | `#2ECC71` | 16px |
| `arcane` | Arcane | Violet and starlight — mystic scholarship | `#9B59B6` | 8px |
| `tavern` | Tavern | Amber and hearthlight — warm and rustic | `#D2691E` | 12px |
| `space` | Space | Void and signal — cold precision | `#00FFFF` | 2px |

**Color tokens per theme (13 per theme):**
`bg_primary`, `bg_secondary`, `bg_tertiary`, `fg_primary`, `fg_secondary`, `accent`, `accent_hover`, `accent_muted`, `success`, `danger`, `border`, `slider_track`, `slider_fill`

**Custom editor:** In-app color picker to create and save new themes.

---

## 7. Current Visual Strengths

- Dark mode by default — appropriate for a dimly-lit game table
- Rounded corners on all widgets (CustomTkinter default)
- High-contrast active states on sliders and toggles
- Good information density in the Mixer view

---

## 8. Current Visual Weaknesses

These are the areas that most need a design pass:

1. **No real iconography** — navigation is text-only labels; tabs have no visual identity
2. **Flat, static layout** — no depth, shadow, or layering between panels
3. **Primitive audio meters** — the VU meters in Voice FX are just colored progress bars, not proper metering with peak hold
4. **No animation feedback** — no transition when switching tabs, no smooth card flash on soundboard trigger, no visual pulse on beat clock
5. **Soundboard cards are indistinct** — all cards look the same; there's no way to color-code by category
6. **Mixer stem rows are very utilitarian** — just a label + slider + mute button; no waveform thumbnail, no color coding by instrument type
7. **Sidebar has no visual hierarchy** — all tabs are equally weighted; no way to tell which views are "primary" (Mixer) vs. "setup once" (Setup, YT→Stems)
8. **Webcam view is a raw dump** — the camera feed in Gesture view has no overlay to visualize detected landmarks or active finger states
9. **Beat clock is just text** — "Bar 1 | Beat 2" — could be a visual metronome pulse
10. **Pop-out button (⧉) is subtle to the point of invisibility**

---

## 9. Key UX Constraints to Preserve

These behaviors must survive any visual redesign:

- **Dim-light readability** — must be readable at arm's length, in a room lit for drama
- **At-a-glance mixer state** — the GM needs to know which stems are active without focusing the window
- **No hover-to-reveal** — critical controls cannot be hidden behind hover states; the GM may not be looking at the screen
- **Panic button always accessible** — the "silence everything" control should always be visible in the Mixer view
- **Pop-out windows** — any tab should be detachable to a second monitor
- **Theme switching** — full UI repaints live without restarting; implemented via CSS custom property swap on the root element, zero React re-renders required
- **UI never blocks audio** — no React reconciliation, layout recalculation, or JS main-thread work may occur on the critical path between a WebSocket update and the corresponding visual change for Canvas/rAF and Direct DOM tier elements. See Section 3.5 for the full constraint set.
- **No polling from the frontend** — the JS side never requests data; it only receives pushes. All update timing is owned by the Python backend.

---

## 10. Suggested Design Directions

The following are design directions to consider — choose one and develop it:

**Direction A — "Broadcast Console"**  
Inspired by professional audio mixing boards and broadcast control panels. Dark charcoal/black base. Amber and green indicator lights. Channel strips for stems. Tactile-feeling fader styling. Serious, professional.

**Direction B — "Arcane Interface"**  
Leans into the fantasy tabletop aesthetic. Dark stone or parchment textures. Rune-like iconography. Accent colors from the existing Amethyst/Crimson themes. More ornate borders. Should not feel "gamer-tacky" — subtle, literary aesthetic.

**Direction C — "Modern DAW"**  
Clean, minimal, inspired by Ableton Live or Logic Pro. Dark grey. Thin dividers. Numerical precision. Waveform thumbnails in stem rows. Tight information density. High functionality, low decoration.

---

## 11. Assets Available

### 11.1 — Fonts

All fonts are licensed under the **SIL Open Font License (OFL)** — fully free to use, modify, and distribute. Located in `assets/textures/fonts/`.

#### Cormorant *(Serif — Elegant, literary)*
- **Style:** High-contrast old-style serif. Reminiscent of fine book typography or a Renaissance manuscript.
- **Weights available:** Light (300), Regular (400), Medium (500), SemiBold (600), Bold (700) — plus italic variants for each. Also available as a single variable-weight `.ttf`.
- **Currently used by:** Feywild (body), Arcane (body), Tavern (body)
- **Best for:** Body text, labels, long-form readability. Pairs well with Cinzel Decorative or Uncial Antiqua as a display font.

#### Cinzel Decorative *(Display — Roman, all-caps)*
- **Style:** Based on classical Roman inscriptions. All-caps only. Highly architectural and authoritative.
- **Weights available:** Regular, Bold, Black (3 static files)
- **Currently used by:** Imperial (display + body), Arcane (display), Blood Ritual (body)
- **Best for:** Section headers, tab labels, logo text. Not suited for body copy.

#### Pirata One *(Display — Gothic pirate/nautical)*
- **Style:** Blackletter-influenced decorative font. Dark, dramatic, slightly chaotic.
- **Weights available:** Regular only (single weight)
- **Currently used by:** Blood Ritual (display), Tavern (display)
- **Best for:** Theme titles, dramatic callouts. Very recognizable — use sparingly.

#### Uncial Antiqua *(Display — Medieval manuscript)*
- **Style:** Rounded medieval uncial script. Feels handwritten, Celtic-adjacent.
- **Weights available:** Regular only (single weight)
- **Currently used by:** Feywild (display)
- **Best for:** Fantasy chapter headings, nature/fey-themed UI elements.

#### Orbitron *(Display — Geometric sci-fi)*
- **Style:** Futuristic geometric sans-serif. Hard edges, modular letterforms. Feels like a heads-up display or spacecraft readout.
- **Weights available:** Regular, Medium, SemiBold, Bold, ExtraBold, Black — plus a variable-weight `.ttf`.
- **Currently used by:** Space (display)
- **Best for:** Numeric readouts (BPM, beat clock), sci-fi themed elements. Not suited for paragraph text.

#### Share Tech Mono *(Body monospace)*
- **Style:** Clean technical monospace. Feels like a terminal or debug console.
- **Weights available:** Regular only (single weight)
- **Currently used by:** Space (body)
- **Best for:** Log output panels, status readouts, the Setup/YT→Stems views.

#### Kenney Future / Kenney Future Narrow *(Display — Retro game)*
- **Style:** Pixel-art inspired rounded sans-serif. Friendly and game-like. Comes with the Kenney UI pack.
- **Weights available:** Regular only, in standard and narrow proportions
- **Currently used by:** Not wired to any theme yet (available but unused)
- **Best for:** Soundboard key labels, button badges — anywhere a playful retro-game aesthetic fits.

---

### 11.2 — Icon Packs

#### game-icons.net — "Tools" set (`assets/textures/icons/tool.png/icons/ffffff/transparent/1x1/`)
- **Source:** [game-icons.net](https://game-icons.net)
- **License:** CC BY 3.0 — attribution required ("Icons made by {author}")
- **Format:** PNG, white fill, transparent background, 1:1 ratio
- **Total icons:** ~110
- **Aesthetic:** Fantasy/RPG craft and tool imagery — hammers, axes, anvils, lockpicks, telescopes, sickles, war picks, compasses, rope coils, etc.
- **Contributors in this set:** lorc, delapouite, skoll, sbed, caro-asercion, generalace135

Full icon name list:
```
3d-hammer, anvil, anvil-impact, aspergillum, auto-repair,
banging-gavel, bellows, binoculars, blacksmith, bolt-cutter,
box-cutter, breaking-chain, broom, carabiner, chainsaw, chisel,
circular-saw, circular-sawblade, clamp, claw-hammer, cleaver,
compass, concrete-bag, crook-flail, crosscut-saw, crowbar,
dig-dug, dig-hole, drill (×2), energy-tank, fire-extinguisher,
fishhook-fork, fishing-pole, flat-hammer, fork-knife-spoon,
freemasonry, froe-and-mallet, gardening-shears, gavel,
gear-hammer, grapple, hair-strands, hammer-break, hammer-drop,
hammer-nails, hand-grip, hand-saw, hexagonal-nut, hole-ladder,
hook, injustice, knife-fork, knot, ladder, ladders-platform,
large-paint-brush, lead-pipe, lightning-spanner, lock-picking,
lockpicks, magnet, mighty-spanner, mining, monkey-wrench, nails,
needle-drill, paint-brush, paint-bucket, paint-roller, pincers,
pitchfork, pizza-cutter, plow, plunger, rake, ring-mould,
rope-coil, scales, scalpel, scissors, screw, screwdriver, scythe,
sewing-needle, sextant, shears, shepherds-crook, sickle, silex,
soldering-iron, spade, spanner, spyglass, stake-hammer,
stethoscope, stone-crafting, swiss-army-knife, sword-smithing,
sword-spade, telescope, thermometer-scale, thor-hammer, tinker,
tire-iron, tire-iron-cross, toolbox, toy-mallet, trample,
trench-spade, trowel, war-pick, watering-can, weight, wheelbarrow,
wood-axe, wrench
```

**Note:** game-icons.net has a vastly larger catalog (~4,000+ icons covering all RPG categories — weapons, magic, creatures, status effects, UI, etc.). This repo only downloaded the "Tools" category. The design team can request additional category downloads from the same source; all icons use the same CC BY 3.0 license and white-on-transparent format.

---

#### Kenney UI Pack (`assets/textures/icons/kenney_ui-pack/`)
- **Source:** [kenney.nl](https://kenney.nl)
- **License:** CC0 (public domain — no attribution required)
- **Format:** PNG, themed color variants
- **Aesthetic:** Flat game-UI components — not fantasy-specific, more generic "game app" feel

**What's included:**

| Category | Items |
|---|---|
| Buttons | Rectangle, round, square — in 6 styles: border, flat, gloss, gradient, line, depth variants |
| Checkboxes | Round and square, in color and grey |
| Sliders | Horizontal and vertical, color and grey, with section/track variants |
| Arrows | Basic and decorative, all 4 directions, standard and small sizes |
| Input fields | Rectangle and square outlines |
| Icons | Play, repeat, checkmark, cross, circle, square — in dark/light/outline variants |
| Dividers | Standard and with edge caps |
| Stars | Filled, outline, outline-with-depth |

**Color variants available:** Blue, Green, Grey, Red, Yellow + an "Extra" set

**Fonts bundled:** Kenney Future, Kenney Future Narrow (both `.ttf`)

**Design note:** The Kenney pack components are raster PNGs at a fixed resolution. They are best used as reference for component style or as placeholder UI elements in mockups, not as final production assets.

---

### 11.3 — Background Textures

Located in `assets/textures/`. Used as tiled/stretched surface fills for the sidebar and panel areas, scaled per-theme. All are photographic or procedurally generated images.

| File | Description | Currently used by |
|---|---|---|
| `gold_filigree.jpg` | Gold lace/filigree ornamental pattern on dark ground | Imperial (sidebar) |
| `herringbone.png` | Classic dark herringbone weave | Imperial (panel) |
| `gold_metal_background.jpg` | Warm brushed-gold metallic surface | Imperial (header accent) |
| `Onyx001.png` | Polished black onyx stone | Blood Ritual (sidebar) |
| `obsidian_smooth.jpg` | Smooth volcanic glass — very dark, slight sheen | Blood Ritual (panel) |
| `obsidian.jpg` | Rougher obsidian surface | Blood Ritual (header accent) |
| `Bark006.png` | Tree bark — organic, brown-grey, textured | Feywild (sidebar) |
| `dark-paths.png` | Dark, path-like or labyrinthine pattern | Feywild (panel) |
| `oriental-tiles.png` | Geometric tile pattern — star/arabesque motif | Arcane (sidebar) |
| `prism.png` | Prismatic faceted geometric — jewel-like | Arcane (panel) |
| `dark_leather.jpg` | Dark brown worn leather | Tavern (sidebar) |
| `Planks023B.png` | Worn wooden planks, dark stained | Tavern (panel) |
| `MetalWalkway010.png` | Industrial metal grating/walkway | Space (sidebar) |
| `dark-grey-terrazzo.png` | Dark speckled terrazzo/stone composite | Space (panel) |
| `NightSkyHDRI010.png` | Night sky photo — stars, very dark | Unused |
| `rock_wall_16_disp_4k.png` | 4K stone wall displacement map — high detail | Unused |
| `Rope001.png` | Braided rope texture | Unused |
| `wheat.png` | Warm straw/wheat grain texture | Unused |
| `regal_white.png` | Off-white regal/marble-like surface | Unused |
| `white_texture.png` | Plain white | Unused |
| `darkness.png` | Near-black fill | Unused |

**Unused textures are available for new themes** — the night sky, stone wall, and rope textures in particular have strong potential.

---

### 11.4 — Theme-to-Asset Mapping Summary

| Theme | Sidebar Texture | Panel Texture | Display Font | Body Font |
|---|---|---|---|---|
| Imperial | gold_filigree.jpg | herringbone.png | Cinzel Decorative Bold | Cinzel Decorative Regular |
| Blood Ritual | Onyx001.png | obsidian_smooth.jpg | Pirata One | Cinzel Decorative Regular |
| Feywild | Bark006.png | dark-paths.png | Uncial Antiqua | Cormorant Regular |
| Arcane | oriental-tiles.png | prism.png | Cinzel Decorative Bold | Cormorant Regular |
| Tavern | dark_leather.jpg | Planks023B.png | Pirata One | Cormorant Regular |
| Space | MetalWalkway010.png | dark-grey-terrazzo.png | Orbitron Bold | Share Tech Mono |

---

## 12. Deliverable Request

Please produce mockups for the following screens, applying the chosen design direction:

1. **Adaptive Mixer** (primary view — highest priority)
2. **Soundboard** (second priority — used every session)
3. **Gesture Control** with landmark overlay concept
4. **Navigation sidebar** with icon set
5. **A light-mode and dark-mode variant** of the Mixer view

The app runs on Windows 11 (primary) and should feel native to that platform's design language while maintaining its own personality.
