"""Bilibili search and audio download integration."""

import json
from html import unescape
import re
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen

from .config import settings
from .library import scan_library


def _search_bilibili_api(query: str, limit: int) -> list[dict[str, Any]]:
    """Search Bilibili's public video endpoint and normalize playable entries."""

    headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Origin": "https://www.bilibili.com",
        "Referer": "https://www.bilibili.com/",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    }
    endpoint_list = (
        "https://api.bilibili.com/x/web-interface/search/all/v2?keyword=",
        "https://api.bilibili.com/x/web-interface/search/type?search_type=video&keyword=",
    )
    payload = None
    last_error = None
    for endpoint in endpoint_list:
        try:
            request = Request(endpoint + quote(query), headers=headers)
            with urlopen(request, timeout=12) as response:
                candidate = json.loads(response.read().decode("utf-8"))
            if candidate.get("code") != 0:
                raise RuntimeError(f"Bilibili API code {candidate.get('code')}")
            payload = candidate
            break
        except Exception as exc:
            last_error = exc
    if payload is None:
        raise last_error or RuntimeError("Bilibili search failed")

    entries = payload.get("data", {}).get("result", [])
    if entries and isinstance(entries[0], dict) and "result_type" in entries[0]:
        entries = next((group.get("data", []) for group in entries if group.get("result_type") == "video"), [])
    result = []
    for entry in entries[:limit]:
        title = unescape(re.sub(r"<[^>]+>", "", str(entry.get("title", "未命名内容"))))
        bvid = str(entry.get("bvid", ""))
        webpage_url = str(entry.get("arcurl", ""))
        if not webpage_url and bvid:
            webpage_url = f"https://www.bilibili.com/video/{bvid}"
        webpage_url = webpage_url.replace("http://", "https://", 1)
        result.append(
            {
                "id": bvid or str(entry.get("aid", "")),
                "title": title,
                "duration": entry.get("duration") or "—",
                "uploader": entry.get("author") or "Bilibili",
                "webpage_url": webpage_url,
                "url": webpage_url,
                "local": False,
                "playlist": None,
            }
        )
    return result


def search_bilibili(query: str, limit: int = 8) -> dict[str, Any]:
    """Search Bilibili or inspect a Bilibili URL and mark local matches."""

    local_list = scan_library(query)
    if not query.startswith("http"):
        try:
            return {
                "query": query,
                "local": local_list[:limit],
                "results": _search_bilibili_api(query, limit),
                "source": "bilibili",
            }
        except Exception:
            pass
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
        return {"query": query, "local": local_list[:limit], "results": result, "source": "yt-dlp-fallback"}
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
