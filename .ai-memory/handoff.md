# MiWave handoff

## Current state

- FastAPI backend and native static frontend are in `D:\Study\xiaoai`
- Authentication uses `miservice-fork` with persistent `auth.json` and `.mi.token` in `data/conf`
- Remote playback downloads first, scans the local library, then sends the local media URL to Mina
- Playback queue and blacklist persist in `data/conf/playback.json` and `data/conf/blacklist.json`

## Validation

- `python -m compileall -q app tests`
- `python -m pytest -q` passed 9 tests
- `docker compose config` passed
- ego-browser smoke test verified the dashboard, login dialog, and next/stop controls

## Known limitations

- Xiaomi QR login now follows the reference flow: serviceLogin, longPolling/loginUrl, QR polling, passToken exchange, `.mi.token` persistence, and Mina device discovery. `miservice-fork` is still used for the final Mina device calls
- Docker image build still requires a running Docker daemon
- External Mina playback requires `PUBLIC_BASE_URL` to be reachable by the speaker
