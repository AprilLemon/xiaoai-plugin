from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_root_and_status_routes():
    root_response = client.get("/")
    status_response = client.get("/api/status")
    assert root_response.status_code == 200
    assert "xiaoai-plugin" in root_response.text
    assert status_response.status_code == 200
    assert "speaker" in status_response.json()


def test_local_only_search_does_not_call_remote_search():
    response = client.post("/api/search", json={"query": "__local_only__"})
    assert response.status_code == 200
    assert response.json()["source"] == "local"
    assert response.json()["results"] == []


def test_search_route_returns_bilibili_results(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "search_bilibili", lambda query: {
        "query": query,
        "local": [],
        "results": [{"id": "BV1demo", "title": "儿歌示例", "url": "https://www.bilibili.com/video/BV1demo"}],
        "source": "bilibili",
    })
    response = client.post("/api/search", json={"query": "儿歌"})
    assert response.status_code == 200
    assert response.json()["source"] == "bilibili"
    assert response.json()["results"][0]["title"] == "儿歌示例"


def test_settings_route_persists_public_base_url(monkeypatch, tmp_path):
    from app import main

    monkeypatch.setattr(main.settings, "settings_path", tmp_path / "settings.json")
    monkeypatch.setattr(main.settings, "public_base_url", "")
    response = client.put("/api/settings", json={"public_base_url": "http://192.168.1.20:58090/"})
    assert response.status_code == 200
    assert response.json()["public_base_url"] == "http://192.168.1.20:58090"
    assert client.get("/api/settings").json()["public_base_url"] == "http://192.168.1.20:58090"


def test_qr_route_returns_data_url(monkeypatch):
    from app import main

    async def fake_start_qr_login(session_id):
        return {"ok": True, "login_url": "https://account.xiaomi.com/qr/demo", "qrcode_url": "https://account.xiaomi.com/qr/demo"}

    monkeypatch.setattr(main.speaker, "start_qr_login", fake_start_qr_login)
    response = client.post("/api/auth/qr")
    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "waiting"
    assert payload["qr_image"].startswith("data:image/png;base64,")


def test_qr_status_polls_and_returns_connected(monkeypatch):
    from app import main

    async def fake_start_qr_login(session_id):
        return {"ok": True, "login_url": "https://account.xiaomi.com/qr/demo", "qrcode_url": "https://account.xiaomi.com/qr/demo"}

    async def fake_poll_qr_login(session_id):
        return {"status": "connected", "message": "已连接 小爱音箱"}

    monkeypatch.setattr(main.speaker, "start_qr_login", fake_start_qr_login)
    monkeypatch.setattr(main.speaker, "poll_qr_login", fake_poll_qr_login)
    created = client.post("/api/auth/qr").json()
    response = client.get(f"/api/auth/qr/{created['session_id']}")
    assert response.status_code == 200
    assert response.json()["status"] == "connected"


def test_stop_route_uses_real_speaker_stop(monkeypatch):
    from app import main

    async def fake_stop_async():
        return {"ok": True, "message": "已停止播放"}

    monkeypatch.setattr(main.speaker, "stop_async", fake_stop_async)
    response = client.post("/api/stop")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_blacklist_route_persists_and_rejects_empty_payload(monkeypatch, tmp_path):
    from app import main

    monkeypatch.setattr(main.settings, "blacklist_path", tmp_path / "blacklist.json")
    main.playback.blacklist = set()
    response = client.post("/api/blacklist", json={"id": "api-test-item", "title": "测试跳过"})
    assert response.status_code == 200
    assert "api-test-item" in response.json()["blacklist"]
    invalid_response = client.post("/api/blacklist", json={})
    assert invalid_response.status_code == 400


def test_queue_routes_manage_stable_items(monkeypatch, tmp_path):
    from app import main

    monkeypatch.setattr(main.settings, "queue_path", tmp_path / "queue.json")
    main.playback.queue = []
    client.delete("/api/queue")
    response = client.post("/api/queue", json={"id": "queue-item", "title": "队列歌曲", "url": "/media/queue.mp3"})
    assert response.status_code == 200
    assert response.json()["item"]["id"] == "queue-item"
    assert client.get("/api/playback").json()["queue"][0]["title"] == "队列歌曲"
    removed = client.delete("/api/queue/queue-item")
    assert removed.status_code == 200
    assert removed.json()["playback"]["queue"] == []


def test_play_downloads_before_playing(monkeypatch):
    from app import main

    monkeypatch.setattr(main.settings, "public_base_url", "http://localhost:8090")

    async def fake_play_url_async(title, url):
        return {"ok": True, "message": f"played:{title}", "url": url}

    monkeypatch.setattr(main, "download_audio", lambda url: {
        "ok": True,
        "title": "下载后的歌曲",
        "library": [{"id": "downloaded", "title": "下载后的歌曲", "url": "/media/downloaded.mp3", "local": True}],
    })
    monkeypatch.setattr(main.speaker, "play_url_async", fake_play_url_async)
    response = client.post("/api/play", json={"title": "远程歌曲", "url": "https://example.com/audio"})
    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "queued"
    assert payload["id"] in main.jobs
    assert main.jobs[payload["id"]]["status"] == "done"
