"""Persistent Xiaomi Mina authentication and speaker playback adapter."""

from dataclasses import dataclass
import asyncio
import base64
import hashlib
import json
import secrets
import time
from threading import Lock
from urllib.parse import urlencode, quote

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
        self._qr_sessions: dict[str, dict] = {}
        self._load_persisted_state()

    def _load_persisted_state(self) -> None:
        if not settings.auth_path.is_file():
            return
        try:
            data = json.loads(settings.auth_path.read_text(encoding="utf-8"))
            self.state.device_id = data.get("device_id", "")
            self.state.device_name = data.get("device_name", "小爱音箱")
            self.state.connected = False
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

    @staticmethod
    def _json_body(text: str) -> dict:
        payload = text[11:] if text.startswith("&&&START&&&") else text
        try:
            value = json.loads(payload.strip())
        except json.JSONDecodeError:
            return {}
        return value if isinstance(value, dict) else {}

    async def start_qr_login(self, session_id: str) -> dict:
        """Create a real Xiaomi QR session and retain its cookie jar for polling."""
        from aiohttp import ClientSession

        device_id = secrets.token_hex(8).upper()
        session = ClientSession()
        try:
            headers = {
                "User-Agent": f"Android-7.1.1-1.0.0-ONEPLUS A3010-136-{device_id} APP/xiaomi.smarthome",
                "Cookie": f"sdkVersion=3.8.6; deviceId={device_id}",
            }
            service_login = "https://account.xiaomi.com/pass/serviceLogin?sid=mijia&_json=true"
            async with session.get(service_login, headers=headers, ssl=False) as response:
                login_data = self._json_body(await response.text())
            sign = str(login_data.get("_sign", ""))
            qs = str(login_data.get("qs", ""))
            callback = str(login_data.get("callback", ""))
            if not sign or not qs or not callback:
                raise RuntimeError("小米账号接口没有返回二维码参数")

            params = {
                "_qrsize": "240",
                "qs": qs,
                "sid": "mijia",
                "_sign": sign,
                "callback": callback,
                "_json": "true",
                "_dc": str(int(time.time() * 1000)),
            }
            qr_endpoint = "https://account.xiaomi.com/longPolling/loginUrl?" + urlencode(params)
            async with session.get(qr_endpoint, headers={"User-Agent": headers["User-Agent"]}, ssl=False) as response:
                qr_data = self._json_body(await response.text())
            if int(qr_data.get("code", 0)) != 0:
                raise RuntimeError(str(qr_data.get("desc", "二维码创建失败")))
            login_url = str(qr_data.get("loginUrl", ""))
            poll_url = str(qr_data.get("lp", ""))
            if not login_url or not poll_url:
                raise RuntimeError("小米账号接口没有返回二维码地址")
            self._qr_sessions[session_id] = {
                "session": session,
                "device_id": device_id,
                "poll_url": poll_url,
                "poll_count": 0,
                "non_zero_streak": 0,
                "status": "waiting",
            }
            return {"ok": True, "login_url": login_url, "qrcode_url": str(qr_data.get("qr", "")) or login_url}
        except Exception:
            await session.close()
            raise

    async def _exchange_qr_token(self, qr: dict, pass_token: str, user_id: str) -> dict | None:
        """Exchange QR passToken for the micoapi service token used by MiNA."""
        session = qr["session"]
        device_id = qr["device_id"]
        cookies = {
            "passToken": pass_token,
            "userId": user_id,
            "deviceId": device_id,
            "sdkVersion": "3.8.6",
        }
        url = "https://account.xiaomi.com/pass/serviceLogin?sid=micoapi&_json=true"
        headers = {"User-Agent": f"Android-7.1.1-1.0.0-ONEPLUS A3010-136-{device_id} APP/xiaomi.smarthome"}
        async with session.get(url, headers=headers, cookies=cookies, ssl=False) as response:
            raw = await response.text()
            login_data = self._json_body(raw)
        location = str(login_data.get("location", ""))
        ssecurity = str(login_data.get("ssecurity", ""))
        nonce = str(login_data.get("nonce", ""))
        if not location or not ssecurity or not nonce:
            return None
        client_sign = base64.b64encode(hashlib.sha1(f"nonce={nonce}&{ssecurity}".encode()).digest()).decode()
        separator = "&" if "?" in location else "?"
        signed_location = f"{location}{separator}_userIdNeedEncrypt=true&clientSign={quote(client_sign)}"
        async with session.get(signed_location, headers=headers, ssl=False) as response:
            service_token = response.cookies.get("serviceToken")
            token = service_token.value if service_token else ""
        if not token:
            return None
        return {
            "deviceId": device_id,
            "userId": user_id,
            "passToken": pass_token,
            "micoapi": [ssecurity, token],
        }

    async def poll_qr_login(self, session_id: str) -> dict:
        """Poll one QR state and activate the Mina service after confirmation."""
        qr = self._qr_sessions.get(session_id)
        if not qr:
            return {"status": "expired", "message": "扫码会话不存在或已过期"}
        if qr["status"] in {"connected", "expired", "error"}:
            return {"status": qr["status"], "message": qr.get("message", "")}
        qr["poll_count"] += 1
        if qr["poll_count"] > 24:
            qr["status"] = "expired"
            await qr["session"].close()
            return {"status": "expired", "message": "二维码已过期，请重新生成"}
        try:
            headers = {"User-Agent": f"Android-7.1.1-1.0.0-ONEPLUS A3010-136-{qr['device_id']} APP/xiaomi.smarthome"}
            timeout = __import__("aiohttp").ClientTimeout(total=25)
            async with qr["session"].get(qr["poll_url"], headers=headers, timeout=timeout, ssl=False) as response:
                if response.status == 403:
                    qr["status"] = "expired"
                    await qr["session"].close()
                    return {"status": "expired", "message": "二维码已过期，请重新生成"}
                data = self._json_body(await response.text())
            code = int(data.get("code", 0))
            if code != 0:
                qr["non_zero_streak"] += 1
                if qr["non_zero_streak"] >= 2:
                    qr["status"] = "expired"
                    await qr["session"].close()
                    return {"status": "expired", "message": "二维码已过期，请重新生成"}
                return {"status": "waiting", "message": "等待扫码确认"}
            qr["non_zero_streak"] = 0
            pass_token = str(data.get("passToken", ""))
            user_id = str(data.get("userId", ""))
            if not pass_token or not user_id:
                return {"status": "waiting", "message": "已扫码，等待确认"}
            token = await self._exchange_qr_token(qr, pass_token, user_id)
            if not token:
                qr["status"] = "error"
                await qr["session"].close()
                return {"status": "error", "message": "扫码成功，但小米服务授权交换失败"}
            token_path = settings.auth_path.with_suffix(".mi.token")
            token_path.write_text(json.dumps(token, indent=2), encoding="utf-8")
            session = qr["session"]
            from miservice import MiAccount, MiNAService
            account = MiAccount(session, settings.xiaomi_account, settings.xiaomi_password, str(token_path))
            service = MiNAService(account)
            devices = await service.device_list()
            if not devices:
                qr["status"] = "error"
                await session.close()
                return {"status": "error", "message": "账号已授权，但没有找到小爱音箱"}
            selected = next((item for item in devices if item.get("deviceID") == settings.xiaomi_did), devices[0])
            with self._lock:
                self._account = account
                self._service = service
                self._session = session
                self.state.connected = True
                self.state.device_id = selected.get("deviceID", "")
                self.state.device_name = selected.get("alias") or selected.get("name") or "小爱音箱"
                self._save_state()
            qr["status"] = "connected"
            return {"status": "connected", "message": f"已连接 {self.state.device_name}"}
        except asyncio.TimeoutError:
            return {"status": "waiting", "message": "等待扫码确认"}
        except Exception as exc:
            qr["status"] = "error"
            qr["message"] = f"扫码登录失败：{exc.__class__.__name__}"
            await qr["session"].close()
            return {"status": "error", "message": qr["message"]}

    async def _connect_async(self) -> dict:
        try:
            from aiohttp import ClientSession
            from miservice import MiAccount, MiNAService

            token_path = settings.auth_path.with_suffix(".mi.token")
            has_saved_token = token_path.is_file()
            if not has_saved_token and (not settings.xiaomi_account or not settings.xiaomi_password):
                return {"ok": False, "message": "请扫码登录，或配置 XIAOMI_ACCOUNT 和 XIAOMI_PASSWORD"}
            session = ClientSession()
            account = MiAccount(session, settings.xiaomi_account, settings.xiaomi_password, str(token_path))
            if not await account.login("micoapi"):
                await session.close()
                return {"ok": False, "message": "小米账号登录失败，请重新扫码"}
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

    async def _ensure_service(self) -> bool:
        if self._service and self.state.connected:
            return True
        result = await self._connect_async()
        return bool(result.get("ok"))

    async def connect_async(self) -> dict:
        return await self._connect_async()

    def connect(self) -> dict:
        return asyncio.run(self.connect_async())

    async def play_url_async(self, title: str, url: str) -> dict:
        if not await self._ensure_service():
            return {"ok": False, "message": "小米登录状态已失效，请重新扫码连接"}
        try:
            result = await self._service.play_by_url(self.state.device_id, url, _type=2)
            if result.get("code") not in (None, 0):
                return {"ok": False, "message": "音箱拒绝了播放请求", "result": result}
            with self._lock:
                self.state.current_title = title
                self.state.playing = True
            return {"ok": True, "message": "已发送到小爱音箱", "result": result}
        except Exception as exc:
            self.state.connected = False
            return {"ok": False, "message": f"音箱播放失败：{exc.__class__.__name__}"}

    async def stop_async(self) -> dict:
        if not await self._ensure_service():
            return {"ok": False, "message": "小米登录状态已失效，请重新扫码连接"}
        try:
            result = await self._service.player_stop(self.state.device_id)
            with self._lock:
                self.state.playing = False
                self.state.current_title = "等待播放"
            return {"ok": True, "message": "已停止播放", "result": result}
        except Exception as exc:
            self.state.connected = False
            return {"ok": False, "message": f"停止播放失败：{exc.__class__.__name__}"}

    def play_url(self, title: str, url: str) -> dict:
        return asyncio.run(self.play_url_async(title, url))

    async def close(self) -> None:
        if self._session:
            await self._session.close()
            self._session = None

    def stop(self) -> dict:
        with self._lock:
            self.state.playing = False
            self.state.current_title = "等待播放"
        return {"ok": True, "message": "已停止播放"}


speaker = XiaomiAdapter()
