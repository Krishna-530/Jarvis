'''\naccent_adapt.py — Simple local storage for user‑specific accent adaptation profiles.\nFor a full implementation you would collect sample recordings per user and tune the Whisper model\nor add custom language model adaptation. Here we provide a minimal stub that persists a JSON\nfile under the user data directory.\n'''\n\nimport json\nimport os\nfrom pathlib import Path\nfrom typing import Dict, Any\n\n# Directory to store per‑user accent profiles (ensure it exists)\nBASE_DIR = Path(os.getenv('APPDATA') or '.') / 'Jarvis' / 'accent_profiles'\nBASE_DIR.mkdir(parents=True, exist_ok=True)\n\ndef _profile_path(user_id: str) -> Path:\n    """Return the file path for a given user's profile."""
    safe_id = user_id.replace("/", "_")  # simple sanitisation
    return BASE_DIR / f"{safe_id}.json"
\ndef load_profile(user_id: str) -> Dict[str, Any]:\n    """Load a user's accent profile, returning an empty dict if none exists."""
    path = _profile_path(user_id)
    if path.is_file():
        try:\n            with open(path, "r", encoding="utf-8") as f:\n                return json.load(f)\n        except Exception as e:\n            # If the file is corrupted, start fresh
            print(f"[accent_adapt] Failed to load profile for {user_id}: {e}")\n    return {}
\ndef save_profile(user_id: str, profile: Dict[str, Any]) -> None:\n    """Persist a user's accent profile to disk."""
    path = _profile_path(user_id)
    try:\n        with open(path, "w", encoding="utf-8") as f:\n            json.dump(profile, f, ensure_ascii=False, indent=2)\n    except Exception as e:\n        print(f"[accent_adapt] Failed to save profile for {user_id}: {e}")\n\ndef update_profile(user_id: str, updates: Dict[str, Any]) -> None:\n    """Merge updates into the existing profile and save it."""
    profile = load_profile(user_id)
    profile.update(updates)
    save_profile(user_id, profile)\n\n# Example usage (would be called from the assistant controller)\n# user_id = settings.default_user_id\n# update_profile(user_id, {"accent": "american", "pitch": 1.0})
