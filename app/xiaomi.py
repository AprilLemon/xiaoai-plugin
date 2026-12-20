"""Persistent Xiaomi Mina authentication and speaker playback adapter."""

from dataclasses import dataclass
import asyncio
import json
from threading import Lock
from urllib.parse import urlencode

from .config import settings


@dataclass
class SpeakerState:
    connected: bool = False
    device_name: str = "扫码连接小爱音箱"
    device_id: str = ""
    current_title: str = "等待播放"
    playing: bool = False


class XiaomiAdapter:
    """Use miservice-fork with auth.json persistence when credentials exist."""

    def __init__(self) -> None:
        self.state = SpeakerState()
        self._lock = Lock()
        self._service = None
        self._account = None
        self._session = None
        self._load_persisted_state()

    def _load_persisted_state(self) -> None:
        if not settings.auth_path.is_file():
            return
        try:
            data = json.loads(settings.auth_path.read_text(encoding="utf-8"))
            self.state.device_id = data.get("device_id", "")
            self.state.device_name = data.get("device_name", "小爱音箱")
            self.state.connected = bool(data.get("authenticated"))
        except (OSError, json.JSONDecodeError):
            return

    def _save_state(self) -> None:
        payload = {
            "authenticated": self.state.connected,
            "device_id": self.state.device_id,
            "device_name": self.state.device_name,
        }
        settings.auth_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def status(self) -> dict:
        with self._lock:
            return self.state.__dict__.copy()

    def login_url(self, session_id: str) -> str:
        params = {"sid": "micoapi", "callback": f"{settings.public_base_url}/api/auth/callback/{session_id}"}
        return "https://account.xiaomi.com/pass/serviceLogin?" + urlencode(params)

    async def _connect_async(self) -> dict:
        try:
            from aiohttp import ClientSession
            from miservice import MiAccount, MiNAService

            if not settings.xiaomi_account or not settings.xiaomi_password:
                return {"ok": False, "message": "请先配置 XIAOMI_ACCOUNT 和 XIAOMI_PASSWORD，登录凭据会保存在配置卷"}
            session = ClientSession()
            account = MiAccount(session, settings.xiaomi_account, settings.xiaomi_password, str(settings.auth_path.with_suffix(".mi.token")))
            if not await account.login("micoapi"):
                await session.close()
                return {"ok": False, "message": "小米账号登录失败"}
            service = MiNAService(account)
            devices = await service.device_list()
            if not devices:
                await session.close()
                return {"ok": False, "message": "账号已登录，但没有找到小爱音箱"}
            selected = next((item for item in devices if item.get("deviceID") == settings.xiaomi_did), devices[0])
            with self._lock:
                self._account = account
                self._service = service
                self._session = session
                self.state.connected = True
                self.state.device_id = selected.get("deviceID", "")
                self.state.device_name = selected.get("alias") or selected.get("name") or "小爱音箱"
                self._save_state()
            return {"ok": True, "message": f"已连接 {self.state.device_name}", "devices": devices}
        except Exception as exc:
            return {"ok": False, "message": f"小米登录失败：{exc.__class__.__name__}"}

    async def connect_async(self) -> dict:
        return await self._connect_async()

    def connect(self) -> dict:
        return asyncio.run(self.connect_async())

    async def play_url_async(self, title: str, url: str) -> dict:
        if not self.state.connected or not self._service:
            return {"ok": False, "message": "请先完成小米扫码登录"}
        try:
            result = await self._service.ubus_request(self.state.device_id, "player_play_url", "mediaplayer", {"url": url, "type": "audio"})
            with self._lock:
                self.state.current_title = title
                self.state.playing = True
            return {"ok": True, "message": "已发送到小爱音箱", "result": result}
        except Exception as exc:
            return {"ok": False, "message": f"音箱播放失败：{exc.__class__.__name__}"}

    def play_url(self, title: str, url: str) -> dict:
        return asyncio.run(self.play_url_async(title, url))

    async def close(self) -> None:
        if self._session:
            await self._session.close()
            self._session = None

    def stop(self) -> dict:
        with self._lock:
            self.state.playing = False
        return {"ok": True, "message": "已停止播放"}


speaker = XiaomiAdapter()
