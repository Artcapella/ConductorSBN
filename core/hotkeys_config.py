"""
Persistent hotkey configuration for ConductorSBN.
Loads from / saves to config/hotkeys_config.yaml next to the app.
"""

from __future__ import annotations
import os
import yaml

_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "config", "hotkeys_config.yaml",
)

DEFAULTS: dict = {
    "stem_slots": [
        {"key": "q"},
        {"key": "w"},
        {"key": "e"},
        {"key": "r"},
        {"key": "t"},
    ],
    "pause_key": "p",
    "mixer_actions": {
        "volume_up":      "up",
        "volume_down":    "down",
        "intensity_up":   "right",
        "intensity_down": "left",
        "panic":          "space",
    },
}


def load(path: str | None = None) -> dict:
    """Return hotkey config merged with defaults. Never raises."""
    path = path or _CONFIG_PATH
    data: dict = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                loaded = yaml.safe_load(f)
            if isinstance(loaded, dict):
                data = loaded
        except Exception as exc:
            print(f"[HotkeysConfig] Could not read {path}: {exc}")

    # Merge with defaults (top-level keys only — avoids clobbering nested dicts)
    merged: dict = {}
    merged["stem_slots"] = data.get("stem_slots", DEFAULTS["stem_slots"])
    merged["pause_key"] = data.get("pause_key", DEFAULTS["pause_key"])
    merged["mixer_actions"] = {
        **DEFAULTS["mixer_actions"],
        **data.get("mixer_actions", {}),
    }
    return merged


def save(cfg: dict, path: str | None = None) -> None:
    """Persist hotkey config to disk. Never raises."""
    path = path or _CONFIG_PATH
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(cfg, f, default_flow_style=False, allow_unicode=True)
    except Exception as exc:
        print(f"[HotkeysConfig] Could not save {path}: {exc}")
