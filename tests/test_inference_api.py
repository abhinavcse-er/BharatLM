from fastapi.testclient import TestClient

from api import main


def test_root_describes_service():
    response = TestClient(main.app).get("/")
    assert response.status_code == 200
    assert response.json()["service"] == "bharatlm-inference"


def test_health_returns_503_without_checkpoint(monkeypatch):
    monkeypatch.setattr(main, "_model", None)
    monkeypatch.setattr(main, "_tokenizer", None)
    monkeypatch.setattr(main, "_load_error", "checkpoint missing")
    response = TestClient(main.app).get("/health")
    assert response.status_code == 503
