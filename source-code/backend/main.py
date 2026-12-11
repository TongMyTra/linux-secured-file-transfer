import csv
import hmac
import io
import os
import re
import tempfile
import uuid
from contextlib import suppress
from datetime import date
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .audit import AuditLog
from .config import settings
from .progress import transfer_progress
from .transfer import SSHTransfer, TransferError, safe_remote_path

app = FastAPI(title="SecureTransfer API", version="1.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-API-Token"],
    expose_headers=["Content-Disposition", "Content-Length", "X-Content-SHA256", "X-Transfer-Details"],
)
audit = AuditLog(settings.audit_db)


class Command(BaseModel):
    command: str = Field(min_length=1, max_length=100)


class SftpMutation(BaseModel):
    operation: str = Field(pattern="^(mkdir|delete|rename)$")
    path: str = Field(min_length=1, max_length=500)
    destination: str | None = Field(default=None, max_length=500)


def auth(x_api_token: str | None = Header(default=None)) -> str:
    if not settings.api_token and not settings.sftp_api_token:
        raise HTTPException(503, "API authentication is not configured.")
    if any(token and len(token) < 32 for token in (settings.api_token, settings.sftp_api_token)):
        raise HTTPException(503, "Configured API tokens must contain at least 32 characters.")
    if settings.api_token and settings.sftp_api_token and hmac.compare_digest(
        settings.api_token, settings.sftp_api_token
    ):
        raise HTTPException(503, "Admin and SFTP API tokens must be different.")
    if not x_api_token:
        raise HTTPException(401, "Authentication required.")
    if settings.api_token and hmac.compare_digest(x_api_token, settings.api_token):
        return "admin"
    if settings.sftp_api_token and hmac.compare_digest(x_api_token, settings.sftp_api_token):
        if not settings.sftp_user:
            raise HTTPException(503, "SFTP user is not configured.")
        return "sftp"
    audit.record("api.auth", "unknown", "denied", detail="invalid API token")
    raise HTTPException(401, "Authentication required.")


def require_admin(role: str = Depends(auth)) -> str:
    if role != "admin":
        raise HTTPException(403, "Administrator role required.")
    return role


def connector(role: str = "admin") -> SSHTransfer:
    username = settings.sftp_user if role == "sftp" else settings.ssh_user
    if not username:
        raise TransferError("SSH account is not configured")
    key_file = settings.sftp_ssh_key if role == "sftp" else settings.ssh_key
    if not key_file:
        raise TransferError(f"An explicit SSH identity file is not configured for the {role} role")
    return SSHTransfer(
        settings.ssh_host,
        settings.ssh_port,
        username,
        key_file,
        settings.ssh_known_hosts,
        settings.connect_timeout,
        allow_shell=role != "sftp",
    )


def _transfer_error(exc: TransferError) -> HTTPException:
    message = str(exc)
    if any(marker in message.lower() for marker in ("outside", "path", "protected", "symlink", "unsupported")):
        return HTTPException(400, message)
    if "already exists" in message:
        return HTTPException(409, message)
    return HTTPException(502, message)


def _transfer_id(value: str | None) -> str:
    if value is None:
        return str(uuid.uuid4())
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise HTTPException(400, "transfer_id must be a UUID.") from exc


def _progress_callback(transfer_id: str):
    def update(transferred: int, total: int, bytes_per_second: float) -> None:
        transfer_progress.update(transfer_id, transferred, total, bytes_per_second)
    return update


def _start_transfer(transfer_id: str, total: int, role: str) -> None:
    if not transfer_progress.start(transfer_id, "connecting", total, role):
        raise HTTPException(409, "transfer_id is already in use.")


def _require_upload_size(file: UploadFile) -> None:
    if file.size is not None and file.size > settings.max_upload_bytes:
        raise HTTPException(413, "File exceeds the configured upload limit.")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"service": "SecureTransfer", "status": "ok"}


@app.get("/api/dashboard")
def dashboard(_: str = Depends(require_admin)):
    try:
        data = connector().system_snapshot()
        data["connection"] = {
            "connected": True,
            "username": settings.ssh_user,
            "host": settings.ssh_host,
            "port": settings.ssh_port,
            "host_key_verified": True,
        }
        return data
    except TransferError as exc:
        return {
            "cpu_percent": None,
            "memory_percent": None,
            "disk_percent": None,
            "uptime_seconds": None,
            "hostname": None,
            "ssh": {"active": False, "value": "offline", "source": "live SSH connection"},
            "connection": {"connected": False},
            "source": "live Ubuntu Server over SSH",
            "error": str(exc),
        }


@app.get("/api/connection")
def connection(role: str = Depends(auth)):
    try:
        return connector(role).connection_info()
    except TransferError as exc:
        return {"connected": False, "host_key_verified": False, "error": str(exc)}


@app.post("/api/reconnect")
def reconnect(_: str = Depends(require_admin)):
    try:
        result = connector().connection_info()
        audit.record("ssh.reconnect", settings.ssh_user, "success", settings.ssh_host)
        return result
    except TransferError as exc:
        audit.record("ssh.reconnect", settings.ssh_user, "failed", settings.ssh_host)
        raise HTTPException(502, "SSH reconnect failed. Check server reachability, host key and configured identity.") from exc


@app.get("/api/settings")
def get_settings(_: str = Depends(require_admin)):
    return {
        "ssh_host": settings.ssh_host,
        "ssh_port": settings.ssh_port,
        "ssh_user": settings.ssh_user,
        "sftp_user": settings.sftp_user or None,
        "ssh_key_configured": bool(settings.ssh_key and settings.ssh_key.expanduser().is_file()),
        "sftp_ssh_key_configured": bool(
            settings.sftp_ssh_key and settings.sftp_ssh_key.expanduser().is_file()
        ),
        "known_hosts_configured": bool(
            settings.ssh_known_hosts and settings.ssh_known_hosts.expanduser().is_file()
        ),
        "api_auth_configured": bool(settings.api_token),
        "sftp_auth_configured": bool(settings.sftp_api_token and settings.sftp_user),
        "cors_origins": settings.origins,
        "source": "backend environment; secrets are not returned",
    }


@app.get("/api/terminal/commands")
def terminal_commands(_: str = Depends(require_admin)):
    return {
        "commands": [
            "whoami", "hostname", "uptime", "id", "pwd", "df -h", "free -h",
            "systemctl is-active ssh", "sshd -T", "ufw status",
            "fail2ban-client status", "ss -ltn",
        ],
        "mode": "allow-listed read-only commands; arbitrary shell is disabled",
    }


@app.post("/api/terminal")
def terminal(payload: Command, _: str = Depends(require_admin)):
    try:
        output = connector().run_allowlisted(payload.command)
        audit.record("ssh.command", settings.ssh_user, "success", detail=payload.command)
        return {"output": output}
    except TransferError as exc:
        audit.record("ssh.command", settings.ssh_user, "denied", detail=str(exc))
        raise HTTPException(403, str(exc)) from exc


@app.get("/api/security")
def security(_: str = Depends(require_admin)):
    try:
        result = connector().security_snapshot(settings.sftp_user)
        audit.record("security.check", settings.ssh_user, "success")
        return result
    except TransferError as exc:
        audit.record("security.check", settings.ssh_user, "failed")
        raise HTTPException(502, "Could not read live security state from Ubuntu Server.") from exc


def _audit_rows(
    query: str,
    event: str,
    status: str,
    since: date | None,
    until: date | None,
    limit: int,
) -> list[dict]:
    return audit.search(
        limit=limit,
        query=query,
        event=event,
        status=status,
        since=since,
        until=until,
    )


def _csv_safe_row(row: dict) -> dict:
    safe = {}
    for key, value in row.items():
        if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
            value = "'" + value
        safe[key] = value
    return safe


@app.get("/api/audit")
def audit_events(
    q: str = Query(default="", max_length=120),
    event: str = Query(default="", max_length=80),
    status: str = Query(default="", pattern="^(|success|failed|denied)$"),
    since: date | None = None,
    until: date | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    _: str = Depends(require_admin),
):
    if since and until and since > until:
        raise HTTPException(400, "'since' must be on or before 'until'.")
    return {
        "events": _audit_rows(q, event, status, since, until, limit),
        "filters": {"q": q, "event": event, "status": status, "since": since, "until": until},
    }


@app.get("/api/audit/export")
def audit_export(
    q: str = Query(default="", max_length=120),
    event: str = Query(default="", max_length=80),
    status: str = Query(default="", pattern="^(|success|failed|denied)$"),
    since: date | None = None,
    until: date | None = None,
    limit: int = Query(default=500, ge=1, le=500),
    _: str = Depends(require_admin),
):
    if since and until and since > until:
        raise HTTPException(400, "'since' must be on or before 'until'.")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(
        output,
        fieldnames=["id", "ts", "event", "actor", "target", "status", "detail"],
    )
    writer.writeheader()
    writer.writerows(
        _csv_safe_row(row) for row in _audit_rows(q, event, status, since, until, limit)
    )
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="securetransfer-audit.csv"'},
    )


@app.get("/api/transfers/{transfer_id}")
def transfer_status(transfer_id: str, role: str = Depends(auth)):
    transfer_id = _transfer_id(transfer_id)
    state = transfer_progress.get(transfer_id, role)
    if state is None:
        raise HTTPException(404, "Transfer was not found or has expired.")
    return state


@app.get("/api/sftp/list")
def sftp_list(path: str = ".", role: str = Depends(auth)):
    try:
        return connector(role).list(path)
    except TransferError as exc:
        raise _transfer_error(exc) from exc


@app.get("/api/sftp")
def sftp_root(role: str = Depends(auth)):
    return sftp_list(".", role)


@app.post("/api/sftp/upload")
async def sftp_upload(
    remote_path: str,
    transfer_id: str | None = None,
    file: UploadFile = File(...),
    role: str = Depends(auth),
):
    _require_upload_size(file)
    transfer_id = _transfer_id(transfer_id)
    _start_transfer(transfer_id, file.size or 0, role)
    try:
        result = await run_in_threadpool(
            connector(role).put,
            file.file,
            remote_path,
            None,
            _progress_callback(transfer_id),
            settings.max_upload_bytes,
        )
        transfer_progress.finish(transfer_id)
        audit.record("sftp.upload", role, "success", remote_path, f"sha256={result['sha256']}")
        return {**result, "transfer_id": transfer_id}
    except TransferError as exc:
        transfer_progress.fail(transfer_id, str(exc))
        audit.record("sftp.upload", role, "failed", remote_path)
        raise _transfer_error(exc) from exc
    finally:
        await file.close()


def _download_response(
    target: Path,
    filename: str,
    result: dict,
    background_tasks: BackgroundTasks,
):
    background_tasks.add_task(target.unlink, missing_ok=True)
    return FileResponse(
        target,
        filename=filename,
        media_type="application/octet-stream",
        headers={
            "X-Content-SHA256": result["sha256"],
            "X-Transfer-Details": (
                f"bytes={result['bytes']};seconds={result['seconds']};"
                f"bytes_per_second={result['bytes_per_second']};verified={str(result['verified']).lower()}"
            ),
        },
        background=background_tasks,
    )


def _local_temp() -> Path:
    handle = tempfile.NamedTemporaryFile(prefix="securetransfer-download-", delete=False)
    target = Path(handle.name)
    handle.close()
    return target


@app.get("/api/sftp/download")
def sftp_download(
    remote_path: str,
    background_tasks: BackgroundTasks,
    transfer_id: str | None = None,
    role: str = Depends(auth),
):
    transfer_id = _transfer_id(transfer_id)
    target = _local_temp()
    _start_transfer(transfer_id, 0, role)
    try:
        result = connector(role).get(
            remote_path,
            target,
            _progress_callback(transfer_id),
        )
        transfer_progress.finish(transfer_id)
        audit.record("sftp.download", role, "success", remote_path, f"sha256={result['sha256']}")
        return _download_response(target, Path(safe_remote_path(remote_path)).name, result, background_tasks)
    except TransferError as exc:
        transfer_progress.fail(transfer_id, str(exc))
        target.unlink(missing_ok=True)
        audit.record("sftp.download", role, "failed", remote_path)
        raise _transfer_error(exc) from exc


@app.post("/api/sftp/mutate")
def sftp_mutate(payload: SftpMutation, role: str = Depends(auth)):
    try:
        result = connector(role).mutate(payload.operation, payload.path, payload.destination)
        audit.record(f"sftp.{payload.operation}", role, "success", payload.path)
        return result
    except TransferError as exc:
        audit.record(f"sftp.{payload.operation}", role, "failed", payload.path)
        raise _transfer_error(exc) from exc


@app.post("/api/scp/upload")
async def scp_upload(
    remote_path: str,
    transfer_id: str | None = None,
    file: UploadFile = File(...),
    _: str = Depends(require_admin),
):
    _require_upload_size(file)
    transfer_id = _transfer_id(transfer_id)
    _start_transfer(transfer_id, file.size or 0, "admin")
    try:
        result = await run_in_threadpool(
            connector().scp_put,
            file.file,
            remote_path,
            _progress_callback(transfer_id),
            settings.max_upload_bytes,
        )
        transfer_progress.finish(transfer_id)
        audit.record("scp.upload", settings.ssh_user, "success", remote_path, f"sha256={result['sha256']}")
        return {**result, "transfer_id": transfer_id}
    except TransferError as exc:
        transfer_progress.fail(transfer_id, str(exc))
        audit.record("scp.upload", settings.ssh_user, "failed", remote_path)
        raise _transfer_error(exc) from exc
    finally:
        await file.close()


@app.get("/api/scp/download")
def scp_download(
    remote_path: str,
    background_tasks: BackgroundTasks,
    transfer_id: str | None = None,
    _: str = Depends(require_admin),
):
    transfer_id = _transfer_id(transfer_id)
    target = _local_temp()
    _start_transfer(transfer_id, 0, "admin")
    try:
        result = connector().scp_get(
            remote_path,
            target,
            _progress_callback(transfer_id),
        )
        transfer_progress.finish(transfer_id)
        audit.record("scp.download", settings.ssh_user, "success", remote_path, f"sha256={result['sha256']}")
        return _download_response(target, Path(safe_remote_path(remote_path)).name, result, background_tasks)
    except TransferError as exc:
        transfer_progress.fail(transfer_id, str(exc))
        target.unlink(missing_ok=True)
        audit.record("scp.download", settings.ssh_user, "failed", remote_path)
        raise _transfer_error(exc) from exc
