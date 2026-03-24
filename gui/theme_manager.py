"""
ConductorSBN – Theme Manager
Provides a theme system with built-in themes, custom user themes,
persistence, and a theme editor dialog.
"""

import json
import os
import tempfile
from tkinter import colorchooser
from typing import Callable

import customtkinter as ctk
import yaml


CONFIG_DIR = "config/themes"
USER_THEMES_PATH = os.path.join(CONFIG_DIR, "user_themes.yaml")
PREF_PATH = os.path.join(CONFIG_DIR, "preferences.yaml")


# ── Built-in themes ───────────────────────────────────────────────────────────

THEMES: dict[str, dict] = {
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


def _build_ctk_theme_json(palette: dict) -> dict:
    """Build a complete CTK color theme dict from a palette.

    Starts from the full blue.json skeleton so every required key is present,
    then overrides the accent-related colors with the palette values.
    """
    dark_acc = palette["accent"]
    dark_hover = palette["accent_hover"]
    light_acc = palette.get("accent_light", palette["accent"])
    light_hover = palette.get("accent_hover", palette["accent_hover"])

    return {
        "CTkFont": {
            "macOS":   {"family": "SF Display", "size": 13, "weight": "normal"},
            "Windows": {"family": "Roboto",     "size": 13, "weight": "normal"},
            "Linux":   {"family": "Roboto",     "size": 13, "weight": "normal"},
        },
        "CTk": {
            "fg_color": ["gray92", "gray14"],
        },
        "CTkToplevel": {
            "fg_color": ["gray92", "gray14"],
        },
        "CTkFrame": {
            "corner_radius": 6,
            "border_width": 0,
            "fg_color": ["gray86", "gray17"],
            "top_fg_color": ["gray81", "gray20"],
            "border_color": ["gray65", "gray28"],
        },
        "CTkButton": {
            "corner_radius": 6,
            "border_width": 0,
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
            "corner_radius": 6,
            "border_width": 2,
            "fg_color": ["#F9F9FA", "#343638"],
            "border_color": ["#979DA2", "#565B5E"],
            "text_color": ["gray10", "#DCE4EE"],
            "placeholder_text_color": ["gray52", "gray62"],
        },
        "CTkCheckBox": {
            "corner_radius": 6,
            "border_width": 3,
            "fg_color": [light_acc, dark_acc],
            "border_color": ["#3E454A", "#949A9F"],
            "hover_color": [light_acc, dark_acc],
            "checkmark_color": ["#DCE4EE", "gray90"],
            "text_color": ["gray10", "#DCE4EE"],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkSwitch": {
            "corner_radius": 1000,
            "border_width": 3,
            "button_length": 0,
            "fg_color": ["#939BA2", "#4A4D50"],
            "progress_color": [light_acc, dark_acc],
            "button_color": ["gray36", "#D5D9DE"],
            "button_hover_color": ["gray20", "gray100"],
            "text_color": ["gray10", "#DCE4EE"],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkRadioButton": {
            "corner_radius": 1000,
            "border_width_checked": 6,
            "border_width_unchecked": 3,
            "fg_color": [light_acc, dark_acc],
            "border_color": ["#3E454A", "#949A9F"],
            "hover_color": [light_hover, dark_hover],
            "text_color": ["gray10", "#DCE4EE"],
            "text_color_disabled": ["gray60", "gray45"],
        },
        "CTkProgressBar": {
            "corner_radius": 1000,
            "border_width": 0,
            "fg_color": ["#939BA2", "#4A4D50"],
            "progress_color": [light_acc, dark_acc],
            "border_color": ["gray", "gray"],
        },
        "CTkSlider": {
            "corner_radius": 1000,
            "button_corner_radius": 1000,
            "border_width": 6,
            "button_length": 0,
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
            "corner_radius": 6,
            "border_width": 2,
            "fg_color": ["#F9F9FA", "#343638"],
            "border_color": ["#979DA2", "#565B5E"],
            "button_color": ["#979DA2", "#565B5E"],
            "button_hover_color": ["#6E7174", "#7A848D"],
            "text_color": ["gray10", "#DCE4EE"],
            "text_color_disabled": ["gray50", "gray45"],
        },
        "CTkScrollbar": {
            "corner_radius": 1000,
            "border_spacing": 4,
            "fg_color": "transparent",
            "button_color": ["gray55", "gray41"],
            "button_hover_color": ["gray40", "gray53"],
        },
        "CTkSegmentedButton": {
            "corner_radius": 6,
            "border_width": 2,
            "fg_color": ["#979DA2", "gray29"],
            "selected_color": [light_acc, dark_acc],
            "selected_hover_color": [light_hover, dark_hover],
            "unselected_color": ["#979DA2", "gray29"],
            "unselected_hover_color": ["gray70", "gray41"],
            "text_color": ["#DCE4EE", "#DCE4EE"],
            "text_color_disabled": ["gray74", "gray60"],
        },
        "CTkTextbox": {
            "corner_radius": 6,
            "border_width": 0,
            "fg_color": ["#F9F9FA", "#1D1E1E"],
            "border_color": ["#979DA2", "#565B5E"],
            "text_color": ["gray10", "#DCE4EE"],
            "scrollbar_button_color": ["gray55", "gray41"],
            "scrollbar_button_hover_color": ["gray40", "gray53"],
        },
        "CTkScrollableFrame": {
            "label_fg_color": ["gray78", "gray23"],
        },
        "DropdownMenu": {
            "fg_color": ["gray90", "gray20"],
            "hover_color": ["gray75", "gray28"],
            "text_color": ["gray10", "gray90"],
        },
    }


class ThemeManager:
    """Manages built-in and user-defined themes for ConductorSBN."""

    def __init__(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        self._user_themes: dict[str, dict] = {}
        self._current_name: str = "Steel Blue · Dark"
        self._load_user_themes()
        self._current_name = self.load_saved_theme_name()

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

    def load_saved_theme_name(self) -> str:
        try:
            with open(PREF_PATH, "r") as f:
                data = yaml.safe_load(f) or {}
            name = data.get("theme", "Steel Blue · Dark")
            if name in self.all_names():
                return name
        except Exception:
            pass
        return "Steel Blue · Dark"

    def save_theme_preference(self, name: str):
        try:
            with open(PREF_PATH, "w") as f:
                yaml.dump({"theme": name}, f, default_flow_style=False)
        except Exception as e:
            print(f"[ThemeManager] Could not save preference: {e}")

    # ── Theme access ──────────────────────────────────────────────

    def all_names(self) -> list[str]:
        return list(THEMES.keys()) + list(self._user_themes.keys())

    def get_palette(self) -> dict:
        if self._current_name in THEMES:
            return THEMES[self._current_name]
        if self._current_name in self._user_themes:
            return self._user_themes[self._current_name]
        return THEMES["Steel Blue · Dark"]

    def save_custom_theme(self, name: str, palette: dict):
        self._user_themes[name] = palette
        self._save_user_themes()

    def delete_custom_theme(self, name: str):
        if name in self._user_themes:
            del self._user_themes[name]
            self._save_user_themes()

    # ── Apply theme ───────────────────────────────────────────────

    def apply(self, theme_name: str):
        """Apply a theme by name. Must be called before widgets are created for full effect."""
        all_themes = {**THEMES, **self._user_themes}
        if theme_name not in all_themes:
            print(f"[ThemeManager] Unknown theme: {theme_name}")
            return
        self._current_name = theme_name
        palette = all_themes[theme_name]

        # Set appearance mode
        ctk.set_appearance_mode(palette["appearance"])

        # Build CTK theme JSON and write to temp file
        theme_json = _build_ctk_theme_json(palette)
        try:
            fd, path = tempfile.mkstemp(suffix=".json", prefix="ctk_theme_")
            with os.fdopen(fd, "w") as f:
                json.dump(theme_json, f, indent=2)
            ctk.set_default_color_theme(path)
        except Exception as e:
            print(f"[ThemeManager] Could not apply CTK theme: {e}")


# ── Theme editor dialog ───────────────────────────────────────────────────────

def open_theme_editor(
    parent,
    theme_manager: ThemeManager,
    on_apply: Callable[[str], None],
):
    """Open a CTkToplevel dialog for creating/editing themes."""
    dlg = ctk.CTkToplevel(parent)
    dlg.title("Theme Editor")
    dlg.geometry("480x560")
    dlg.resizable(False, False)
    dlg.grab_set()
    dlg.focus_set()
    dlg.grid_columnconfigure(0, weight=1)

    # Working palette copy
    all_themes = {**THEMES, **theme_manager._user_themes}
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

    ctk.CTkLabel(
        base_frame, text="Base theme:",
        font=ctk.CTkFont(size=12),
    ).grid(row=0, column=0, padx=(0, 8))

    base_var = ctk.StringVar(value=theme_manager._current_name)
    base_names = theme_manager.all_names()
    base_menu = ctk.CTkOptionMenu(
        base_frame, values=base_names, variable=base_var,
        width=260,
    )
    base_menu.grid(row=0, column=1, sticky="ew")

    # Appearance mode
    appear_frame = ctk.CTkFrame(dlg, fg_color="transparent")
    appear_frame.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
    appear_frame.grid_columnconfigure(1, weight=1)

    ctk.CTkLabel(
        appear_frame, text="Appearance:",
        font=ctk.CTkFont(size=12),
    ).grid(row=0, column=0, padx=(0, 8))

    appear_var = ctk.StringVar(value=work_palette.get("appearance", "dark"))
    ctk.CTkSegmentedButton(
        appear_frame, values=["dark", "light"],
        variable=appear_var,
        width=200,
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
            swatches_frame,
            text=color.upper(),
            font=ctk.CTkFont(size=10),
            fg_color=color,
            hover_color=color,
            width=140, height=26,
            command=lambda k=key: _pick_color(k),
        )
        btn.grid(row=i + 1, column=1, padx=6, pady=3, sticky="w")
        swatch_btns[key] = btn

    # Name entry
    name_frame = ctk.CTkFrame(dlg, fg_color="transparent")
    name_frame.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 8))
    name_frame.grid_columnconfigure(1, weight=1)

    ctk.CTkLabel(
        name_frame, text="Theme name:",
        font=ctk.CTkFont(size=12),
    ).grid(row=0, column=0, padx=(0, 8))

    name_var = ctk.StringVar(value="My Custom Theme")
    ctk.CTkEntry(
        name_frame, textvariable=name_var, width=260,
    ).grid(row=0, column=1, sticky="ew")

    # Load base theme into work_palette when base selection changes
    def _on_base_change(name: str):
        nonlocal work_palette
        src = all_themes.get(name, THEMES["Steel Blue · Dark"])
        work_palette.update(src)
        appear_var.set(src.get("appearance", "dark"))
        _refresh_swatches()

    base_menu.configure(command=_on_base_change)

    # Buttons
    btn_frame = ctk.CTkFrame(dlg, fg_color="transparent")
    btn_frame.grid(row=5, column=0, sticky="ew", padx=20, pady=(4, 16))
    btn_frame.grid_columnconfigure(0, weight=1)
    btn_frame.grid_columnconfigure(1, weight=1)
    btn_frame.grid_columnconfigure(2, weight=1)

    def _save_and_apply():
        name = name_var.get().strip()
        if not name:
            return
        final_palette = dict(work_palette)
        final_palette["appearance"] = appear_var.get()
        theme_manager.save_custom_theme(name, final_palette)
        dlg.destroy()
        on_apply(name)

    def _apply_only():
        name = name_var.get().strip() or "Preview"
        final_palette = dict(work_palette)
        final_palette["appearance"] = appear_var.get()
        # Save as temp custom theme then apply
        theme_manager.save_custom_theme(name, final_palette)
        on_apply(name)

    ctk.CTkButton(
        btn_frame, text="Save & Apply",
        fg_color=("#2e7d32", "#1b5e20"),
        hover_color=("#1b5e20", "#0a3a00"),
        command=_save_and_apply,
    ).grid(row=0, column=0, sticky="ew", padx=(0, 4))

    ctk.CTkButton(
        btn_frame, text="Apply",
        command=_apply_only,
    ).grid(row=0, column=1, sticky="ew", padx=4)

    ctk.CTkButton(
        btn_frame, text="Cancel",
        fg_color=("gray35", "gray25"),
        hover_color=("gray25", "gray15"),
        command=dlg.destroy,
    ).grid(row=0, column=2, sticky="ew", padx=(4, 0))

    _refresh_swatches()
