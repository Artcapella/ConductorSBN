"""
ConductorSBN – Theme Manager
Provides a full asset-driven theme engine: color palettes, corner radii,
custom fonts, themed icons, and background textures — all loaded from
config/theme_registry.yaml and assets/themes/<theme>/.

User custom themes (accent-based) are stored separately and still work.
"""

import ctypes
import json
import os
import sys
import tempfile
from pathlib import Path
from tkinter import colorchooser
from typing import Callable, Optional

import customtkinter as ctk
import yaml

try:
    from PIL import Image
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False


# ── Paths ─────────────────────────────────────────────────────────────────────

CONFIG_DIR       = "config/themes"
REGISTRY_PATH    = "config/theme_registry.yaml"
USER_THEMES_PATH = os.path.join(CONFIG_DIR, "user_themes.yaml")
PREF_PATH        = os.path.join(CONFIG_DIR, "preferences.yaml")
FONTS_BASE       = Path("assets/textures/fonts")
TEXTURES_DIR     = Path("assets/textures")
_TEXTURE_EXTS    = {".png", ".jpg", ".jpeg"}

# Sentinel stored in prefs meaning "explicitly disabled for this slot"
_TEXTURE_DISABLED = "__disabled__"


# ── Registry loader ───────────────────────────────────────────────────────────

def _load_registry() -> dict:
    """Load theme_registry.yaml. Returns empty dict on failure."""
    try:
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception as e:
        print(f"[ThemeManager] Could not load theme registry: {e}")
        return {}


# ── Legacy accent-based themes (kept for backward compat + user editor) ───────

_LEGACY_THEMES: dict[str, dict] = {
    "Steel Blue · Dark": {
        "appearance": "dark",
        "accent": "#1565c0",
        "accent_hover": "#0d47a1",
        "accent_light": "#3B8ED0",
        "success": "#2e7d32",
        "success_hover": "#1b5e20",
        "danger": "#c62828",
        "danger_hover": "#b71c1c",
    },
    "Steel Blue · Light": {
        "appearance": "light",
        "accent": "#1565c0",
        "accent_hover": "#0d47a1",
        "accent_light": "#5ba3e0",
        "success": "#2e7d32",
        "success_hover": "#1b5e20",
        "danger": "#c62828",
        "danger_hover": "#b71c1c",
    },
    "Forest · Dark": {
        "appearance": "dark",
        "accent": "#1b5e20",
        "accent_hover": "#0a3a00",
        "accent_light": "#4caf50",
        "success": "#2e7d32",
        "success_hover": "#1b5e20",
        "danger": "#c62828",
        "danger_hover": "#b71c1c",
    },
    "Forest · Light": {
        "appearance": "light",
        "accent": "#1b5e20",
        "accent_hover": "#0a3a00",
        "accent_light": "#4caf50",
        "success": "#2e7d32",
        "success_hover": "#1b5e20",
        "danger": "#c62828",
        "danger_hover": "#b71c1c",
    },
    "Crimson · Dark": {
        "appearance": "dark",
        "accent": "#b71c1c",
        "accent_hover": "#7f0000",
        "accent_light": "#ef5350",
        "success": "#2e7d32",
        "success_hover": "#1b5e20",
        "danger": "#c62828",
        "danger_hover": "#b71c1c",
    },
    "Amethyst · Dark": {
        "appearance": "dark",
        "accent": "#4a148c",
        "accent_hover": "#2d0059",
        "accent_light": "#ab47bc",
        "success": "#2e7d32",
        "success_hover": "#1b5e20",
        "danger": "#c62828",
        "danger_hover": "#b71c1c",
    },
    "Sunset · Dark": {
        "appearance": "dark",
        "accent": "#e65100",
        "accent_hover": "#bf360c",
        "accent_light": "#ff8a65",
        "success": "#2e7d32",
        "success_hover": "#1b5e20",
        "danger": "#c62828",
        "danger_hover": "#b71c1c",
    },
    "Monochrome · Dark": {
        "appearance": "dark",
        "accent": "#424242",
        "accent_hover": "#212121",
        "accent_light": "#9e9e9e",
        "success": "#2e7d32",
        "success_hover": "#1b5e20",
        "danger": "#c62828",
        "danger_hover": "#b71c1c",
    },
    "Monochrome · Light": {
        "appearance": "light",
        "accent": "#424242",
        "accent_hover": "#212121",
        "accent_light": "#9e9e9e",
        "success": "#2e7d32",
        "success_hover": "#1b5e20",
        "danger": "#c62828",
        "danger_hover": "#b71c1c",
    },
}


# ── CTK JSON builders ─────────────────────────────────────────────────────────

def _build_ctk_json_from_registry(theme_cfg: dict) -> dict:
    """Build a complete CTK color theme dict from a registry theme config."""
    c = theme_cfg.get("colors", {})
    cr = theme_cfg.get("corner_radius", 6)
    bw = theme_cfg.get("border_width", 1)

    acc   = c.get("accent", "#1565c0")
    hover = c.get("accent_hover", "#0d47a1")
    bg1   = c.get("bg_primary",   "#1A1A1A")
    bg2   = c.get("bg_secondary", "#2A2318")
    bg3   = c.get("bg_tertiary",  "#3D3424")
    fg1   = c.get("fg_primary",   "#E8D5A3")
    bord  = c.get("border",       "#5C4A2A")
    sfill = c.get("slider_fill",  acc)
    strack= c.get("slider_track", bg3)
    bfg   = c.get("button_fg",    "#1A1A1A")

    return {
        "CTkFont": {
            "macOS":   {"family": "SF Display", "size": 13, "weight": "normal"},
            "Windows": {"family": "Roboto",      "size": 13, "weight": "normal"},
            "Linux":   {"family": "Roboto",      "size": 13, "weight": "normal"},
        },
        "CTk": {
            "fg_color": [bg1, bg1],
        },
        "CTkToplevel": {
            "fg_color": [bg1, bg1],
        },
        "CTkFrame": {
            "corner_radius": cr,
            "border_width": bw,
            "fg_color": [bg2, bg2],
            "top_fg_color": [bg3, bg3],
            "border_color": [bord, bord],
        },
        "CTkButton": {
            "corner_radius": cr,
            "border_width": bw,
            "fg_color": [acc, acc],
            "hover_color": [hover, hover],
            "border_color": [bord, bord],
            "text_color": [bfg, bfg],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkLabel": {
            "corner_radius": 0,
            "fg_color": "transparent",
            "text_color": [fg1, fg1],
        },
        "CTkEntry": {
            "corner_radius": cr,
            "border_width": bw,
            "fg_color": [bg3, bg3],
            "border_color": [bord, bord],
            "text_color": [fg1, fg1],
            "placeholder_text_color": ["gray52", "gray62"],
        },
        "CTkCheckBox": {
            "corner_radius": cr,
            "border_width": 3,
            "fg_color": [acc, acc],
            "border_color": [bord, bord],
            "hover_color": [hover, hover],
            "checkmark_color": [bfg, bfg],
            "text_color": [fg1, fg1],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkSwitch": {
            "corner_radius": 1000,
            "border_width": 3,
            "button_length": 0,
            "fg_color": [strack, strack],
            "progress_color": [acc, acc],
            "button_color": [fg1, fg1],
            "button_hover_color": ["gray80", "gray80"],
            "text_color": [fg1, fg1],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkRadioButton": {
            "corner_radius": 1000,
            "border_width_checked": 6,
            "border_width_unchecked": 3,
            "fg_color": [acc, acc],
            "border_color": [bord, bord],
            "hover_color": [hover, hover],
            "text_color": [fg1, fg1],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkProgressBar": {
            "corner_radius": 1000,
            "border_width": 0,
            "fg_color": [strack, strack],
            "progress_color": [sfill, sfill],
            "border_color": [bord, bord],
        },
        "CTkSlider": {
            "corner_radius": 1000,
            "button_corner_radius": 1000,
            "border_width": 6,
            "button_length": 0,
            "fg_color": [strack, strack],
            "progress_color": [sfill, sfill],
            "button_color": [acc, acc],
            "button_hover_color": [hover, hover],
        },
        "CTkOptionMenu": {
            "corner_radius": cr,
            "fg_color": [bg3, bg3],
            "button_color": [acc, acc],
            "button_hover_color": [hover, hover],
            "text_color": [fg1, fg1],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkComboBox": {
            "corner_radius": cr,
            "border_width": bw,
            "fg_color": [bg3, bg3],
            "border_color": [bord, bord],
            "button_color": [acc, acc],
            "button_hover_color": [hover, hover],
            "text_color": [fg1, fg1],
            "text_color_disabled": ["gray50", "gray45"],
        },
        "CTkScrollbar": {
            "corner_radius": 1000,
            "border_spacing": 4,
            "fg_color": "transparent",
            "button_color": [bord, bord],
            "button_hover_color": [acc, acc],
        },
        "CTkSegmentedButton": {
            "corner_radius": cr,
            "border_width": bw,
            "fg_color": [bg3, bg3],
            "selected_color": [acc, acc],
            "selected_hover_color": [hover, hover],
            "unselected_color": [bg3, bg3],
            "unselected_hover_color": [bg2, bg2],
            "text_color": [fg1, fg1],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkTextbox": {
            "corner_radius": cr,
            "border_width": bw,
            "fg_color": [bg3, bg3],
            "border_color": [bord, bord],
            "text_color": [fg1, fg1],
            "scrollbar_button_color": [bord, bord],
            "scrollbar_button_hover_color": [acc, acc],
        },
        "CTkScrollableFrame": {
            "label_fg_color": [bg2, bg2],
        },
        "DropdownMenu": {
            "fg_color": [bg2, bg2],
            "hover_color": [bg3, bg3],
            "text_color": [fg1, fg1],
        },
    }


def _build_ctk_json_legacy(palette: dict) -> dict:
    """Build CTK theme JSON from the old accent-based palette format."""
    dark_acc   = palette["accent"]
    dark_hover = palette["accent_hover"]
    light_acc  = palette.get("accent_light", palette["accent"])
    light_hover= palette.get("accent_hover", palette["accent_hover"])

    return {
        "CTkFont": {
            "macOS":   {"family": "SF Display", "size": 13, "weight": "normal"},
            "Windows": {"family": "Roboto",      "size": 13, "weight": "normal"},
            "Linux":   {"family": "Roboto",      "size": 13, "weight": "normal"},
        },
        "CTk":         {"fg_color": ["gray92", "gray14"]},
        "CTkToplevel": {"fg_color": ["gray92", "gray14"]},
        "CTkFrame": {
            "corner_radius": 6, "border_width": 0,
            "fg_color": ["gray86", "gray17"],
            "top_fg_color": ["gray81", "gray20"],
            "border_color": ["gray65", "gray28"],
        },
        "CTkButton": {
            "corner_radius": 6, "border_width": 0,
            "fg_color": [light_acc, dark_acc],
            "hover_color": [light_hover, dark_hover],
            "border_color": ["#3E454A", "#949A9F"],
            "text_color": ["#DCE4EE", "#DCE4EE"],
            "text_color_disabled": ["gray74", "gray60"],
        },
        "CTkLabel": {
            "corner_radius": 0,
            "fg_color": "transparent",
            "text_color": ["gray10", "#DCE4EE"],
        },
        "CTkEntry": {
            "corner_radius": 6, "border_width": 2,
            "fg_color": ["#F9F9FA", "#343638"],
            "border_color": ["#979DA2", "#565B5E"],
            "text_color": ["gray10", "#DCE4EE"],
            "placeholder_text_color": ["gray52", "gray62"],
        },
        "CTkCheckBox": {
            "corner_radius": 6, "border_width": 3,
            "fg_color": [light_acc, dark_acc],
            "border_color": ["#3E454A", "#949A9F"],
            "hover_color": [light_acc, dark_acc],
            "checkmark_color": ["#DCE4EE", "gray90"],
            "text_color": ["gray10", "#DCE4EE"],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkSwitch": {
            "corner_radius": 1000, "border_width": 3, "button_length": 0,
            "fg_color": ["#939BA2", "#4A4D50"],
            "progress_color": [light_acc, dark_acc],
            "button_color": ["gray36", "#D5D9DE"],
            "button_hover_color": ["gray20", "gray100"],
            "text_color": ["gray10", "#DCE4EE"],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkRadioButton": {
            "corner_radius": 1000,
            "border_width_checked": 6, "border_width_unchecked": 3,
            "fg_color": [light_acc, dark_acc],
            "border_color": ["#3E454A", "#949A9F"],
            "hover_color": [light_hover, dark_hover],
            "text_color": ["gray10", "#DCE4EE"],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkProgressBar": {
            "corner_radius": 1000, "border_width": 0,
            "fg_color": ["#939BA2", "#4A4D50"],
            "progress_color": [light_acc, dark_acc],
            "border_color": ["gray", "gray"],
        },
        "CTkSlider": {
            "corner_radius": 1000, "button_corner_radius": 1000,
            "border_width": 6, "button_length": 0,
            "fg_color": ["#939BA2", "#4A4D50"],
            "progress_color": ["gray40", "#AAB0B5"],
            "button_color": [light_acc, dark_acc],
            "button_hover_color": [light_hover, dark_hover],
        },
        "CTkOptionMenu": {
            "corner_radius": 6,
            "fg_color": [light_acc, dark_acc],
            "button_color": [light_hover, dark_hover],
            "button_hover_color": [light_hover, dark_hover],
            "text_color": ["#DCE4EE", "#DCE4EE"],
            "text_color_disabled": ["gray74", "gray60"],
        },
        "CTkComboBox": {
            "corner_radius": 6, "border_width": 2,
            "fg_color": ["#F9F9FA", "#343638"],
            "border_color": ["#979DA2", "#565B5E"],
            "button_color": ["#979DA2", "#565B5E"],
            "button_hover_color": ["#6E7174", "#7A848D"],
            "text_color": ["gray10", "#DCE4EE"],
            "text_color_disabled": ["gray50", "gray45"],
        },
        "CTkScrollbar": {
            "corner_radius": 1000, "border_spacing": 4,
            "fg_color": "transparent",
            "button_color": ["gray55", "gray41"],
            "button_hover_color": ["gray40", "gray53"],
        },
        "CTkSegmentedButton": {
            "corner_radius": 6, "border_width": 2,
            "fg_color": ["#979DA2", "gray29"],
            "selected_color": [light_acc, dark_acc],
            "selected_hover_color": [light_hover, dark_hover],
            "unselected_color": ["#979DA2", "gray29"],
            "unselected_hover_color": ["gray70", "gray41"],
            "text_color": ["#DCE4EE", "#DCE4EE"],
            "text_color_disabled": ["gray74", "gray60"],
        },
        "CTkTextbox": {
            "corner_radius": 6, "border_width": 0,
            "fg_color": ["#F9F9FA", "#1D1E1E"],
            "border_color": ["#979DA2", "#565B5E"],
            "text_color": ["gray10", "#DCE4EE"],
            "scrollbar_button_color": ["gray55", "gray41"],
            "scrollbar_button_hover_color": ["gray40", "gray53"],
        },
        "CTkScrollableFrame": {"label_fg_color": ["gray78", "gray23"]},
        "DropdownMenu": {
            "fg_color": ["gray90", "gray20"],
            "hover_color": ["gray75", "gray28"],
            "text_color": ["gray10", "gray90"],
        },
    }


# ── Icon name → kenney filename mapping ───────────────────────────────────────

_ICON_MAP = {
    # Sidebar nav
    "keyword":    "star.png",
    "soundboard": "menuGrid.png",
    "gesture":    "singleplayer.png",
    "effects":    "audioOn.png",
    "music":      "musicOn.png",
    "settings":   "gear.png",
    # Playback transport
    "play":       "forward.png",
    "stop":       "stop.png",
    "pause":      "pause.png",
    "next":       "next.png",
    "previous":   "previous.png",
    # Volume
    "volume_up":  "audioOn.png",
    "volume_mute":"audioOff.png",
    # Misc
    "mic_on":     "audioOn.png",
    "mic_off":    "audioOff.png",
    "scene":      "leaderboardsSimple.png",
    "motif":      "musicOn.png",
    "stem_slot":  "barsVertical.png",
    "mixer":      "barsVertical.png",
}


# ── ThemeManager ──────────────────────────────────────────────────────────────

class ThemeManager:
    """
    Manages narrative + legacy themes for ConductorSBN.

    Narrative themes are loaded from config/theme_registry.yaml.
    Legacy accent-based themes are kept for backward compat and
    the user custom theme editor.
    """

    def __init__(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)

        # Load registry
        self._registry = _load_registry()
        self._registry_themes: dict[str, dict] = self._registry.get("themes", {})
        self._icons_base = Path(self._registry.get(
            "icons_base",
            "assets/textures/icons/kenney_game-icons/PNG/White/1x"
        ))

        # Load user themes
        self._user_themes: dict[str, dict] = {}
        self._load_user_themes()

        # Font objects (created after apply())
        self._display_font:   Optional[ctk.CTkFont] = None
        self._body_font:      Optional[ctk.CTkFont] = None
        self._body_bold_font: Optional[ctk.CTkFont] = None
        self._small_font:     Optional[ctk.CTkFont] = None

        # Icons cache
        self._icons: dict[str, object] = {}

        # Texture paths cache (resolved, ready for get_texture_path)
        self._textures: dict[str, Optional[str]] = {}

        # Per-theme texture preferences: {"Imperial": {"enabled": True, "overrides": {...}}, ...}
        self._texture_prefs: dict = {}
        self._load_texture_prefs()

        # Current theme name
        self._current_name: str = self.load_saved_theme_name()
        self._current_cfg:  dict = {}  # full registry config if narrative theme

    # ── Persistence ───────────────────────────────────────────────

    def _load_user_themes(self):
        try:
            with open(USER_THEMES_PATH, "r") as f:
                data = yaml.safe_load(f) or {}
            self._user_themes = data.get("themes", {})
        except Exception:
            self._user_themes = {}

    def _save_user_themes(self):
        try:
            with open(USER_THEMES_PATH, "w") as f:
                yaml.dump({"themes": self._user_themes}, f, default_flow_style=False)
        except Exception as e:
            print(f"[ThemeManager] Could not save user themes: {e}")

    # ── Texture preferences ───────────────────────────────────────

    def _load_texture_prefs(self):
        try:
            with open(PREF_PATH, "r") as f:
                data = yaml.safe_load(f) or {}
            self._texture_prefs = data.get("texture_settings", {})
        except Exception:
            self._texture_prefs = {}

    def _save_texture_prefs(self):
        try:
            try:
                with open(PREF_PATH, "r") as f:
                    data = yaml.safe_load(f) or {}
            except Exception:
                data = {}
            data["texture_settings"] = self._texture_prefs
            with open(PREF_PATH, "w") as f:
                yaml.dump(data, f, default_flow_style=False)
        except Exception as e:
            print(f"[ThemeManager] Could not save texture prefs: {e}")

    def textures_enabled_for(self, theme_name: str) -> bool:
        """Whether textures are enabled for the given theme name."""
        return self._texture_prefs.get(theme_name, {}).get("enabled", True)

    def get_texture_overrides_for(self, theme_name: str) -> dict:
        """Return the per-slot override dict for theme_name (may be empty)."""
        return self._texture_prefs.get(theme_name, {}).get("overrides", {})

    def save_texture_settings(
        self, theme_name: str, enabled: bool, slot_overrides: dict
    ):
        """
        Persist texture enable flag and per-slot path overrides for a theme.
        slot_overrides = {"sidebar": val, "panel": val, "header_accent": val}
        where val is:
          ""            → use theme default (no override)
          _TEXTURE_DISABLED → slot is explicitly off
          "path/to/tex" → use this specific file
        """
        self._texture_prefs[theme_name] = {
            "enabled": enabled,
            "overrides": {k: v for k, v in slot_overrides.items() if v},
        }
        self._save_texture_prefs()
        if theme_name == self._current_name:
            self._load_textures(self._current_cfg)

    def get_available_textures(self) -> list:
        """
        Return [(display_name, path_str), ...] for every image file in
        assets/textures (top-level only).  First entry is always ("None", "").
        """
        result = [("None", "")]
        if TEXTURES_DIR.exists():
            for p in sorted(TEXTURES_DIR.iterdir()):
                if p.is_file() and p.suffix.lower() in _TEXTURE_EXTS:
                    result.append((p.name, str(p).replace("\\", "/")))
        return result

    def load_saved_theme_name(self) -> str:
        try:
            with open(PREF_PATH, "r") as f:
                data = yaml.safe_load(f) or {}
            name = data.get("theme", "Imperial")
            if name in self.all_names():
                return name
        except Exception:
            pass
        # Default to first narrative theme
        names = self.all_names()
        return names[0] if names else "Imperial"

    def save_theme_preference(self, name: str):
        try:
            try:
                with open(PREF_PATH, "r") as f:
                    data = yaml.safe_load(f) or {}
            except Exception:
                data = {}
            data["theme"] = name
            with open(PREF_PATH, "w") as f:
                yaml.dump(data, f, default_flow_style=False)
        except Exception as e:
            print(f"[ThemeManager] Could not save preference: {e}")

    # ── Theme access ──────────────────────────────────────────────

    def all_names(self) -> list[str]:
        """Narrative themes first, then legacy, then user themes."""
        narrative = [cfg.get("display_name", k)
                     for k, cfg in self._registry_themes.items()]
        legacy    = list(_LEGACY_THEMES.keys())
        user      = list(self._user_themes.keys())
        return narrative + legacy + user

    def _resolve_name(self, display_name: str) -> tuple[str, str]:
        """
        Given a display name, return (source, key) where source is
        'registry', 'legacy', or 'user' and key is the dict key.
        """
        for k, cfg in self._registry_themes.items():
            if cfg.get("display_name", k) == display_name or k == display_name:
                return ("registry", k)
        if display_name in _LEGACY_THEMES:
            return ("legacy", display_name)
        if display_name in self._user_themes:
            return ("user", display_name)
        return ("legacy", "Steel Blue · Dark")

    def get_palette(self) -> dict:
        """Return the current theme's color dict (for theme editor compat)."""
        src, key = self._resolve_name(self._current_name)
        if src == "registry":
            cfg = self._registry_themes[key]
            c = cfg.get("colors", {})
            # Convert to legacy-compatible format for the editor
            return {
                "appearance": "dark",
                "accent": c.get("accent", "#1565c0"),
                "accent_hover": c.get("accent_hover", "#0d47a1"),
                "accent_light": c.get("accent", "#3B8ED0"),
                "success": c.get("success", "#2e7d32"),
                "success_hover": c.get("success", "#1b5e20"),
                "danger": c.get("danger", "#c62828"),
                "danger_hover": c.get("danger", "#b71c1c"),
            }
        elif src == "user":
            return self._user_themes[key]
        return _LEGACY_THEMES.get(key, _LEGACY_THEMES["Steel Blue · Dark"])

    def get_color(self, key: str, fallback: str = "#888888") -> str:
        """Get a color from the current registry theme. Falls back for legacy themes."""
        if self._current_cfg:
            return self._current_cfg.get("colors", {}).get(key, fallback)
        return fallback

    def get_corner_radius(self) -> int:
        return self._current_cfg.get("corner_radius", 6) if self._current_cfg else 6

    def get_border_width(self) -> int:
        return self._current_cfg.get("border_width", 1) if self._current_cfg else 1

    def is_narrative_theme(self) -> bool:
        return bool(self._current_cfg)

    def save_custom_theme(self, name: str, palette: dict):
        self._user_themes[name] = palette
        self._save_user_themes()

    def delete_custom_theme(self, name: str):
        if name in self._user_themes:
            del self._user_themes[name]
            self._save_user_themes()

    # ── Apply theme ───────────────────────────────────────────────

    def apply(self, theme_name: str):
        """Apply a named theme. Call BEFORE widget creation for full effect."""
        src, key = self._resolve_name(theme_name)

        if src == "registry":
            cfg = self._registry_themes[key]
            self._current_name = theme_name
            self._current_cfg  = cfg
            ctk.set_appearance_mode("dark")
            theme_json = _build_ctk_json_from_registry(cfg)
        elif src == "user":
            palette = self._user_themes[key]
            self._current_name = theme_name
            self._current_cfg  = {}
            ctk.set_appearance_mode(palette.get("appearance", "dark"))
            theme_json = _build_ctk_json_legacy(palette)
        else:
            palette = _LEGACY_THEMES.get(key, _LEGACY_THEMES["Steel Blue · Dark"])
            self._current_name = theme_name
            self._current_cfg  = {}
            ctk.set_appearance_mode(palette.get("appearance", "dark"))
            theme_json = _build_ctk_json_legacy(palette)

        # Write to temp file and apply
        try:
            fd, path = tempfile.mkstemp(suffix=".json", prefix="ctk_theme_")
            with os.fdopen(fd, "w") as f:
                json.dump(theme_json, f, indent=2)
            ctk.set_default_color_theme(path)
        except Exception as e:
            print(f"[ThemeManager] Could not apply CTK theme: {e}")

        # Load fonts and icons (requires CTk root to exist for CTkFont/CTkImage)
        try:
            self._load_fonts(self._current_cfg)
            self._load_icons()
            self._load_textures(self._current_cfg)
        except Exception as e:
            print(f"[ThemeManager] Asset loading error: {e}")

    # ── Font loading ──────────────────────────────────────────────

    def _register_ttf(self, filepath: Path):
        """Register a TTF font file with the OS (Windows only, private to process)."""
        if not filepath.exists():
            return
        if sys.platform == "win32":
            try:
                FR_PRIVATE = 0x10
                ctypes.windll.gdi32.AddFontResourceExW(str(filepath), FR_PRIVATE, 0)
            except Exception as e:
                print(f"[ThemeManager] Font registration failed for {filepath.name}: {e}")

    def _load_fonts(self, theme_cfg: dict):
        fonts = theme_cfg.get("fonts", {}) if theme_cfg else {}

        for file_key in ["display_file", "body_file", "body_bold_file"]:
            rel = fonts.get(file_key, "")
            if rel:
                self._register_ttf(FONTS_BASE / rel)

        display_family = fonts.get("display", "Arial")
        body_family    = fonts.get("body", "Arial")
        disp_size      = fonts.get("display_size", 16)
        body_size      = fonts.get("body_size", 13)
        small_size     = fonts.get("small_size", 11)

        try:
            self._display_font   = ctk.CTkFont(family=display_family, size=disp_size, weight="bold")
            self._body_font      = ctk.CTkFont(family=body_family,    size=body_size)
            self._body_bold_font = ctk.CTkFont(family=body_family,    size=body_size, weight="bold")
            self._small_font     = ctk.CTkFont(family=body_family,    size=small_size)
        except Exception as e:
            print(f"[ThemeManager] CTkFont creation failed, using defaults: {e}")
            self._display_font   = ctk.CTkFont(size=disp_size,  weight="bold")
            self._body_font      = ctk.CTkFont(size=body_size)
            self._body_bold_font = ctk.CTkFont(size=body_size,  weight="bold")
            self._small_font     = ctk.CTkFont(size=small_size)

    @property
    def display_font(self) -> Optional[ctk.CTkFont]:
        return self._display_font

    @property
    def body_font(self) -> Optional[ctk.CTkFont]:
        return self._body_font

    @property
    def body_bold_font(self) -> Optional[ctk.CTkFont]:
        return self._body_bold_font

    @property
    def small_font(self) -> Optional[ctk.CTkFont]:
        return self._small_font

    # ── Icon loading ──────────────────────────────────────────────

    def _load_icons(self):
        if not _HAS_PIL:
            self._icons = {}
            return

        self._icons = {}
        for name, filename in _ICON_MAP.items():
            path = self._icons_base / filename
            if path.exists():
                try:
                    pil_img = Image.open(path).convert("RGBA")
                    self._icons[name] = ctk.CTkImage(
                        light_image=pil_img,
                        dark_image=pil_img,
                        size=(20, 20),
                    )
                except Exception as e:
                    print(f"[ThemeManager] Icon load failed ({filename}): {e}")
                    self._icons[name] = None
            else:
                self._icons[name] = None

    def get_icon(self, name: str, size: tuple = (20, 20)) -> Optional[object]:
        """Get a themed CTkImage icon by name, or None for graceful degradation."""
        if not _HAS_PIL:
            return None
        icon = self._icons.get(name)
        if icon is None:
            return None
        # Re-size if different from default 20x20
        if size != (20, 20):
            try:
                return ctk.CTkImage(
                    light_image=icon._light_image,
                    dark_image=icon._dark_image,
                    size=size,
                )
            except Exception:
                return icon
        return icon

    # ── Texture loading ───────────────────────────────────────────

    def _load_textures(self, theme_cfg: dict):
        # Theme-registry defaults
        defaults = {}
        if theme_cfg:
            t = theme_cfg.get("textures", {})
            defaults = {
                "sidebar":       t.get("sidebar"),
                "panel":         t.get("panel"),
                "header_accent": t.get("header_accent"),
            }

        # User preferences for the current theme
        prefs = self._texture_prefs.get(self._current_name, {})
        if not prefs.get("enabled", True):
            self._textures = {"sidebar": None, "panel": None, "header_accent": None}
            return

        overrides = prefs.get("overrides", {})
        self._textures = {}
        for slot in ("sidebar", "panel", "header_accent"):
            override = overrides.get(slot, "")
            if override == _TEXTURE_DISABLED:
                self._textures[slot] = None
            elif override:
                self._textures[slot] = override
            else:
                self._textures[slot] = defaults.get(slot)

    def get_texture_path(self, name: str) -> Optional[str]:
        """Return path string for a texture, or None if not set / file missing."""
        path = self._textures.get(name)
        if path and Path(path).exists():
            return path
        return None


# ── Module-level singleton ────────────────────────────────────────────────────

_INSTANCE: Optional[ThemeManager] = None


def get_theme_manager() -> ThemeManager:
    """Return the global ThemeManager singleton (creates it if needed)."""
    global _INSTANCE
    if _INSTANCE is None:
        _INSTANCE = ThemeManager()
    return _INSTANCE


def set_theme_manager(instance: ThemeManager):
    """Register the app-level ThemeManager as the global singleton."""
    global _INSTANCE
    _INSTANCE = instance


# ── Theme editor dialog ───────────────────────────────────────────────────────

def open_theme_editor(
    parent,
    theme_manager: ThemeManager,
    on_apply: Callable[[str], None],
):
    """Open a CTkToplevel dialog for creating/editing custom themes."""
    dlg = ctk.CTkToplevel(parent)
    dlg.title("Theme Editor")
    dlg.geometry("500x780")
    dlg.resizable(False, True)
    dlg.grab_set()
    dlg.focus_set()
    dlg.grid_columnconfigure(0, weight=1)

    all_themes = {**_LEGACY_THEMES, **theme_manager._user_themes}
    current_palette = dict(theme_manager.get_palette())
    work_palette: dict = dict(current_palette)

    COLOR_KEYS = [
        ("accent",        "Accent"),
        ("accent_hover",  "Accent Hover"),
        ("accent_light",  "Accent Light"),
        ("success",       "Success"),
        ("success_hover", "Success Hover"),
        ("danger",        "Danger"),
        ("danger_hover",  "Danger Hover"),
    ]

    swatch_btns: dict[str, ctk.CTkButton] = {}

    # Title
    ctk.CTkLabel(
        dlg, text="Theme Editor",
        font=ctk.CTkFont(size=15, weight="bold"),
    ).grid(row=0, column=0, padx=20, pady=(16, 4), sticky="w")

    # Base theme picker
    base_frame = ctk.CTkFrame(dlg, fg_color="transparent")
    base_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))
    base_frame.grid_columnconfigure(1, weight=1)

    ctk.CTkLabel(base_frame, text="Base theme:", font=ctk.CTkFont(size=12)).grid(
        row=0, column=0, padx=(0, 8))

    base_var = ctk.StringVar(value=theme_manager._current_name)
    # Only legacy + user themes are editable via the color picker
    editable_names = list(_LEGACY_THEMES.keys()) + list(theme_manager._user_themes.keys())
    base_menu = ctk.CTkOptionMenu(
        base_frame, values=editable_names, variable=base_var, width=260,
    )
    base_menu.grid(row=0, column=1, sticky="ew")

    # Appearance mode
    appear_frame = ctk.CTkFrame(dlg, fg_color="transparent")
    appear_frame.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
    appear_frame.grid_columnconfigure(1, weight=1)

    ctk.CTkLabel(appear_frame, text="Appearance:", font=ctk.CTkFont(size=12)).grid(
        row=0, column=0, padx=(0, 8))

    appear_var = ctk.StringVar(value=work_palette.get("appearance", "dark"))
    ctk.CTkSegmentedButton(
        appear_frame, values=["dark", "light"], variable=appear_var, width=200,
    ).grid(row=0, column=1, sticky="w")

    # Color swatches
    swatches_frame = ctk.CTkFrame(dlg, corner_radius=8)
    swatches_frame.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 8))
    swatches_frame.grid_columnconfigure(1, weight=1)

    ctk.CTkLabel(
        swatches_frame, text="Colors",
        font=ctk.CTkFont(size=12, weight="bold"),
    ).grid(row=0, column=0, columnspan=3, padx=12, pady=(8, 4), sticky="w")

    def _pick_color(key: str):
        current_hex = work_palette.get(key, "#1565c0")
        result = colorchooser.askcolor(color=current_hex, title=f"Choose {key}")
        if result and result[1]:
            work_palette[key] = result[1]
            _refresh_swatches()

    def _refresh_swatches():
        for key, btn in swatch_btns.items():
            color = work_palette.get(key, "#888888")
            try:
                btn.configure(fg_color=color, hover_color=color, text=color.upper())
            except Exception:
                pass

    for i, (key, label) in enumerate(COLOR_KEYS):
        ctk.CTkLabel(
            swatches_frame, text=label,
            font=ctk.CTkFont(size=11), anchor="w", width=110,
        ).grid(row=i + 1, column=0, padx=(12, 6), pady=3, sticky="w")

        color = work_palette.get(key, "#1565c0")
        btn = ctk.CTkButton(
            swatches_frame, text=color.upper(),
            font=ctk.CTkFont(size=10),
            fg_color=color, hover_color=color,
            width=140, height=26,
            command=lambda k=key: _pick_color(k),
        )
        btn.grid(row=i + 1, column=1, padx=6, pady=3, sticky="w")
        swatch_btns[key] = btn

    # ── Texture Settings ──────────────────────────────────────────────────────
    tex_outer = ctk.CTkFrame(dlg, corner_radius=8)
    tex_outer.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 8))
    tex_outer.grid_columnconfigure(0, weight=0)
    tex_outer.grid_columnconfigure(1, weight=1)
    tex_outer.grid_columnconfigure(2, weight=0)

    ctk.CTkLabel(
        tex_outer, text="Textures",
        font=ctk.CTkFont(size=12, weight="bold"),
    ).grid(row=0, column=0, columnspan=3, padx=12, pady=(8, 2), sticky="w")

    ctk.CTkLabel(
        tex_outer,
        text=f"Active theme: {theme_manager._current_name}",
        font=ctk.CTkFont(size=10), text_color="gray55",
    ).grid(row=1, column=0, columnspan=3, padx=12, pady=(0, 6), sticky="w")

    _active_theme = theme_manager._current_name
    tex_enabled_var = ctk.BooleanVar(
        value=theme_manager.textures_enabled_for(_active_theme)
    )
    ctk.CTkSwitch(
        tex_outer, text="Enable textures for this theme",
        variable=tex_enabled_var, onvalue=True, offvalue=False,
    ).grid(row=2, column=0, columnspan=3, padx=12, pady=(0, 8), sticky="w")

    # Available textures list: [("None", ""), ("Bark006.png", "path"), ...]
    _available = theme_manager.get_available_textures()
    _tex_display_names = [name for name, _ in _available]
    _tex_path_by_name  = {name: path for name, path in _available}
    _tex_name_by_path  = {path: name for name, path in _available if path}

    _SLOT_LABELS = [
        ("sidebar",       "Sidebar"),
        ("panel",         "Panel"),
        ("header_accent", "Header Accent"),
    ]

    _current_overrides = theme_manager.get_texture_overrides_for(_active_theme)
    _theme_defaults    = (
        theme_manager._current_cfg.get("textures", {})
        if theme_manager._current_cfg else {}
    )

    tex_slot_vars: dict[str, ctk.StringVar] = {}

    for row_i, (slot, lbl) in enumerate(_SLOT_LABELS):
        grid_row = row_i + 3

        ctk.CTkLabel(
            tex_outer, text=lbl,
            font=ctk.CTkFont(size=11), anchor="w", width=108,
        ).grid(row=grid_row, column=0, padx=(12, 4), pady=4, sticky="w")

        # Determine current display value
        override = _current_overrides.get(slot, "")
        if override == _TEXTURE_DISABLED:
            cur_disp = "None"
        elif override:
            cur_disp = _tex_name_by_path.get(override, Path(override).name)
            if cur_disp not in _tex_display_names:
                cur_disp = "None"
        else:
            # No override — combo shows the theme's default (if any)
            default_path = _theme_defaults.get(slot, "") or ""
            if default_path:
                candidate = _tex_name_by_path.get(default_path, Path(default_path).name)
                cur_disp = candidate if candidate in _tex_display_names else "None"
            else:
                cur_disp = "None"

        slot_var = ctk.StringVar(value=cur_disp)
        tex_slot_vars[slot] = slot_var

        combo = ctk.CTkComboBox(
            tex_outer,
            values=_tex_display_names,
            variable=slot_var,
            width=230,
            state="readonly",
        )
        combo.grid(row=grid_row, column=1, padx=4, pady=4, sticky="w")

        # Show theme default hint
        default_path = _theme_defaults.get(slot, "") or ""
        hint = Path(default_path).name if default_path else "no default"
        ctk.CTkLabel(
            tex_outer,
            text=f"default: {hint}",
            font=ctk.CTkFont(size=9), text_color="gray50", anchor="w",
        ).grid(row=grid_row, column=2, padx=(4, 12), pady=4, sticky="w")

    def _apply_textures():
        slot_overrides = {}
        for slot, _ in _SLOT_LABELS:
            chosen_name = tex_slot_vars[slot].get()
            if chosen_name == "None":
                # Explicitly disabled — use sentinel so _load_textures knows
                # this was intentional (vs "no preference yet")
                slot_overrides[slot] = _TEXTURE_DISABLED
            else:
                chosen_path = _tex_path_by_name.get(chosen_name, "")
                slot_overrides[slot] = chosen_path
        theme_manager.save_texture_settings(
            _active_theme, tex_enabled_var.get(), slot_overrides
        )

    tex_apply_btn = ctk.CTkButton(
        tex_outer, text="Apply Textures", width=180, height=28,
        command=lambda: [_apply_textures(), on_apply(_active_theme)],
    )
    tex_apply_btn.grid(
        row=len(_SLOT_LABELS) + 3, column=0, columnspan=3,
        padx=12, pady=(4, 10), sticky="w",
    )

    # ── Color theme name entry ────────────────────────────────────────────────
    name_frame = ctk.CTkFrame(dlg, fg_color="transparent")
    name_frame.grid(row=5, column=0, sticky="ew", padx=20, pady=(0, 8))
    name_frame.grid_columnconfigure(1, weight=1)

    ctk.CTkLabel(name_frame, text="Theme name:", font=ctk.CTkFont(size=12)).grid(
        row=0, column=0, padx=(0, 8))

    name_var = ctk.StringVar(value="My Custom Theme")
    ctk.CTkEntry(name_frame, textvariable=name_var, width=260).grid(
        row=0, column=1, sticky="ew")

    def _on_base_change(name: str):
        nonlocal work_palette
        src = all_themes.get(name, _LEGACY_THEMES["Steel Blue · Dark"])
        work_palette.update(src)
        appear_var.set(src.get("appearance", "dark"))
        _refresh_swatches()

    base_menu.configure(command=_on_base_change)

    # ── Buttons ───────────────────────────────────────────────────────────────
    btn_frame = ctk.CTkFrame(dlg, fg_color="transparent")
    btn_frame.grid(row=6, column=0, sticky="ew", padx=20, pady=(4, 16))
    for col in range(3):
        btn_frame.grid_columnconfigure(col, weight=1)

    def _save_and_apply():
        name = name_var.get().strip()
        if not name:
            return
        final = dict(work_palette)
        final["appearance"] = appear_var.get()
        theme_manager.save_custom_theme(name, final)
        dlg.destroy()
        on_apply(name)

    def _apply_only():
        name = name_var.get().strip() or "Preview"
        final = dict(work_palette)
        final["appearance"] = appear_var.get()
        theme_manager.save_custom_theme(name, final)
        on_apply(name)

    ctk.CTkButton(
        btn_frame, text="Save & Apply",
        fg_color=("#2e7d32", "#1b5e20"),
        hover_color=("#1b5e20", "#0a3a00"),
        text_color="#DCE4EE",
        command=_save_and_apply,
    ).grid(row=0, column=0, sticky="ew", padx=(0, 4))

    ctk.CTkButton(btn_frame, text="Apply", command=_apply_only).grid(
        row=0, column=1, sticky="ew", padx=4)

    ctk.CTkButton(
        btn_frame, text="Cancel",
        fg_color=("gray35", "gray25"),
        hover_color=("gray25", "gray15"),
        text_color=("gray10", "gray90"),
        command=dlg.destroy,
    ).grid(row=0, column=2, sticky="ew", padx=(4, 0))

    _refresh_swatches()
