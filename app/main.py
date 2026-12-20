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
    return search_bilibili(request.query)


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
    return speaker.play_url(request.title, request.url)


@app.post("/api/stop")
async def stop() -> dict:
    return speaker.stop()


@app.post("/api/command")
async def command(request: CommandRequest) -> dict:
    parsed = parse_command(request.text)
    if parsed.intent == "play" and parsed.query:
        result = search_bilibili(parsed.query)
        first = (result.get("local") or result.get("results") or [None])[0]
        return {"parsed": parsed.__dict__, "search": result, "suggested": first}
    if parsed.intent == "stop":
        return {"parsed": parsed.__dict__, "action": speaker.stop()}
    return {"parsed": parsed.__dict__, "message": "这条口令没有触发播放拦截"}


@app.post("/api/auth/qr")
async def create_qr() -> dict:
    session_id = secrets.token_urlsafe(12)
    login_url = f"https://account.xiaomi.com/pass/serviceLogin?sid=xiaomusic&callback={settings.public_base_url}/api/auth/callback/{session_id}"
    try:
        import qrcode

        image = qrcode.make(login_url)
        output = io.BytesIO()
        image.save(output, format="PNG")
        qr_image = "data:image/png;base64," + base64.b64encode(output.getvalue()).decode()
    except Exception:
        qr_image = ""
    qr_sessions[session_id] = {"status": "pending", "created_at": time.time()}
    return {"session_id": session_id, "status": "pending", "qr_image": qr_image, "login_url": login_url, "message": "扫码流程已创建。完成小米授权后，填入 MINA_TOKEN 和 MINA_DEVICE_ID 可启用真实音箱播放。"}


@app.get("/api/auth/qr/{session_id}")
async def qr_status(session_id: str) -> dict:
    return qr_sessions.get(session_id, {"status": "expired"})
