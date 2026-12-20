"""Bilibili search and audio download integration through yt-dlp."""

from typing import Any

from .config import settings
from .library import scan_library


def search_bilibili(query: str, limit: int = 8) -> dict[str, Any]:
    """Search Bilibili or inspect a Bilibili URL and mark local matches."""

    local_list = scan_library(query)
    try:
        import yt_dlp

        target = query if query.startswith("http") else f"ytsearch{limit}:{query} bilibili"
        options = {"quiet": True, "skip_download": True, "extract_flat": True, "noplaylist": False}
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(target, download=False)
        entries = info.get("entries") if info.get("_type") == "playlist" else [info]
        result = []
        for entry in (entries or [])[:limit]:
            if not entry:
                continue
            webpage_url = entry.get("webpage_url") or entry.get("original_url") or entry.get("url") or ""
            result.append({"id": entry.get("id", ""), "title": entry.get("title", "未命名内容"), "duration": entry.get("duration_string") or "—", "uploader": entry.get("uploader") or "Bilibili", "webpage_url": webpage_url, "url": webpage_url, "local": False, "playlist": info.get("title") if info.get("_type") == "playlist" else None})
        return {"query": query, "local": local_list[:limit], "results": result, "source": "yt-dlp"}
    except Exception as exc:
        return {"query": query, "local": local_list[:limit], "results": [], "source": "unavailable", "message": f"B 站搜索暂不可用：{exc.__class__.__name__}"}


def download_audio(url: str) -> dict[str, Any]:
    """Download a single video or an entire playlist into the music volume."""

    try:
        import yt_dlp

        options = {
            "format": "bestaudio/best",
            "outtmpl": str(settings.music_dir / "%(playlist_title|单集)s" / "%(playlist_index|0)03d - %(title)s.%(ext)s"),
            "noplaylist": False,
            "quiet": True,
            "restrictfilenames": False,
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}],
        }
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=True)
        title = info.get("title") or "已下载内容"
        return {"ok": True, "title": title, "playlist": bool(info.get("_type") == "playlist" or info.get("entries")), "library": scan_library(title)[:10]}
    except Exception as exc:
        return {"ok": False, "message": f"下载失败：{exc}"}
