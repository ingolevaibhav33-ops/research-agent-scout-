from fastapi.testclient import TestClient

from app.api import main as api


def test_scout_configuration_and_run_queue(session_factory, monkeypatch):
    monkeypatch.setattr(api, "init_db", lambda: None)

    def override_db():
        with session_factory() as session:
            yield session

    api.app.dependency_overrides[api.get_db] = override_db
    try:
        with TestClient(api.app) as client:
            created = client.post("/scout", json={"topic": "battery recycling", "interval_hours": 12})
            assert created.status_code == 201
            assert created.json()["topic"] == "battery recycling"
            assert client.post("/scout", json={"topic": "another topic"}).status_code == 409
            queued = client.post("/scout/run")
            assert queued.status_code == 202
            assert queued.json()["status"] == "queued"
            assert len(client.get("/runs").json()) == 1
            assert client.get("/health").json()["status"] == "ok"
    finally:
        api.app.dependency_overrides.clear()
