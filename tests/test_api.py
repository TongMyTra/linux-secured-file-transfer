from fastapi.testclient import TestClient
from pathlib import Path
import pytest
from backend.main import app


def test_health_is_live():
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert response.json()["service"] == "SecureTransfer"


def test_api_requires_token_when_configured(monkeypatch):
    from backend import main
    token = "test-token-" + ("a" * 32)
    monkeypatch.setattr(main.settings, "api_token", token)
    assert TestClient(app).get("/api/dashboard").status_code == 401
    assert TestClient(app).get("/api/dashboard", headers={"X-API-Token": token}).status_code == 200


def test_api_fails_closed_when_tokens_are_unconfigured(monkeypatch):
    from backend import main
    monkeypatch.setattr(main.settings, "api_token", "")
    monkeypatch.setattr(main.settings, "sftp_api_token", "")
    assert TestClient(app).get("/api/dashboard").status_code == 503


def test_sftp_token_cannot_access_admin_routes(monkeypatch):
    from backend import main
    sftp_token = "sftp-token-" + ("b" * 32)
    monkeypatch.setattr(main.settings, "api_token", "admin-token-" + ("a" * 32))
    monkeypatch.setattr(main.settings, "sftp_api_token", sftp_token)
    monkeypatch.setattr(main.settings, "sftp_user", "transfer-user")
    assert TestClient(app).get(
        "/api/security", headers={"X-API-Token": sftp_token}
    ).status_code == 403


def test_audit_csv_escapes_spreadsheet_formulas(monkeypatch):
    from backend import main
    token = "admin-token-" + ("c" * 32)
    monkeypatch.setattr(main.settings, "api_token", token)
    monkeypatch.setattr(main.audit, "search", lambda **_: [{
        "id": 1, "ts": "2026-01-01T00:00:00Z", "event": "=1+1",
        "actor": "admin", "target": "", "status": "success", "detail": "@SUM(1,1)",
    }])
    response = TestClient(app).get("/api/audit/export", headers={"X-API-Token": token})
    assert response.status_code == 200
    assert "'=1+1" in response.text
    assert "'@SUM(1,1)" in response.text


def test_transfer_progress_is_not_visible_across_roles(monkeypatch):
    from backend import main
    transfer_id = "eb3cd63a-87e0-4210-8a2f-54401eac53ac"
    admin_token = "admin-token-" + ("d" * 32)
    sftp_token = "sftp-token-" + ("e" * 32)
    monkeypatch.setattr(main.settings, "api_token", admin_token)
    monkeypatch.setattr(main.settings, "sftp_api_token", sftp_token)
    monkeypatch.setattr(main.settings, "sftp_user", "transfer_user")
    main.transfer_progress.start(transfer_id, "transferring", 100, "admin")
    response = TestClient(app).get(
        f"/api/transfers/{transfer_id}", headers={"X-API-Token": sftp_token}
    )
    assert response.status_code == 404


def test_sftp_connector_disables_shell(monkeypatch):
    from backend import main
    monkeypatch.setattr(main.settings, "ssh_host", "192.0.2.10")
    monkeypatch.setattr(main.settings, "sftp_user", "transfer_user")
    monkeypatch.setattr(main.settings, "ssh_key", Path("/tmp/admin-key"))
    monkeypatch.setattr(main.settings, "sftp_ssh_key", Path("/tmp/sftp-key"))
    assert main.connector("sftp").allow_shell is False
    assert main.connector("admin").allow_shell is True


def test_sftp_connector_requires_its_own_identity(monkeypatch):
    from backend import main
    from backend.transfer import TransferError
    monkeypatch.setattr(main.settings, "sftp_user", "transfer_user")
    monkeypatch.setattr(main.settings, "sftp_ssh_key", None)
    with pytest.raises(TransferError, match="identity file"):
        main.connector("sftp")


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
        "/api/reconnect",
        "/api/settings",
        "/api/audit/export",
        "/api/transfers/{transfer_id}",
    }
    assert expected <= routes
