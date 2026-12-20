"""Local audio library helpers."""

from pathlib import Path
import re

from .config import settings


AUDIO_SUFFIXES = {".mp3", ".m4a", ".flac", ".wav", ".ogg", ".opus"}


def _clean(value: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff -]", "", value, flags=re.UNICODE).strip().lower()


def scan_library(query: str = "") -> list[dict]:
    """Return local audio files ordered by filename relevance."""

    normalized = _clean(query)
    result = []
    for path in sorted(settings.music_dir.rglob("*")):
        if path.suffix.lower() not in AUDIO_SUFFIXES or not path.is_file():
            continue
        title = path.stem.replace("_", " ")
        score = 0 if not normalized else (0 if normalized in _clean(title) else 1)
        result.append({"id": path.name, "title": title, "filename": path.name, "url": f"/media/{path.relative_to(settings.music_dir).as_posix()}", "local": True, "score": score})
    return sorted(result, key=lambda item: (item["score"], item["title"]))
