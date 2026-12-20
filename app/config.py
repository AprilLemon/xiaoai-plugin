"""Application configuration loaded from environment variables and NAS storage."""

from pathlib import Path
import json
import os


class Settings:
    """Runtime settings for storage and optional Xiaomi integration."""

    def __init__(self) -> None:
        self.music_dir = Path(os.getenv("MUSIC_DIR", "./data/music"))
        self.conf_dir = Path(os.getenv("CONF_DIR", "./data/conf"))
        self.xiaomi_account = os.getenv("XIAOMI_ACCOUNT", "")
        self.xiaomi_password = os.getenv("XIAOMI_PASSWORD", "")
        self.xiaomi_did = os.getenv("XIAOMI_DID", "")
        self.auth_path = self.conf_dir / "auth.json"
        self.queue_path = self.conf_dir / "playback.json"
        self.blacklist_path = self.conf_dir / "blacklist.json"
        self.settings_path = self.conf_dir / "settings.json"
        self.music_dir.mkdir(parents=True, exist_ok=True)
        self.conf_dir.mkdir(parents=True, exist_ok=True)
        self.public_base_url = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
        self._load_persisted_settings()

    def _load_persisted_settings(self) -> None:
        if self.public_base_url or not self.settings_path.is_file():
            return
        try:
            payload = json.loads(self.settings_path.read_text(encoding="utf-8"))
            self.public_base_url = str(payload.get("public_base_url", "")).rstrip("/")
        except (OSError, json.JSONDecodeError):
            return

    def save_public_base_url(self, public_base_url: str) -> str:
        self.public_base_url = public_base_url.rstrip("/")
        self.settings_path.write_text(
            json.dumps({"public_base_url": self.public_base_url}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return self.public_base_url


settings = Settings()
