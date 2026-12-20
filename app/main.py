"""MiWave API and static web application."""

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import base64
import io
from pathlib import Path
import secrets
import time

from .bilibili import download_audio, search_bilibili
from .command_parser import parse_command
from .config import settings
from .library import scan_library
from .playback import playback
from .xiaomi import speaker


app = FastAPI(title="MiWave", version="0.1.0")
PROJECT_ROOT = Path(__file__).resolve().parent.parent
app.mount("/static", StaticFiles(directory=str(PROJECT_ROOT / "static")), name="static")
app.mount("/media", StaticFiles(directory=str(settings.music_dir)), name="media")

jobs: dict[str, dict] = {}
qr_sessions: dict[str, dict] = {}


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200)


class DownloadRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2000)


class PlayRequest(BaseModel):
    title: str
    url: str


class CommandRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200)


class BlacklistRequest(BaseModel):
    id: str = ""
    title: str = ""


def _filter_blocked(result: dict) -> dict:
    result["local"] = [item for item in result.get("local", []) if not playback.is_blocked(item)]
    result["results"] = [item for item in result.get("results", []) if not playback.is_blocked(item)]
    return result


async def _download_and_play(job_id: str, item: dict) -> None:
    jobs[job_id] = {"id": job_id, "status": "downloading", "title": item.get("title", ""), "message": "正在下载，完成后自动播放"}
    result = download_audio(item.get("url") or item.get("webpage_url", ""))
    if not result.get("ok"):
        jobs[job_id] = {"id": job_id, "status": "error", "message": result.get("message", "下载失败")}
        return
    local_item = (result.get("library") or [None])[0]
    if not local_item:
        jobs[job_id] = {"id": job_id, "status": "error", "message": "下载完成，但没有找到本地音频"}
        return
    playback.remove(item)
    play_result = await speaker.play_url_async(local_item["title"], settings.public_base_url + local_item["url"])
    jobs[job_id] = {"id": job_id, "status": "done" if play_result.get("ok") else "ready", "message": play_result.get("message", "已下载"), "local": local_item}


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(PROJECT_ROOT / "static" / "index.html")


@app.get("/api/status")
async def status() -> dict:
    return {"speaker": speaker.status(), "library_count": len(scan_library()), "jobs": list(jobs.values())[-5:]}


@app.post("/api/search")
async def search(request: SearchRequest) -> dict:
    if request.query == "__local_only__":
        return {"query": "", "local": scan_library(), "results": [], "source": "local"}
    return _filter_blocked(search_bilibili(request.query))


def _run_download(job_id: str, url: str) -> None:
    jobs[job_id] = {"id": job_id, "status": "downloading", "message": "正在下载并整理音频"}
    result = download_audio(url)
    jobs[job_id] = {"id": job_id, "status": "done" if result.get("ok") else "error", **result}


@app.post("/api/download")
async def download(request: DownloadRequest, background_tasks: BackgroundTasks) -> dict:
    job_id = secrets.token_urlsafe(8)
    jobs[job_id] = {"id": job_id, "status": "queued", "message": "已加入下载队列"}
    background_tasks.add_task(_run_download, job_id, request.url)
    return jobs[job_id]


@app.get("/api/jobs/{job_id}")
async def job(job_id: str) -> dict:
    if job_id not in jobs:
        raise HTTPException(404, "下载任务不存在")
    return jobs[job_id]


@app.post("/api/play")
async def play(request: PlayRequest) -> dict:
    item = {"title": request.title, "url": request.url, "id": request.url}
    if playback.is_blocked(item):
        return {"ok": False, "message": "这条内容已加入黑名单"}
    if request.url.startswith("/media/"):
        return await speaker.play_url_async(request.title, settings.public_base_url + request.url)
    job_id = secrets.token_urlsafe(8)
    playback.add(item)
    await _download_and_play(job_id, item)
    return {"ok": True, "status": "downloading", "job_id": job_id, "message": "已开始下载，完成后自动播放"}


@app.post("/api/stop")
async def stop() -> dict:
    return speaker.stop()


@app.post("/api/command")
async def command(request: CommandRequest) -> dict:
    parsed = parse_command(request.text)
    if parsed.intent == "play" and parsed.query:
        result = _filter_blocked(search_bilibili(parsed.query))
        first = (result.get("local") or result.get("results") or [None])[0]
        if first and first.get("local"):
            action = await speaker.play_url_async(first["title"], settings.public_base_url + first["url"])
            return {"parsed": parsed.__dict__, "search": result, "suggested": first, "action": action}
        if first:
            job_id = secrets.token_urlsafe(8)
            playback.add(first)
            await _download_and_play(job_id, first)
            return {"parsed": parsed.__dict__, "search": result, "suggested": first, "action": {"ok": True, "status": "downloading", "job_id": job_id}}
        return {"parsed": parsed.__dict__, "search": result, "message": "没有找到可播放内容"}
    if parsed.intent == "stop":
        return {"parsed": parsed.__dict__, "action": speaker.stop()}
    return {"parsed": parsed.__dict__, "message": "这条口令没有触发播放拦截"}


@app.get("/api/playback")
async def playback_status() -> dict:
    return playback.snapshot()


@app.post("/api/blacklist")
async def add_blacklist(request: BlacklistRequest) -> dict:
    item = request.model_dump()
    if not item["id"] and not item["title"]:
        raise HTTPException(400, "需要提供内容 id 或标题")
    return {"ok": True, "blacklist": playback.add_blacklist(item)}


@app.post("/api/next")
async def next_track() -> dict:
    item = playback.pop_next()
    if not item:
        return {"ok": False, "message": "播放队列为空"}
    if item.get("url", "").startswith("/media/"):
        return await speaker.play_url_async(item["title"], settings.public_base_url + item["url"])
    job_id = secrets.token_urlsafe(8)
    await _download_and_play(job_id, item)
    return {"ok": True, "status": "downloading", "job_id": job_id}


@app.post("/api/auth/qr")
async def create_qr() -> dict:
    session_id = secrets.token_urlsafe(12)
    login_url = speaker.login_url(session_id)
    try:
        import qrcode

        image = qrcode.make(login_url)
        output = io.BytesIO()
        image.save(output, format="PNG")
        qr_image = "data:image/png;base64," + base64.b64encode(output.getvalue()).decode()
    except Exception:
        qr_image = ""
    qr_sessions[session_id] = {"status": "pending", "created_at": time.time()}
    if settings.xiaomi_account and settings.xiaomi_password:
        result = await speaker.connect_async()
        qr_sessions[session_id] = {"status": "connected" if result.get("ok") else "error", "created_at": time.time(), "message": result.get("message", "")}
        return {"session_id": session_id, "status": qr_sessions[session_id]["status"], "qr_image": qr_image, "login_url": login_url, "message": result.get("message", "登录完成")}
    return {"session_id": session_id, "status": "pending", "qr_image": qr_image, "login_url": login_url, "message": "登录入口已创建。配置 XIAOMI_ACCOUNT 和 XIAOMI_PASSWORD 后，MiWave 会自动保存登录态并发现音箱。"}


@app.get("/api/auth/qr/{session_id}")
async def qr_status(session_id: str) -> dict:
    return qr_sessions.get(session_id, {"status": "expired"})
