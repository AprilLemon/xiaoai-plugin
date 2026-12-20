"""Small Xiaomi speaker adapter with an optional Mina API bridge."""

from dataclasses import dataclass
from urllib.request import Request, urlopen
import json

from .config import settings


@dataclass
class SpeakerState:
    """Current device state shown by the dashboard."""

    connected: bool = False
    device_name: str = "尚未连接小爱音箱"
    device_id: str = ""
    current_title: str = "等待播放"
    playing: bool = False


class XiaomiAdapter:
    """Provide a Mina request when token and device id are configured."""

    def __init__(self) -> None:
        self.state = SpeakerState(bool(settings.mina_token and settings.mina_device_id), "小爱音箱" if settings.mina_token else "扫码连接小爱音箱", settings.mina_device_id)

    def status(self) -> dict:
        return self.state.__dict__

    def play_url(self, title: str, url: str) -> dict:
        if not self.state.connected:
            return {"ok": False, "message": "请先完成小米登录，并配置音箱设备"}
        payload = {"path": "mediaplayer", "method": "play_url", "message": {"url": url, "type": "audio"}}
        try:
            request = Request("https://api2.mina.mi.com/remote/ubus", data=json.dumps({"deviceId": self.state.device_id, "command": payload}).encode(), headers={"Authorization": f"Bearer {settings.mina_token}", "Content-Type": "application/json"})
            with urlopen(request, timeout=15) as response:
                if response.status >= 400:
                    return {"ok": False, "message": f"小米服务返回 {response.status}"}
            self.state.current_title = title
            self.state.playing = True
            return {"ok": True, "message": "已发送到小爱音箱"}
        except Exception as exc:
            return {"ok": False, "message": f"音箱播放失败：{exc.__class__.__name__}"}

    def stop(self) -> dict:
        self.state.playing = False
        return {"ok": True, "message": "已停止播放"}


speaker = XiaomiAdapter()
