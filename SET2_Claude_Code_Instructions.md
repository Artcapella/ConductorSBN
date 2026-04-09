# SET 2: Claude Code Instructions — Theme System Implementation

> **Claude Code does this work.** These instructions assume the human has already placed all assets in `assets/themes/` per SET 1.

---

## Architecture Overview

You are converting a CTK (CustomTkinter) color-swap theme system into a full asset-driven theme engine. The current system uses `ThemeManager` in `gui/theme_manager.py` and calls `ctk.set_default_color_theme()` before widget instantiation in `main()` inside `gui_main.py`.

The new system adds: custom fonts, themed icons, background textures, and per-theme corner radius strategies — all loaded from `assets/themes/<theme_name>/` directories and a central `theme_registry.yaml`.

**IMPORTANT CONTEXT**: You only have the README, not the source code. Before each layer, `cat` the relevant source files to understand the current implementation. At minimum, read:
- `gui/theme_manager.py`
- `gui/app.py`
- `gui_main.py`
- `gui/adaptive_mixer_view.py`
- `gui/soundboard_view.py`
- `gui/gesture_view.py`
- `gui/effects_view.py`
- `gui/keyword_view.py`
- `gui/music_view.py`

---

## LAYER 1: Color Palettes + Corner Radii + Theme Registry

**Goal:** Replace the current color themes with 6 narrative-named fantasy/sci-fi palettes and add corner radius strategies. No new assets needed for this layer.

### Step 1.1 — Read Current Code

```bash
cat gui/theme_manager.py
cat gui/app.py
cat gui_main.py
```

Understand:
- How themes are currently defined (JSON? dict? YAML?)
- How `set_default_color_theme()` is called
- How the sidebar/theme dropdown works
- Where widget construction happens relative to theme application

### Step 1.2 — Create Theme Registry

Create `config/theme_registry.yaml` with all 6 themes. This is the central definition:

```yaml
themes:
  imperial:
    display_name: "Imperial"
    description: "Gold and charcoal — regal authority"
    colors:
      bg_primary: "#1A1A1A"         # near-black base
      bg_secondary: "#2A2318"       # warm dark brown
      bg_tertiary: "#3D3424"        # slightly lighter brown
      fg_primary: "#E8D5A3"         # light gold text
      fg_secondary: "#B8965A"       # muted gold text
      accent: "#D4AF37"             # true gold
      accent_hover: "#FFD700"       # bright gold hover
      accent_muted: "#8B7332"       # subdued gold
      success: "#C5A000"            # gold-green
      danger: "#B8392E"             # imperial red
      border: "#5C4A2A"             # dark gold border
      slider_track: "#3D3424"
      slider_fill: "#D4AF37"
      button_fg: "#1A1A1A"          # dark text on gold buttons
    corner_radius: 4                # sharp, architectural
    border_width: 2                 # visible borders — imperial framing

  blood_ritual:
    display_name: "Blood Ritual"
    description: "Crimson and shadow — dark ceremony"
    colors:
      bg_primary: "#0D0A0A"         # near-black with red tint
      bg_secondary: "#1A0F0F"       # dark blood brown
      bg_tertiary: "#2D1515"        # deep maroon
      fg_primary: "#E0C8C8"         # pale pinkish text
      fg_secondary: "#8B5A5A"       # muted rose
      accent: "#DC143C"             # crimson
      accent_hover: "#FF2D55"       # bright blood red
      accent_muted: "#8B0000"       # dark red
      success: "#B22222"            # firebrick (success = more ritual)
      danger: "#FF0000"             # pure red — warning
      border: "#4A1A1A"             # dark red border
      slider_track: "#2D1515"
      slider_fill: "#DC143C"
      button_fg: "#0D0A0A"
    corner_radius: 0                # harsh, no softness — stone altar edges
    border_width: 1                 # thin, sharp cuts

  feywild:
    display_name: "Feywild"
    description: "Emerald and twilight — enchanted forest"
    colors:
      bg_primary: "#0A1A0F"         # deep forest black
      bg_secondary: "#122318"       # dark moss
      bg_tertiary: "#1A3324"        # forest floor
      fg_primary: "#C8E8D0"         # pale green text
      fg_secondary: "#6B9E78"       # muted sage
      accent: "#2ECC71"             # vivid emerald
      accent_hover: "#58D68D"       # light spring green
      accent_muted: "#1E8449"       # deep forest green
      success: "#27AE60"            # natural green
      danger: "#E67E22"             # autumn orange (unnatural = danger in fey)
      border: "#2D5A3D"             # mossy border
      slider_track: "#1A3324"
      slider_fill: "#2ECC71"
      button_fg: "#0A1A0F"
    corner_radius: 16               # very round — organic, petal-like
    border_width: 1

  arcane:
    display_name: "Arcane"
    description: "Violet and starlight — mystic scholarship"
    colors:
      bg_primary: "#0D0B1A"         # deep void blue
      bg_secondary: "#161233"       # midnight indigo
      bg_tertiary: "#201A4D"        # dark purple
      fg_primary: "#D0C8F0"         # pale lavender text
      fg_secondary: "#8878B8"       # muted violet
      accent: "#9B59B6"             # arcane purple
      accent_hover: "#C39BD3"       # light amethyst
      accent_muted: "#6C3483"       # deep purple
      success: "#5DADE2"            # arcane blue (knowledge = success)
      danger: "#E74C3C"             # red (chaos)
      border: "#3D2A6B"             # purple border
      slider_track: "#201A4D"
      slider_fill: "#9B59B6"
      button_fg: "#0D0B1A"
    corner_radius: 8                # moderate — geometric, deliberate
    border_width: 2                 # visible — arcane containment circles

  tavern:
    display_name: "Tavern"
    description: "Amber and hearthlight — warm and rustic"
    colors:
      bg_primary: "#1A1410"         # dark wood
      bg_secondary: "#2D2318"       # walnut
      bg_tertiary: "#3D3020"        # warm brown
      fg_primary: "#F0DEB8"         # warm parchment text
      fg_secondary: "#B89E6A"       # muted tan
      accent: "#D2691E"             # warm amber/chocolate
      accent_hover: "#E8842A"       # bright amber
      accent_muted: "#8B4513"       # saddle brown
      success: "#D4A037"            # warm gold
      danger: "#C0392B"             # fireplace red
      border: "#5C4830"             # wood grain border
      slider_track: "#3D3020"
      slider_fill: "#D2691E"
      button_fg: "#1A1410"
    corner_radius: 12               # rounded — carved wood, worn edges
    border_width: 1

  space:
    display_name: "Space"
    description: "Void and signal — cold precision"
    colors:
      bg_primary: "#000000"         # true black void
      bg_secondary: "#0A0A0A"       # near-black
      bg_tertiary: "#1A1A1A"        # dark grey
      fg_primary: "#E0E0E0"         # light grey text
      fg_secondary: "#808080"       # mid grey
      accent: "#00FFFF"             # cyan signal
      accent_hover: "#40FFFF"       # bright cyan
      accent_muted: "#008B8B"       # dark cyan
      success: "#00FF88"            # green signal — systems nominal
      danger: "#FF3333"             # red alert
      border: "#333333"             # subtle grey border
      slider_track: "#1A1A1A"
      slider_fill: "#00FFFF"
      button_fg: "#000000"
    corner_radius: 2                # extremely sharp — machine-cut
    border_width: 1                 # thin, precise, HUD-like
```

### Step 1.3 — Refactor ThemeManager

Modify `gui/theme_manager.py` to:

1. Load `config/theme_registry.yaml` at initialization
2. Expose a `get_theme(name)` method that returns the full theme dict
3. Generate CTK-compatible JSON theme files dynamically from the YAML colors (write them to a temp dir or `config/themes/generated/`)
4. Map the YAML color keys to CTK's expected JSON structure:
   - `CTkButton`: `fg_color` → accent, `hover_color` → accent_hover, `text_color` → button_fg, `border_color` → border, `corner_radius` → from theme
   - `CTkFrame`: `fg_color` → bg_secondary, `border_color` → border, `corner_radius` → from theme
   - `CTkSlider`: `button_color` → accent, `progress_color` → slider_fill, `fg_color` → slider_track
   - `CTkLabel`: `text_color` → fg_primary
   - `CTkEntry`: `fg_color` → bg_tertiary, `text_color` → fg_primary, `border_color` → border
   - `CTkOptionMenu`: `fg_color` → bg_tertiary, `button_color` → accent, `text_color` → fg_primary
   - `CTkSwitch`: `progress_color` → accent, `button_color` → fg_primary, `fg_color` → slider_track
5. Expose `get_color(key)` for direct access to theme colors (views will need this in later layers)
6. Expose `get_corner_radius()` and `get_border_width()`
7. Preserve the user custom theme editor functionality — user themes should still work, but now they populate the same YAML key structure
8. Update the theme dropdown to show all 6 themes plus any user themes

### Step 1.4 — Apply Corner Radii Globally

After theme application, iterate through the theme's `corner_radius` value. CTK allows setting `corner_radius` in widget constructors. There are two approaches — pick whichever fits the existing code better:

**Approach A (preferred if widgets are created with helper methods):** Create a `themed_widget()` factory or mixin that auto-applies `corner_radius` and `border_width` from the active theme.

**Approach B (if widgets are created directly):** After loading the theme, store the values on the ThemeManager and have each view read `ThemeManager.corner_radius` during widget construction.

### Step 1.5 — Update App Root Background

In `gui/app.py`, set the root window and sidebar frame backgrounds to `bg_primary` from the active theme. Currently this likely uses CTK's default appearance mode — replace it with explicit color from the registry.

### Step 1.6 — Verify

- Launch the app
- Switch between all 6 themes in the dropdown
- Confirm every widget responds to color changes
- Confirm corner_radius differences are visible (Imperial=sharp, Feywild=round, Space=razor)
- Confirm existing functionality is unbroken (mixer, soundboard, gestures all still work)

---

## LAYER 2: Custom Fonts + Themed Icons

**Goal:** Load theme-specific fonts and swap icons per theme. Requires font files in `assets/themes/fonts/` and icon PNGs in `assets/themes/<theme>/icons/`.

### Step 2.1 — Read the Asset Structure

```bash
ls -la assets/themes/fonts/
ls -la assets/themes/imperial/icons/
ls -la assets/themes/space/icons/
```

Verify the human has placed all assets per SET 1.

### Step 2.2 — Add Font Configuration to Theme Registry

Add to each theme in `config/theme_registry.yaml`:

```yaml
  imperial:
    # ... existing colors ...
    fonts:
      display: "Cinzel Decorative"    # headers, tab labels, section titles
      display_file: "cinzel/Cinzel-Decorative-Bold.ttf"
      body: "Cinzel"                   # body text, values, controls
      body_file: "cinzel/Cinzel-Regular.ttf"
      body_bold_file: "cinzel/Cinzel-Bold.ttf"
      display_size: 16                 # pt size for display font
      body_size: 13                    # pt size for body font
      small_size: 11                   # pt size for secondary text

  blood_ritual:
    fonts:
      display: "Pirata One"
      display_file: "pirata_one/PirataOne-Regular.ttf"
      body: "Cinzel"
      body_file: "cinzel/Cinzel-Regular.ttf"
      body_bold_file: "cinzel/Cinzel-Bold.ttf"
      display_size: 17
      body_size: 13
      small_size: 11

  feywild:
    fonts:
      display: "Uncial Antiqua"
      display_file: "uncial_antiqua/UncialAntiqua-Regular.ttf"
      body: "Cormorant"
      body_file: "cormorant/Cormorant-Regular.ttf"
      body_bold_file: "cormorant/Cormorant-Bold.ttf"
      display_size: 17
      body_size: 14                   # Cormorant reads slightly small
      small_size: 12

  arcane:
    fonts:
      display: "Cinzel Decorative"
      display_file: "cinzel/Cinzel-Decorative-Bold.ttf"
      body: "Cormorant"
      body_file: "cormorant/Cormorant-Regular.ttf"
      body_bold_file: "cormorant/Cormorant-Bold.ttf"
      display_size: 16
      body_size: 14
      small_size: 12

  tavern:
    fonts:
      display: "Pirata One"
      display_file: "pirata_one/PirataOne-Regular.ttf"
      body: "Cormorant"
      body_file: "cormorant/Cormorant-Regular.ttf"
      body_bold_file: "cormorant/Cormorant-Bold.ttf"
      display_size: 17
      body_size: 14
      small_size: 12

  space:
    fonts:
      display: "Orbitron"
      display_file: "orbitron/Orbitron-Bold.ttf"
      body: "Share Tech Mono"
      body_file: "share_tech_mono/ShareTechMono-Regular.ttf"
      body_bold_file: "share_tech_mono/ShareTechMono-Regular.ttf"  # mono has no bold
      display_size: 15                # Orbitron is wide, size down slightly
      body_size: 13
      small_size: 11
```

### Step 2.3 — Implement Font Loading in ThemeManager

Add font loading to `gui/theme_manager.py`:

```python
import tkinter.font as tkfont
from pathlib import Path

class ThemeManager:
    FONTS_BASE = Path("assets/themes/fonts")

    def _load_fonts(self, theme_config):
        """Register theme fonts with tkinter and create CTkFont references."""
        fonts = theme_config.get("fonts", {})

        # Register TTF files with the OS (Windows-specific for pynput compat)
        for key in ["display_file", "body_file", "body_bold_file"]:
            filepath = self.FONTS_BASE / fonts.get(key, "")
            if filepath.exists():
                self._register_font(filepath)

        # Create CTkFont objects for use in widgets
        self._display_font = ctk.CTkFont(
            family=fonts.get("display", "Arial"),
            size=fonts.get("display_size", 16),
            weight="bold"
        )
        self._body_font = ctk.CTkFont(
            family=fonts.get("body", "Arial"),
            size=fonts.get("body_size", 13)
        )
        self._body_bold_font = ctk.CTkFont(
            family=fonts.get("body", "Arial"),
            size=fonts.get("body_size", 13),
            weight="bold"
        )
        self._small_font = ctk.CTkFont(
            family=fonts.get("body", "Arial"),
            size=fonts.get("small_size", 11)
        )

    def _register_font(self, filepath: Path):
        """Register a TTF font with the OS so tkinter can find it by family name."""
        import ctypes
        # Windows: AddFontResourceEx with FR_PRIVATE flag
        if sys.platform == "win32":
            FR_PRIVATE = 0x10
            ctypes.windll.gdi32.AddFontResourceExW(str(filepath), FR_PRIVATE, 0)
        # Linux: copy to ~/.fonts or use fontconfig
        # macOS: use CoreText (ATSFontActivateFromFileReference is deprecated)

    @property
    def display_font(self): return self._display_font
    @property
    def body_font(self): return self._body_font
    @property
    def body_bold_font(self): return self._body_bold_font
    @property
    def small_font(self): return self._small_font
```

**IMPORTANT NOTES:**
- `ctk.CTkFont` can only reference fonts that the OS knows about, so TTF registration must happen BEFORE `CTkFont()` creation
- On Windows, `AddFontResourceExW` with `FR_PRIVATE` loads fonts for the current process only — no system-wide install needed
- If font registration fails (permissions, unsupported OS), fall back to "Arial" silently — never crash
- Call `_load_fonts()` inside the theme `apply()` method, after loading the registry but before any widget creation

### Step 2.4 — Apply Fonts to Views

Every view file needs to reference `ThemeManager` fonts instead of using default fonts. The ThemeManager should be accessible to all views — the current architecture likely passes it through `app.py` or uses a singleton. Follow the existing pattern.

**Where to apply display_font (headers/titles):**
- Sidebar navigation button labels
- Tab section headers (e.g., "Scene", "Stems", "Motifs" in the mixer view)
- Dialog titles
- Theme selector label

**Where to apply body_font (controls/values):**
- Stem labels and volume values
- Soundboard card labels
- Dropdown option labels
- Slider value displays
- Status bar text
- Keyword list entries

**Where to apply body_bold_font:**
- Currently selected/active items
- Button labels
- Hotkey display text

**Where to apply small_font:**
- Secondary information (BPM display, time signature)
- Tooltip-like text
- File paths

Search each view file for `CTkFont`, `font=`, or hardcoded font strings and replace them with theme manager references.

### Step 2.5 — Implement Icon Loading

Add icon management to `gui/theme_manager.py`:

```python
from PIL import Image
import customtkinter as ctk

class ThemeManager:
    THEMES_BASE = Path("assets/themes")

    def _load_icons(self, theme_name):
        """Load all theme icons as CTkImage objects."""
        icons_dir = self.THEMES_BASE / theme_name / "icons"
        self._icons = {}

        icon_names = [
            "play", "stop", "pause",
            "volume_up", "volume_down", "volume_mute",
            "mic_on", "mic_off",
            "gesture_hand", "soundboard", "music", "effects", "keyword", "settings",
            "scene", "motif", "stem_slot"
        ]

        for name in icon_names:
            path = icons_dir / f"{name}.png"
            if path.exists():
                pil_img = Image.open(path)
                # Create CTkImage for automatic DPI scaling
                self._icons[name] = ctk.CTkImage(
                    light_image=pil_img,
                    dark_image=pil_img,
                    size=(24, 24)  # display size — adjust per usage context
                )
            else:
                self._icons[name] = None  # graceful degradation

    def get_icon(self, name, size=(24, 24)):
        """Get a themed icon by name. Returns CTkImage or None."""
        icon = self._icons.get(name)
        if icon and (size != (24, 24)):
            # Re-create at different size if needed
            # CTkImage stores the original PIL image internally
            return ctk.CTkImage(
                light_image=icon._light_image,
                dark_image=icon._dark_image,
                size=size
            )
        return icon
```

### Step 2.6 — Wire Icons into Views

Map icons to their locations in each view. For each, replace text-only buttons/labels with `image=theme_manager.get_icon("name")`:

**`gui/app.py` — Sidebar navigation:**
```python
# Before: text-only sidebar buttons
CTkButton(sidebar, text="Mixer")
# After: icon + text
CTkButton(sidebar, text="Mixer", image=self.theme_mgr.get_icon("music", (20, 20)),
          compound="left")
```

Map sidebar buttons:
- Mixer tab → `music` icon
- Gestures tab → `gesture_hand` icon
- Soundboard tab → `soundboard` icon
- Voice FX tab → `effects` icon
- Keywords tab → `keyword` icon
- Settings/Theme → `settings` icon

**`gui/adaptive_mixer_view.py` — Transport + stems:**
- Play button → `play` icon
- Stop button → `stop` icon
- Pause button → `pause` icon (if exists)
- Master volume area → `volume_up` / `volume_down` / `volume_mute` icons
- Scene selector → `scene` icon
- Motif panel header → `motif` icon
- Individual stem slots → `stem_slot` icon (small, next to stem name)

**`gui/effects_view.py` — Voice FX:**
- Mic toggle → `mic_on` / `mic_off` icons (swap on state change)

**`gui/soundboard_view.py`:**
- Tab header or panel label → `soundboard` icon

### Step 2.7 — Verify

- Launch with each theme
- Confirm fonts render correctly (display font on headers, body font on controls)
- Confirm all 17 icons appear in their correct locations
- Confirm switching themes swaps both fonts and icons
- Test that if an icon PNG is missing, the button still works (text-only fallback)
- Check font sizing — if any text is clipped, adjust the `_size` values in the registry

---

## LAYER 3: Background Textures

**Goal:** Add tileable background textures to sidebar and content panels. Requires texture PNGs in `assets/themes/<theme>/textures/`.

### Step 3.1 — Understand the Challenge

CTK frames (`CTkFrame`) do NOT natively support background images. You have two approaches:

**Approach A — Canvas-based backgrounds (recommended):**
Replace key frames with `tkinter.Canvas` widgets that tile a texture image, then place CTK widgets on top using `canvas.create_window()`.

**Approach B — Label underlay:**
Place a `CTkLabel` with an image behind each panel, sized to fill the frame. Simpler but doesn't tile naturally and needs resize handling.

**Go with Approach A** for the sidebar and main content area. Here's the pattern:

### Step 3.2 — Create a TexturedFrame Widget

Create `gui/widgets/textured_frame.py`:

```python
import tkinter as tk
from PIL import Image, ImageTk
from pathlib import Path


class TexturedFrame(tk.Canvas):
    """A tkinter Canvas that tiles a background texture and hosts CTK widgets."""

    def __init__(self, parent, texture_path=None, bg_color="#1A1A1A", **kwargs):
        super().__init__(parent, highlightthickness=0, bd=0, bg=bg_color, **kwargs)
        self._texture_path = texture_path
        self._bg_color = bg_color
        self._tile_image = None
        self._tile_photo = None  # prevent garbage collection
        self._widget_windows = []

        if texture_path and Path(texture_path).exists():
            self._tile_image = Image.open(texture_path)

        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, event):
        """Retile the texture when the frame resizes."""
        self.delete("bg_tile")
        if self._tile_image is None:
            return

        w, h = event.width, event.height
        tw, th = self._tile_image.size

        # Create a tiled image at the current size
        tiled = Image.new("RGB", (w, h))
        for x in range(0, w, tw):
            for y in range(0, h, th):
                tiled.paste(self._tile_image, (x, y))

        self._tile_photo = ImageTk.PhotoImage(tiled)
        self.create_image(0, 0, image=self._tile_photo, anchor="nw", tags="bg_tile")
        # Push texture behind all widgets
        self.tag_lower("bg_tile")

    def add_widget(self, widget, x=0, y=0, anchor="nw", **kwargs):
        """Place a widget on top of the textured background."""
        window_id = self.create_window(x, y, window=widget, anchor=anchor, **kwargs)
        self._widget_windows.append(window_id)
        return window_id
```

### Step 3.3 — Load Textures in ThemeManager

Add to `gui/theme_manager.py`:

```python
def _load_textures(self, theme_name):
    """Load texture paths for the active theme."""
    textures_dir = self.THEMES_BASE / theme_name / "textures"
    self._textures = {
        "sidebar": textures_dir / "sidebar_bg.png",
        "panel": textures_dir / "panel_bg.png",
        "header_accent": textures_dir / "header_accent.png",
    }

def get_texture_path(self, name):
    """Get the path to a texture file. Returns None if not found."""
    path = self._textures.get(name)
    return str(path) if path and path.exists() else None
```

### Step 3.4 — Apply Textures to the Sidebar

In `gui/app.py`, replace the sidebar `CTkFrame` with `TexturedFrame`:

```python
# Before:
self.sidebar = ctk.CTkFrame(self, width=200)
self.sidebar.pack(side="left", fill="y")

# After:
from gui.widgets.textured_frame import TexturedFrame

sidebar_texture = self.theme_mgr.get_texture_path("sidebar")
sidebar_bg = self.theme_mgr.get_color("bg_primary")
self.sidebar = TexturedFrame(
    self, texture_path=sidebar_texture, bg_color=sidebar_bg, width=200
)
self.sidebar.pack(side="left", fill="y")
```

Then, for each sidebar button, instead of `pack()` or `grid()`, use:
```python
self.sidebar.add_widget(button, x=10, y=offset)
```

**Alternatively**, if the sidebar uses `pack()`/`grid()` heavily and restructuring is complex, use a simpler approach: make the TexturedFrame a container and pack a transparent `CTkFrame` on top:

```python
self.sidebar_canvas = TexturedFrame(self, texture_path=sidebar_texture, bg_color=sidebar_bg)
self.sidebar_canvas.pack(side="left", fill="y")

# Transparent overlay frame for easy pack/grid layout
self.sidebar = ctk.CTkFrame(self.sidebar_canvas, fg_color="transparent", bg_color="transparent")
self.sidebar.place(relx=0, rely=0, relwidth=1, relheight=1)
# Now pack widgets into self.sidebar as before
```

### Step 3.5 — Apply Textures to Main Content Panels

Each view (mixer, soundboard, gestures, effects, keywords) has a main content frame. Apply `panel_bg.png` to these:

```python
# In each view's __init__ or create_widgets:
panel_texture = self.theme_mgr.get_texture_path("panel")
panel_bg = self.theme_mgr.get_color("bg_primary")

# Option: use the transparent overlay approach
self.content_canvas = TexturedFrame(parent, texture_path=panel_texture, bg_color=panel_bg)
self.content_canvas.pack(fill="both", expand=True)

self.content_frame = ctk.CTkFrame(self.content_canvas, fg_color="transparent")
self.content_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
# Build all widgets inside self.content_frame
```

### Step 3.6 — Apply Header Accent Strips

The `header_accent.png` is a thin horizontal decorative divider. Use it between major sections within views:

```python
def create_accent_divider(self, parent):
    """Create a themed horizontal divider using the accent texture."""
    accent_path = self.theme_mgr.get_texture_path("header_accent")
    if accent_path:
        img = Image.open(accent_path)
        # Stretch to parent width (or use a fixed width and center)
        photo = ctk.CTkImage(light_image=img, dark_image=img, size=(600, 4))
        divider = ctk.CTkLabel(parent, image=photo, text="")
        divider.pack(fill="x", pady=4)
    else:
        # Fallback: colored line using a thin frame
        divider = ctk.CTkFrame(parent, height=2,
                               fg_color=self.theme_mgr.get_color("accent"))
        divider.pack(fill="x", pady=4)
```

Place these dividers:
- Between the scene selector and stem controls in the mixer view
- Between the soundboard grid and the add/remove controls
- Between effect preset groups in the voice FX view
- As a top-of-panel decoration in each view

### Step 3.7 — Performance Considerations

- Texture tiling runs on every `<Configure>` event (resize). For performance, add a debounce: only re-tile if size changed by more than 10px since last tile.
- Cache the tiled `ImageTk.PhotoImage` — don't recreate if the size hasn't changed.
- Keep texture PNGs small (under 100KB). If they're too large, downsample on first load.

```python
def _on_resize(self, event):
    w, h = event.width, event.height
    # Debounce: skip if size hasn't changed meaningfully
    if hasattr(self, '_last_size') and abs(w - self._last_size[0]) < 10 and abs(h - self._last_size[1]) < 10:
        return
    self._last_size = (w, h)
    # ... proceed with tiling
```

### Step 3.8 — Verify

- Launch with each theme
- Confirm sidebar shows its themed texture (not a solid color)
- Confirm main content panels show their themed texture
- Confirm accent dividers appear between sections
- Confirm all text and controls are readable over the textures (textures should be VERY subtle)
- Confirm resizing the window re-tiles correctly without flicker
- Confirm themes without textures (e.g., if a file is missing) fall back gracefully to solid colors
- Performance: confirm no lag when resizing

---

## LAYER COMPLETION CHECKLIST

### After Layer 1:
- [ ] 6 themes appear in dropdown with narrative names
- [ ] All colors apply correctly to all widget types
- [ ] Corner radii differ visibly between themes
- [ ] Theme persists across app restart
- [ ] User custom theme editor still works

### After Layer 2:
- [ ] Display fonts appear on headers/titles (visibly different between themes)
- [ ] Body fonts appear on all controls/values
- [ ] All 17 icons appear in correct locations
- [ ] Icons swap when switching themes
- [ ] Missing font/icon = graceful fallback to defaults, no crash
- [ ] Font rendering is crisp (no blur, no clipping)

### After Layer 3:
- [ ] Sidebar has visible background texture
- [ ] Content panels have visible background texture
- [ ] Accent dividers appear between sections
- [ ] Textures are subtle enough that all text/controls remain readable
- [ ] Window resize doesn't cause flicker or lag
- [ ] Missing texture = solid color fallback, no crash
- [ ] App startup time hasn't noticeably increased

---

## THEME-SWITCHING ARCHITECTURE NOTE

When the user switches themes at runtime, the app needs to either:

**Option A — Soft reload (preferred if CTK supports it):**
Re-call `set_default_color_theme()`, reload fonts/icons/textures, and call `configure()` on all existing widgets to update colors. This avoids destroying/recreating widgets but requires every view to expose an `apply_theme()` method.

**Option B — Full reconstruction:**
Destroy and rebuild all views. Simpler to implement but loses UI state (scroll positions, selected items, etc.). If the current code already does this, keep it.

Check how the current theme switcher works and match the pattern. If it already reconstructs widgets, Layer 2 and 3 changes will automatically take effect on theme switch. If it only calls `set_default_color_theme()`, you'll need to add `apply_theme()` methods.
