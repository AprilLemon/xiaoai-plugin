"""Application configuration loaded from environment variables."""

from pathlib import Path
import os


class Settings:
    """Runtime settings for storage and optional Xiaomi integration."""

    def __init__(self) -> None:
        self.music_dir = Path(os.getenv("MUSIC_DIR", "./data/music"))
        self.conf_dir = Path(os.getenv("CONF_DIR", "./data/conf"))
        self.public_base_url = os.getenv("PUBLIC_BASE_URL", "http://localhost:8090").rstrip("/")
        self.mina_token = os.getenv("MINA_TOKEN", "")
        self.mina_device_id = os.getenv("MINA_DEVICE_ID", "")
        self.music_dir.mkdir(parents=True, exist_ok=True)
        self.conf_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
