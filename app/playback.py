"""Persistent playback queue and title blacklist helpers."""

import json
from threading import Lock

from .config import settings


class PlaybackStore:
    """Keep queue and blacklist state in the configured data volume."""

    def __init__(self) -> None:
        self._lock = Lock()
        self.queue = self._read(settings.queue_path, [])
        self.blacklist = set(self._read(settings.blacklist_path, []))

    @staticmethod
    def _read(path, default):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return default

    @staticmethod
    def _write(path, value) -> None:
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")

    def is_blocked(self, item: dict) -> bool:
        return item.get("id", "") in self.blacklist or item.get("title", "") in self.blacklist

    def add_blacklist(self, item: dict) -> list[str]:
        with self._lock:
            for value in (item.get("id", ""), item.get("title", "")):
                if value:
                    self.blacklist.add(value)
            self._write(settings.blacklist_path, sorted(self.blacklist))
            return sorted(self.blacklist)

    def add(self, item: dict) -> list[dict]:
        with self._lock:
            if not self.is_blocked(item):
                self.queue.append(item)
                self._write(settings.queue_path, self.queue)
            return list(self.queue)

    def pop_next(self) -> dict | None:
        with self._lock:
            while self.queue:
                item = self.queue.pop(0)
                if not self.is_blocked(item):
                    self._write(settings.queue_path, self.queue)
                    return item
            self._write(settings.queue_path, self.queue)
            return None

    def peek_next(self) -> dict | None:
        """Return the next playable queue item without removing it."""
        with self._lock:
            for item in self.queue:
                if not self.is_blocked(item):
                    return dict(item)
            return None

    def remove_by_id(self, item_id: str) -> bool:
        """Remove one queue item by its stable identifier."""
        with self._lock:
            original_length = len(self.queue)
            self.queue = [item for item in self.queue if item.get("id") != item_id]
            if len(self.queue) != original_length:
                self._write(settings.queue_path, self.queue)
                return True
            return False

    def clear(self) -> None:
        """Remove every queued item and persist the empty queue."""
        with self._lock:
            self.queue = []
            self._write(settings.queue_path, self.queue)

    def remove(self, item: dict) -> None:
        with self._lock:
            self.queue = [queued for queued in self.queue if queued.get("id") != item.get("id") and queued.get("url") != item.get("url")]
            self._write(settings.queue_path, self.queue)

    def snapshot(self) -> dict:
        return {"queue": list(self.queue), "blacklist": sorted(self.blacklist)}


playback = PlaybackStore()
