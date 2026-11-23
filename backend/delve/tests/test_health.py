from fastapi.testclient import TestClient

from delve.main import app


def test_health_reports_status() -> None:
    res = TestClient(app).get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] in {"ok", "degraded"}
    assert body["db"] in {"up", "down"}
