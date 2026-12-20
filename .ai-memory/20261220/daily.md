# 2026-12-20

## MiWave implementation

- Created a FastAPI + static frontend project for Xiaomi speaker control, Bilibili search/download, local audio caching, and Feiniu NAS Docker Compose deployment
- Used a native static frontend to keep the NAS image small and avoid a second Node build service
- Added project-root path resolution to FastAPI static mounts so the app works when launched outside the repository root
- Added a local-only search sentinel used by the dashboard library refresh, preventing an unnecessary yt-dlp network search
- Added Git and Docker ignore rules and empty data-volume markers
- Known limitation remains that QR login presents Xiaomi authorization but does not automatically exchange credentials. Mina token and device ID must be configured manually
