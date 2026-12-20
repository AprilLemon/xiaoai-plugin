"""xiaoai-plugin API and static web application."""

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import base64
import io
from pathlib import Path
import secrets
import time
from urllib.parse import urlparse

from .bilibili import download_audio, search_bilibili
from .command_parser import parse_command
from .config import settings
from .library import scan_library
from .playback import playback
from .xiaomi import speaker


app = FastAPI(title="xiaoai-plugin", version="0.1.0")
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


class SettingsRequest(BaseModel):
    public_base_url: str = Field(min_length=8, max_length=500)


class QueueRequest(BaseModel):
    id: str = ""
    title: str = Field(min_length=1, max_length=500)
    url: str = Field(min_length=1, max_length=2000)
    webpage_url: str = ""


def _filter_blocked(result: dict) -> dict:
    result["local"] = [item for item in result.get("local", []) if not playback.is_blocked(item)]
    result["results"] = [item for item in result.get("results", []) if not playback.is_blocked(item)]
    return result


async def _download_and_play(job_id: str, item: dict) -> None:
    jobs[job_id] = {"id": job_id, "status": "downloading", "title": item.get("title", ""), "message": "正在下载，完成后自动播放"}
    try:
        result = download_audio(item.get("url") or item.get("webpage_url", ""))
        if not result.get("ok"):
            jobs[job_id] = {"id": job_id, "status": "error", "title": item.get("title", ""), "message": result.get("message", "下载失败")}
            playback.remove(item)
            return
        local_item = (result.get("library") or [None])[0]
        if not local_item:
            jobs[job_id] = {"id": job_id, "status": "error", "title": item.get("title", ""), "message": "下载完成，但没有找到本地音频"}
            playback.remove(item)
            return
        if not settings.public_base_url:
            jobs[job_id] = {"id": job_id, "status": "error", "title": item.get("title", ""), "message": "请先在设置中填写音箱访问地址"}
            playback.remove(item)
            return
        play_result = await speaker.play_url_async(local_item["title"], settings.public_base_url + local_item["url"])
        if play_result.get("ok"):
            playback.remove(item)
        jobs[job_id] = {"id": job_id, "status": "done" if play_result.get("ok") else "error", "message": play_result.get("message", "已下载"), "local": local_item}
    except Exception as exc:
        playback.remove(item)
        jobs[job_id] = {"id": job_id, "status": "error", "title": item.get("title", ""), "message": f"播放任务失败：{exc.__class__.__name__}"}


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(PROJECT_ROOT / "static" / "index.html")


@app.get("/api/status")
async def status() -> dict:
    return {"speaker": speaker.status(), "library_count": len(scan_library()), "jobs": list(jobs.values())[-5:]}


@app.get("/api/settings")
async def get_settings() -> dict:
    return {"public_base_url": settings.public_base_url}


@app.get("/api/library")
async def library(query: str = "") -> dict:
    items = scan_library(query)
    return {"query": query, "items": items, "count": len(items)}


@app.put("/api/settings")
async def update_settings(request: SettingsRequest) -> dict:
    public_base_url = request.public_base_url.strip().rstrip("/")
    parsed = urlparse(public_base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HTTPException(400, "音箱访问地址必须以 http:// 或 https:// 开头")
    return {"ok": True, "public_base_url": settings.save_public_base_url(public_base_url)}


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
async def play(request: PlayRequest, background_tasks: BackgroundTasks) -> dict:
    item = {"title": request.title, "url": request.url, "id": request.url}
    if playback.is_blocked(item):
        return {"ok": False, "message": "这条内容已加入黑名单"}
    if request.url.startswith("/media/"):
        if not settings.public_base_url:
            return {"ok": False, "message": "请先在设置中填写音箱访问地址"}
        return await speaker.play_url_async(request.title, settings.public_base_url + request.url)
    job_id = secrets.token_urlsafe(8)
    playback.add(item)
    jobs[job_id] = {"id": job_id, "status": "queued", "title": request.title, "message": "已加入播放任务"}
    background_tasks.add_task(_download_and_play, job_id, item)
    return jobs[job_id]


@app.post("/api/stop")
async def stop() -> dict:
    return await speaker.stop_async()


@app.post("/api/command")
async def command(request: CommandRequest, background_tasks: BackgroundTasks) -> dict:
    parsed = parse_command(request.text)
    if parsed.intent == "play" and parsed.query:
        result = _filter_blocked(search_bilibili(parsed.query))
        first = (result.get("local") or result.get("results") or [None])[0]
        if first and first.get("local"):
            if not settings.public_base_url:
                return {"parsed": parsed.__dict__, "search": result, "suggested": first, "message": "请先在设置中填写音箱访问地址"}
            action = await speaker.play_url_async(first["title"], settings.public_base_url + first["url"])
            return {"parsed": parsed.__dict__, "search": result, "suggested": first, "action": action}
        if first:
            job_id = secrets.token_urlsafe(8)
            playback.add(first)
            jobs[job_id] = {"id": job_id, "status": "queued", "title": first.get("title", ""), "message": "已加入播放任务"}
            background_tasks.add_task(_download_and_play, job_id, first)
            return {"parsed": parsed.__dict__, "search": result, "suggested": first, "action": jobs[job_id]}
        return {"parsed": parsed.__dict__, "search": result, "message": "没有找到可播放内容"}
    if parsed.intent == "stop":
        return {"parsed": parsed.__dict__, "action": await speaker.stop_async()}
    if parsed.intent == "next":
        return {"parsed": parsed.__dict__, "action": await _play_next(background_tasks)}
    if parsed.intent == "previous":
        return {"parsed": parsed.__dict__, "message": "暂未记录上一首，已保留当前队列"}
    return {"parsed": parsed.__dict__, "message": "这条口令没有触发播放拦截"}


@app.get("/api/playback")
async def playback_status() -> dict:
    return playback.snapshot()


@app.post("/api/queue")
async def enqueue(request: QueueRequest) -> dict:
    item_id = request.id.strip() or request.url
    item = {"id": item_id, "title": request.title.strip(), "url": request.url, "webpage_url": request.webpage_url}
    return {"ok": True, "item": item, "playback": {"queue": playback.add(item)}}


@app.delete("/api/queue/{item_id}")
async def remove_queue_item(item_id: str) -> dict:
    if not playback.remove_by_id(item_id):
        raise HTTPException(404, "队列中没有这条内容")
    return {"ok": True, "playback": playback.snapshot()}


@app.delete("/api/queue")
async def clear_queue() -> dict:
    playback.clear()
    return {"ok": True, "playback": playback.snapshot()}


@app.post("/api/blacklist")
async def add_blacklist(request: BlacklistRequest) -> dict:
    item = request.model_dump()
    if not item["id"] and not item["title"]:
        raise HTTPException(400, "需要提供内容 id 或标题")
    return {"ok": True, "blacklist": playback.add_blacklist(item)}


async def _play_next(background_tasks: BackgroundTasks | None = None) -> dict:
    item = playback.peek_next()
    if not item:
        return {"ok": False, "message": "播放队列为空"}
    if item.get("url", "").startswith("/media/"):
        if not settings.public_base_url:
            return {"ok": False, "message": "请先在设置中填写音箱访问地址"}
        result = await speaker.play_url_async(item["title"], settings.public_base_url + item["url"])
        if result.get("ok"):
            playback.remove(item)
        return result
    job_id = secrets.token_urlsafe(8)
    jobs[job_id] = {"id": job_id, "status": "queued", "title": item.get("title", ""), "message": "已加入播放任务"}
    if background_tasks is None:
        await _download_and_play(job_id, item)
    else:
        background_tasks.add_task(_download_and_play, job_id, item)
    return jobs[job_id]


@app.post("/api/next")
async def next_track(background_tasks: BackgroundTasks) -> dict:
    return await _play_next(background_tasks)


@app.post("/api/auth/qr")
async def create_qr() -> dict:
    session_id = secrets.token_urlsafe(12)
    try:
        qr = await speaker.start_qr_login(session_id)
        import qrcode

        image = qrcode.make(qr["login_url"])
        output = io.BytesIO()
        image.save(output, format="PNG")
        qr_image = "data:image/png;base64," + base64.b64encode(output.getvalue()).decode()
        qr_sessions[session_id] = {"status": "waiting", "created_at": time.time()}
        return {"session_id": session_id, "status": "waiting", "qr_image": qr_image, "login_url": qr["login_url"], "message": "请使用小米 App 扫码，页面会自动等待确认并保存登录态"}
    except Exception:
        qr_sessions[session_id] = {"status": "error", "created_at": time.time(), "message": "二维码创建失败，请稍后重试"}
        return {"session_id": session_id, "status": "error", "qr_image": "", "login_url": "", "message": "二维码创建失败，请稍后重试"}


@app.get("/api/auth/qr/{session_id}")
async def qr_status(session_id: str) -> dict:
    result = await speaker.poll_qr_login(session_id)
    qr_sessions[session_id] = {**qr_sessions.get(session_id, {}), **result}
    return {"session_id": session_id, **result}
