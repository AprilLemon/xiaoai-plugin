"""Application configuration loaded from environment variables."""

from pathlib import Path
import os


class Settings:
    """Runtime settings for storage and optional Xiaomi integration."""

    def __init__(self) -> None:
        self.music_dir = Path(os.getenv("MUSIC_DIR", "./data/music"))
        self.conf_dir = Path(os.getenv("CONF_DIR", "./data/conf"))
        self.public_base_url = os.getenv("PUBLIC_BASE_URL", "http://localhost:8090").rstrip("/")
        self.xiaomi_account = os.getenv("XIAOMI_ACCOUNT", "")
        self.xiaomi_password = os.getenv("XIAOMI_PASSWORD", "")
        self.xiaomi_did = os.getenv("XIAOMI_DID", "")
        self.auth_path = self.conf_dir / "auth.json"
        self.queue_path = self.conf_dir / "playback.json"
        self.blacklist_path = self.conf_dir / "blacklist.json"
        self.music_dir.mkdir(parents=True, exist_ok=True)
        self.conf_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
