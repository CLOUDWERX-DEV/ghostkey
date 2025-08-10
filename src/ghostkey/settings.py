import json
from pathlib import Path
import appdirs
import logging

logger = logging.getLogger('GhostKey.Settings')

DEFAULT_SETTINGS = {
    # Profiles: each pad has its own name, content, and hotkey
    "profiles": [
        {
            "id": "default",
            "name": "Default",
            "hotkey": "\u003cctrl\u003e+\u003calt\u003e+v",
            "content": ""
        }
    ],
    # Track which profile is currently selected in the UI
    "current_profile_id": "default",
    "appearance": {
        "window_width": 450,
        "window_height": 315,
        "dark_theme": True
    },
    "behavior": {
        "minimize_to_tray": False,
        "start_minimized": False,
        "typing_delay": 0.01  # seconds between keystrokes
    },
    "editor": {
        "line_numbers": True,
        "highlight_current_line": True,
        "font": "Monospace 10",
        "style_scheme": "auto"  # auto|classic|oblivion|none
    },
    "general": {
        "confirm_delete": True,
        "auto_save_on_change": True
    }
}

class Settings:
    def __init__(self):
        self.config_dir = Path(appdirs.user_config_dir('ghostkey'))
        self.config_file = self.config_dir / 'config.json'
        self.settings = self._load_settings()

    def _load_settings(self):
        try:
            self.config_dir.mkdir(parents=True, exist_ok=True)
            
            if not self.config_file.exists():
                self._save_settings(DEFAULT_SETTINGS)
                logger.info("Created default configuration file")
                return DEFAULT_SETTINGS
            
            with open(self.config_file, 'r') as f:
                settings = json.load(f)
                # Merge with defaults to ensure all settings exist
                merged = DEFAULT_SETTINGS.copy()
                self._deep_update(merged, settings)
                logger.info("Configuration loaded successfully")
                return merged
                
        except Exception as e:
            logger.error(f"Error loading settings: {str(e)}")
            return DEFAULT_SETTINGS

    def _save_settings(self, settings):
        try:
            with open(self.config_file, 'w') as f:
                json.dump(settings, f, indent=4)
            logger.info("Settings saved successfully")
        except Exception as e:
            logger.error(f"Error saving settings: {str(e)}")

    def _deep_update(self, target, source):
        for key, value in source.items():
            if key in target and isinstance(target[key], dict) and isinstance(value, dict):
                self._deep_update(target[key], value)
            else:
                target[key] = value

    def get(self, section, key):
        try:
            return self.settings[section][key]
        except KeyError:
            logger.error(f"Setting not found: {section}.{key}")
            return DEFAULT_SETTINGS.get(section, {}).get(key)

    def set(self, section, key, value):
        try:
            if section not in self.settings or not isinstance(self.settings[section], dict):
                self.settings[section] = {}
            self.settings[section][key] = value
            self._save_settings(self.settings)
            logger.info(f"Setting updated: {section}.{key} = {value}")
            return True
        except Exception as e:
            logger.error(f"Error setting value: {str(e)}")
            return False

    # New helpers for full settings and profiles management
    def get_all(self):
        return self.settings

    def save_all(self, new_settings):
        try:
            self.settings = new_settings
            self._save_settings(self.settings)
            return True
        except Exception as e:
            logger.error(f"Error saving settings: {e}")
            return False

    def get_profiles(self):
        return list(self.settings.get("profiles", []))

    def set_profiles(self, profiles):
        self.settings["profiles"] = profiles
        # Ensure current selected id remains valid
        ids = {p.get("id") for p in profiles}
        if self.settings.get("current_profile_id") not in ids and profiles:
            self.settings["current_profile_id"] = profiles[0].get("id")
        self._save_settings(self.settings)

    def get_current_profile_id(self):
        return self.settings.get("current_profile_id", "default")

    def set_current_profile_id(self, pid: str):
        self.settings["current_profile_id"] = pid
        self._save_settings(self.settings)
