# SET 1: Your Instructions — Asset Acquisition & Preparation

> **You do this work.** Gather fonts, icons, and textures, then organize them so Claude Code can wire everything up.

---

## Final Folder Structure You're Building

```
assets/themes/
├── fonts/
│   ├── cinzel/
│   │   ├── Cinzel-Regular.ttf
│   │   ├── Cinzel-Bold.ttf
│   │   └── Cinzel-Decorative-Bold.ttf
│   ├── pirata_one/
│   │   └── PirataOne-Regular.ttf
│   ├── uncial_antiqua/
│   │   └── UncialAntiqua-Regular.ttf
│   ├── cormorant/
│   │   ├── Cormorant-Regular.ttf
│   │   ├── Cormorant-Bold.ttf
│   │   └── Cormorant-Italic.ttf
│   ├── orbitron/
│   │   ├── Orbitron-Regular.ttf
│   │   └── Orbitron-Bold.ttf
│   └── share_tech_mono/
│       └── ShareTechMono-Regular.ttf
├── imperial/
│   ├── icons/
│   │   ├── play.png
│   │   ├── stop.png
│   │   ├── pause.png
│   │   ├── volume_up.png
│   │   ├── volume_down.png
│   │   ├── volume_mute.png
│   │   ├── mic_on.png
│   │   ├── mic_off.png
│   │   ├── gesture_hand.png
│   │   ├── soundboard.png
│   │   ├── music.png
│   │   ├── effects.png
│   │   ├── keyword.png
│   │   ├── settings.png
│   │   ├── scene.png
│   │   ├── motif.png
│   │   └── stem_slot.png
│   └── textures/
│       ├── sidebar_bg.png        (tileable, ~200x200px)
│       ├── panel_bg.png          (tileable, ~300x300px)
│       └── header_accent.png     (horizontal strip, ~800x4px)
├── blood_ritual/
│   ├── icons/   (same 17 icons)
│   └── textures/
│       ├── sidebar_bg.png
│       ├── panel_bg.png
│       └── header_accent.png
├── feywild/
│   ├── icons/
│   └── textures/
├── arcane/
│   ├── icons/
│   └── textures/
├── tavern/
│   ├── icons/
│   └── textures/
└── space/
    ├── icons/
    └── textures/
```

---

## PHASE 1: Fonts

All fonts below are from **Google Fonts** (100% free, open license, commercial OK). Go to fonts.google.com, search, and download the TTF files.

### Theme → Font Assignments

| Theme | Display Font (headers, labels) | Body Font (values, controls) | Source |
|-------|-------------------------------|------------------------------|--------|
| **Imperial** | **Cinzel Decorative Bold** — regal, Roman-inspired capitals | **Cinzel Regular/Bold** — matching serif body | Google Fonts |
| **Blood Ritual** | **Pirata One** — jagged, occult blackletter | **Cinzel Regular** — shares the serif gravitas, contrasts the chaos | Google Fonts |
| **Feywild** | **Uncial Antiqua** — Celtic uncial letterforms, organic | **Cormorant Regular/Italic** — elegant, elvish feel | Google Fonts |
| **Arcane** | **Cinzel Decorative Bold** — arcane inscriptions vibe | **Cormorant Regular** — scholarly, magical tome | Google Fonts |
| **Tavern** | **Pirata One** — rustic blackletter for tavern signage | **Cormorant Regular/Bold** — warm, readable, hand-set-type feel | Google Fonts |
| **Space** | **Orbitron Bold** — geometric, sci-fi display | **Share Tech Mono** — terminal/HUD monospace | Google Fonts |

**Download instructions:**
1. Go to fonts.google.com
2. Search each font name
3. Click "Download family"
4. Extract the .ttf files into the matching `assets/themes/fonts/<name>/` folder
5. You need 6 font families total (some themes share fonts)

---

## PHASE 2: Icons (17 per theme)

Every theme needs the same 17 functional icons, but styled to match the theme's visual identity. All icons should be **PNG, 64×64px, transparent background, single-color** (Claude Code will tint them programmatically if needed, but a base color matching the theme's accent is ideal).

### The 17 Icons You Need

| Icon File | Where It's Used | Description |
|-----------|----------------|-------------|
| `play.png` | Mixer transport controls | Play/start |
| `stop.png` | Mixer transport controls | Stop |
| `pause.png` | Mixer transport controls | Pause |
| `volume_up.png` | Master volume area | Volume up / loud |
| `volume_down.png` | Master volume area | Volume down / quiet |
| `volume_mute.png` | Master volume area | Muted |
| `mic_on.png` | Voice effects panel | Microphone active |
| `mic_off.png` | Voice effects panel | Microphone muted |
| `gesture_hand.png` | Gesture tab sidebar icon | Open hand / palm |
| `soundboard.png` | Soundboard tab sidebar icon | Grid / sound cards |
| `music.png` | Music tab sidebar icon | Musical note or instrument |
| `effects.png` | Voice FX tab sidebar icon | Waveform / magic effect |
| `keyword.png` | Keyword tab sidebar icon | Speech bubble or scroll |
| `settings.png` | Settings/config areas | Gear or tool |
| `scene.png` | Scene selector in mixer | Landscape / stage |
| `motif.png` | Motif stem panel | Repeating pattern / leitmotif |
| `stem_slot.png` | Individual stem controls | Audio track / layer indicator |

### Theme-Specific Icon Style Guide

**Imperial:**
- Style: Ornate, symmetrical, heraldic line art
- Look for: crown motifs, laurel borders, eagle/lion emblems, classical columns
- Color: Gold (#D4AF37) on transparent
- Source suggestion: game-icons.net — search "crown", "laurel", "scepter", "throne", "eagle"
- For transport controls (play/stop/pause): use triangular/square shapes but with ornate gold borders or filigree corners

**Blood Ritual:**
- Style: Sharp, angular, gothic — thorns, claws, dripping edges
- Look for: ritual circles, blood drops, bone shapes, rune marks, cracked/broken edges
- Color: Deep red (#8B0000) or crimson (#DC143C) on transparent
- Source suggestion: game-icons.net — search "blood", "ritual", "bone", "rune", "claw", "thorns"
- Transport controls: angular/spiked shapes

**Feywild:**
- Style: Organic, flowing, leaf/vine-wrapped, whimsical
- Look for: leaves, flowers, butterflies, mushrooms, spirals, Celtic knots, fairy wings
- Color: Emerald green (#2E8B57) or spring green (#00FF7F) on transparent
- Source suggestion: game-icons.net — search "leaf", "fairy", "butterfly", "mushroom", "vine", "oak"
- Transport controls: leaf-shaped or petal-shaped play/stop

**Arcane:**
- Style: Geometric, mystical — circles, runes, constellations, sigils
- Look for: spell circles, arcane glyphs, eye symbols, crystal shapes, star patterns
- Color: Electric purple (#9B30FF) or arcane blue (#4169E1) on transparent
- Source suggestion: game-icons.net — search "spell", "crystal", "rune", "eye", "arcane", "magic"
- Transport controls: geometric/crystalline shapes

**Tavern:**
- Style: Warm, hand-drawn, rustic — wood grain, hand tools, craft shapes
- Look for: tankards, candles, keys, wooden signs, barrels, fireplace, lanterns
- Color: Warm amber (#D2691E) or burnt orange (#CC5500) on transparent
- Source suggestion: game-icons.net — search "tankard", "candle", "key", "barrel", "fireplace", "lantern"
- Transport controls: rounded, chunky, carved-wood feel

**Space:**
- Style: Minimal, technical, HUD/wireframe — thin lines, geometric precision
- Look for: radar blips, circuit nodes, antenna shapes, hexagons, crosshairs, satellite
- Color: White (#FFFFFF) or cyan (#00FFFF) on transparent
- Source suggestion: Lucide Icons (lucide.dev) or Tabler Icons (tabler.io) — search "satellite", "radar", "cpu", "hexagon", "antenna", "broadcast"
- Transport controls: clean geometric shapes with thin strokes

### Where to Get Them

| Source | URL | License | Best For |
|--------|-----|---------|----------|
| **Game-icons.net** | game-icons.net | CC BY 3.0 (free commercial w/ attribution) | Fantasy themes (Imperial, Blood Ritual, Feywild, Arcane, Tavern) |
| **Lucide Icons** | lucide.dev | MIT | Space theme, clean/minimal |
| **Tabler Icons** | tabler.io | MIT | Space theme, technical |
| **Kenney Game Assets** | kenney.nl | CC0 (no attribution needed) | UI elements, game-style |

**game-icons.net workflow:**
1. Search for the concept (e.g., "crown")
2. Click the icon you like
3. Set the foreground color to the theme's accent color
4. Set background to transparent
5. Download as PNG
6. Resize to 64×64 if needed (most come larger)

---

## PHASE 3: Textures (3 per theme)

Each theme needs 3 textures. These are subtle, low-contrast, tileable backgrounds — NOT photographs, NOT busy patterns.

### The 3 Textures Per Theme

| Texture File | Where It's Used | Requirements |
|-------------|----------------|--------------|
| `sidebar_bg.png` | Left navigation sidebar | Tileable, ~200×200px, very dark/subtle, should not compete with icon readability |
| `panel_bg.png` | Main content panels (mixer view, soundboard grid, etc.) | Tileable, ~300×300px, subtle, must allow text/slider readability on top |
| `header_accent.png` | Decorative strip at top of panels or between sections | Horizontal strip, ~800×4px (or tileable horizontally), used as a divider/border accent |

### Theme-Specific Texture Guide

**Imperial:**
- `sidebar_bg.png`: Dark charcoal with faint damask or brocade pattern
- `panel_bg.png`: Near-black with very subtle gold filigree texture (think old wallpaper)
- `header_accent.png`: Thin gold decorative border strip — Greek key or laurel pattern
- Search terms: "dark damask texture", "gold filigree seamless", "ornate border strip"

**Blood Ritual:**
- `sidebar_bg.png`: Dark stone or obsidian texture — rough, pitted
- `panel_bg.png`: Dark leather or parchment with subtle staining/aging
- `header_accent.png`: Thin strip of cracked/veined red stone or dried blood texture
- Search terms: "dark stone seamless texture", "aged leather texture dark", "blood splatter border"

**Feywild:**
- `sidebar_bg.png`: Dark forest bark or moss texture — organic, alive
- `panel_bg.png`: Deep green with subtle leaf vein patterns or dappled light
- `header_accent.png`: Vine or ivy strip — horizontal branch/tendril decoration
- Search terms: "dark bark seamless", "forest floor texture dark", "ivy border decoration"

**Arcane:**
- `sidebar_bg.png`: Dark blue-black with faint constellation or star map dots
- `panel_bg.png`: Deep indigo/purple with subtle arcane circle watermark or geometry
- `header_accent.png`: Thin glowing rune strip or magical circuit line
- Search terms: "constellation map dark texture", "arcane circle background", "magical rune border"

**Tavern:**
- `sidebar_bg.png`: Dark wood grain — oak or walnut, vertical plank
- `panel_bg.png`: Lighter wood or warm stone — rustic but readable
- `header_accent.png`: Carved wood decorative trim or rope/twine border
- Search terms: "dark wood plank seamless", "tavern wood texture", "carved wood border"

**Space:**
- `sidebar_bg.png`: Near-black with very faint hex grid or scan-line pattern
- `panel_bg.png`: Dark with subtle grid dots or circuit trace pattern
- `header_accent.png`: Thin horizontal scan-line or HUD frame edge
- Search terms: "hex grid dark texture", "circuit board dark seamless", "HUD border line"

### Where to Get Textures

| Source | URL | License | Notes |
|--------|-----|---------|-------|
| **Subtle Patterns** | subtlepatterns.com | Free commercial use | Best for sidebar/panel backgrounds — already tileable |
| **Textures.com** | textures.com | Free tier (15 credits/day, commercial OK) | High-quality stone, wood, leather, fabric |
| **Poly Haven** | polyhaven.com | CC0 | PBR textures — use the diffuse/albedo map, darken in an editor |
| **Kenney** | kenney.nl | CC0 | Game-ready tileable textures |
| **Transparent Textures** | transparenttextures.com | Based on Subtle Patterns, free | Preview textures live on dark backgrounds |

**Texture preparation tips:**
- All textures should be **dark** (backgrounds will be dark-themed). If a source texture is light, invert or darken it in any image editor.
- Reduce opacity/contrast heavily — these sit *behind* UI controls. If you can barely see the texture at arm's length, it's about right.
- Test tileability: open in an image editor and tile 2×2 to check for visible seams.
- Keep file sizes small — under 100KB per texture. These load at app startup.

---

## PHASE 4: Checklist Before Handing Off to Claude Code

Run through this before starting the Claude Code instructions:

- [ ] All 6 font families downloaded into `assets/themes/fonts/`
- [ ] Each of the 6 theme folders has an `icons/` subfolder with 17 PNGs (64×64, transparent bg)
- [ ] Each of the 6 theme folders has a `textures/` subfolder with 3 PNGs (properly sized and dark)
- [ ] All icon PNGs are named exactly as listed above (play.png, stop.png, etc.)
- [ ] All texture PNGs are named exactly as listed above (sidebar_bg.png, panel_bg.png, header_accent.png)
- [ ] Total files: 6 fonts folders + 6 × (17 icons + 3 textures) = ~120 asset files

**Optional but recommended:**
- [ ] Create a `theme_preview/` folder with a screenshot of each icon set laid out, for reference
- [ ] Note any attribution requirements (game-icons.net needs CC BY 3.0 credit — add an ATTRIBUTION.md in `assets/themes/`)
