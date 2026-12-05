from fastapi.testclient import TestClient
from backend.main import app


def test_health_is_live():
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert response.json()["service"] == "SecureTransfer"


def test_api_requires_token_when_configured(monkeypatch):
    from backend import main
    monkeypatch.setattr(main.settings, "api_token", "test-token")
    assert TestClient(app).get("/api/dashboard").status_code == 401
    assert TestClient(app).get("/api/dashboard", headers={"X-API-Token": "test-token"}).status_code == 200


def test_frontend_api_contract_routes_exist():
    routes = {route.path for route in app.routes}
    expected = {
        "/api/connection",
        "/api/dashboard",
        "/api/terminal",
        "/api/security",
        "/api/audit",
        "/api/sftp",
        "/api/sftp/list",
        "/api/sftp/upload",
        "/api/sftp/download",
        "/api/sftp/mutate",
        "/api/scp/upload",
        "/api/scp/download",
    }
    assert expected <= routes
