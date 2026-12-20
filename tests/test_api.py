from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_root_and_status_routes():
    root_response = client.get("/")
    status_response = client.get("/api/status")
    assert root_response.status_code == 200
    assert "MiWave" in root_response.text
    assert status_response.status_code == 200
    assert "speaker" in status_response.json()


def test_local_only_search_does_not_call_remote_search():
    response = client.post("/api/search", json={"query": "__local_only__"})
    assert response.status_code == 200
    assert response.json()["source"] == "local"
    assert response.json()["results"] == []


def test_qr_route_returns_data_url():
    response = client.post("/api/auth/qr")
    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "pending"
    assert payload["qr_image"].startswith("data:image/png;base64,")
