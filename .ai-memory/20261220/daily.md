# 2026-12-20

## MiWave implementation

- Created a FastAPI + static frontend project for Xiaomi speaker control, Bilibili search/download, local audio caching, and Feiniu NAS Docker Compose deployment
- Used a native static frontend to keep the NAS image small and avoid a second Node build service
- Added project-root path resolution to FastAPI static mounts so the app works when launched outside the repository root
- Added a local-only search sentinel used by the dashboard library refresh, preventing an unnecessary yt-dlp network search
- Added Git and Docker ignore rules and empty data-volume markers
- Replaced manual Mina token/device ID settings with `XIAOMI_ACCOUNT`, `XIAOMI_PASSWORD`, and optional `XIAOMI_DID`; the adapter persists `auth.json` and `.mi.token` under the configuration volume
- Added persistent playback queue and blacklist storage, download-first `/api/play`, `/api/next`, and `/api/blacklist` routes, plus frontend skip and next controls
- Added regression coverage for blacklist behavior and download-before-play sequencing; compile, pytest, Docker Compose, and ego-browser dashboard checks passed
- Followed the Songloft MIoT reference implementation and added Xiaomi QR creation, long-poll status checks, passToken-to-micoapi token exchange, token persistence, and automatic device discovery in the existing FastAPI service
- The QR flow is implemented in MiWave itself; no Songloft plugin project was added

## [19:30] - Bug 修复: 搜索真实来源与二维码重复展示

- **文件**: app/bilibili.py, static/app.js, static/index.html, tests/test_api.py, tests/test_bilibili.py
- **决策**: Bilibili 公共搜索接口优先，yt-dlp 仅在接口失败时兜底；二维码只保留设备页内联展示，移除重复弹窗
- **验证**: 已完成真实接口复现，Bilibili API 稳定返回 B 站结果；18 项测试通过，浏览器确认搜索展示 8 条结果且二维码只有设备页内联展示
