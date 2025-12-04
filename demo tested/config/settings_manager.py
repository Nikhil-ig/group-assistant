import os
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Get data directory
DATA_DIR = Path(__file__).parent.parent / "data" / "groups"
DATA_DIR.mkdir(parents=True, exist_ok=True)

def get_group_file(chat_id: int) -> Path:
    """Get the file path for a group's settings"""
    return DATA_DIR / f"{chat_id}.json"

def load_default_settings() -> dict:
    """Load default settings from template"""
    default_file = Path(__file__).parent / "default_settings.json"
    with open(default_file, 'r') as f:
        return json.load(f)

def load_group_settings(chat_id: int) -> dict:
    """Load settings for a group (creates if missing)"""
    settings_file = get_group_file(chat_id)
    
    # First time? Create from defaults
    if not settings_file.exists():
        settings = load_default_settings()
        save_group_settings(chat_id, settings)
        logger.info(f"Created new settings for group {chat_id}")
        return settings
    
    # Load existing settings
    try:
        with open(settings_file, 'r') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        logger.error(f"Failed to load settings for {chat_id}: {e}")
        # Fallback to defaults
        settings = load_default_settings()
        save_group_settings(chat_id, settings)
        return settings

def save_group_settings(chat_id: int, settings: dict):
    """Save settings for a group"""
    settings_file = get_group_file(chat_id)
    try:
        with open(settings_file, 'w') as f:
            json.dump(settings, f, indent=2)
        logger.info(f"Saved settings for group {chat_id}")
    except IOError as e:
        logger.error(f"Failed to save settings for {chat_id}: {e}")

def update_group_setting(chat_id: int, key: str, value):
    """Update a single setting"""
    settings = load_group_settings(chat_id)
    settings[key] = value
    save_group_settings(chat_id, settings)
    return settings

def get_all_groups() -> list:
    """Get list of all groups with settings"""
    return [int(f.stem) for f in DATA_DIR.glob("*.json")]