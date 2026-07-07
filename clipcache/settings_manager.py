"""Settings management for ClipCache.

Stores user preferences as a JSON file in the data directory.
"""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .utils import ensure_data_dir

DEFAULT_SETTINGS = {
    "retention_days": 0,        # 0 = forever; otherwise 1, 3, or 5
    "storage_cap_mb": 0,        # 0 = unlimited local storage
    "window_x": None,           # Last window X position (None = default)
    "window_y": None,           # Last window Y position (None = default)
    "autostart": False,         # Auto-start with Windows
    "theme": "light_blue",
    "skin": "cat",              # "cat" | "fox" | "alaskan" | "dog"
    "color_scheme": "cat",      # "cat" | "fox" | "alaskan" | "dog"
    "hotkey_panel": "Alt+`",
    "hotkey_phrases": "Ctrl+`",
}

_VALID_SKINS = ("cat", "fox", "alaskan", "dog")
_VALID_SCHEMES = ("cat", "fox", "alaskan", "dog")


class SettingsManager:
    """Manages user settings stored in a JSON file."""

    def __init__(self):
        self._data_dir = ensure_data_dir()
        self._file_path = self._data_dir / "settings.json"
        self._settings = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        """Load settings from file, using defaults for missing keys."""
        if self._file_path.exists():
            try:
                with open(self._file_path, 'r', encoding='utf-8') as f:
                    loaded = json.load(f)
                # Merge with defaults: loaded values override defaults
                for key, value in loaded.items():
                    if key in DEFAULT_SETTINGS:
                        self._settings[key] = value
                if self._settings.get("hotkey_panel") == "Ctrl+Alt+V":
                    self._settings["hotkey_panel"] = DEFAULT_SETTINGS["hotkey_panel"]
                    self._save()
            except (json.JSONDecodeError, OSError):
                # Corrupted settings file, use defaults
                pass

    def _save(self):
        """Atomically save settings to file."""
        try:
            # Write to temp file, then rename for atomicity
            fd, tmp_path = tempfile.mkstemp(
                dir=str(self._data_dir),
                prefix='.settings_tmp_',
                suffix='.json'
            )
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(self._settings, f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, str(self._file_path))
        except OSError:
            pass  # Non-critical: settings just won't persist this session

    def get(self, key: str, default: Any = None) -> Any:
        """Get a setting value."""
        return self._settings.get(key, default)

    def set(self, key: str, value: Any):
        """Set a setting value and persist."""
        if key in DEFAULT_SETTINGS:
            self._settings[key] = value
            self._save()

    def get_retention_days(self) -> int:
        """Get retention period in days."""
        return self._settings.get("retention_days", 0)

    def set_retention_days(self, days: int):
        """Set retention period (0, 1, 3, or 5)."""
        if not isinstance(days, int) or days not in (0, 1, 3, 5):
            raise ValueError(f"retention_days must be 0, 1, 3, or 5, got {days}")
        self.set("retention_days", days)

    def get_storage_cap_bytes(self) -> int:
        """Get storage cap in bytes."""
        mb = self._settings.get("storage_cap_mb", 0)
        return 0 if mb <= 0 else mb * 1024 * 1024

    def set_storage_cap_mb(self, mb: int):
        """Set storage cap in megabytes."""
        if not isinstance(mb, int) or (mb != 0 and (mb < 10 or mb > 2048)):
            raise ValueError(f"storage_cap_mb must be 0 or between 10 and 2048, got {mb}")
        self.set("storage_cap_mb", mb)

    def get_autostart(self) -> bool:
        """Get auto-start setting."""
        return self._settings.get("autostart", False)

    def set_autostart(self, enabled: bool):
        """Set auto-start setting."""
        self.set("autostart", enabled)

    def save_window_position(self, x: int, y: int):
        """Save the last window position."""
        self._settings["window_x"] = x
        self._settings["window_y"] = y
        self._save()

    def get_window_position(self) -> tuple:
        """Get saved window position, or (None, None) if not set."""
        return (self._settings.get("window_x"), self._settings.get("window_y"))

    def get_skin(self) -> str:
        """Get the floating ball skin name."""
        return self._settings.get("skin", "cat")

    def set_skin(self, skin: str):
        """Set the floating ball skin."""
        if skin in _VALID_SKINS:
            self.set("skin", skin)

    def get_color_scheme(self) -> str:
        """Get the color scheme name."""
        return self._settings.get("color_scheme", "cat")

    def set_color_scheme(self, scheme: str):
        """Set the color scheme."""
        if scheme in _VALID_SCHEMES:
            self.set("color_scheme", scheme)

    def get_hotkey_panel(self) -> str:
        """Get the global panel summon hotkey."""
        return self._settings.get("hotkey_panel", "Alt+`")

    def set_hotkey_panel(self, hotkey: str):
        """Set the global panel toggle hotkey."""
        self.set("hotkey_panel", hotkey.strip())

    def get_hotkey_phrases(self) -> str:
        """Get the global phrase library summon hotkey."""
        return self._settings.get("hotkey_phrases", "Ctrl+`")

    def set_hotkey_phrases(self, hotkey: str):
        """Set the global phrase library hotkey."""
        self.set("hotkey_phrases", hotkey.strip())
