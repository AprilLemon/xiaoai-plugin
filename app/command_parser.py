"""Speech command parsing for the small set of supported intents."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class ParsedCommand:
    """A normalized command and its optional search query."""

    intent: str
    query: str = ""
    raw: str = ""


WAKE_WORDS = ("小爱同学", "小爱")
PLAY_PREFIXES = ("播放歌曲", "播放音乐", "播放", "听歌", "播放视频")
STOP_WORDS = ("停止播放", "停止", "关机", "暂停")
NEXT_WORDS = ("下一首", "换一首", "播放下一首")
PREVIOUS_WORDS = ("上一首", "播放上一首")


def parse_command(text: str) -> ParsedCommand:
    """Parse a spoken phrase into a supported intent."""

    normalized = re.sub(r"\s+", "", text or "")
    for wake_word in WAKE_WORDS:
        if normalized.startswith(wake_word):
            normalized = normalized[len(wake_word) :]
            break

    if not normalized:
        return ParsedCommand("ignore", raw=text or "")
    if normalized in STOP_WORDS:
        return ParsedCommand("stop", raw=text or "")
    if normalized in NEXT_WORDS:
        return ParsedCommand("next", raw=text or "")
    if normalized in PREVIOUS_WORDS:
        return ParsedCommand("previous", raw=text or "")
    for prefix in PLAY_PREFIXES:
        if normalized.startswith(prefix):
            query = normalized[len(prefix) :].strip(" ：:，,")
            if query:
                return ParsedCommand("play", query=query, raw=text or "")
            return ParsedCommand("ignore", raw=text or "")
    return ParsedCommand("ignore", raw=text or "")
