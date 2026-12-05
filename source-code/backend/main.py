from pathlib import Path
import os
import tempfile
from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from .audit import AuditLog
from .config import settings
from .metrics import snapshot
from .transfer import SSHTransfer, TransferError, safe_remote_path

app = FastAPI(title="SecureTransfer API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=False, allow_methods=["GET", "POST", "DELETE"], allow_headers=["*"])
audit = AuditLog(settings.audit_db)


def auth(x_api_token: str | None = Header(default=None)):
    if settings.api_token and x_api_token != settings.api_token:
        audit.record("api.auth", "unknown", "denied", detail="invalid API token")
        raise HTTPException(401, "Authentication required")
    return "operator"


def connector() -> SSHTransfer:
    return SSHTransfer(settings.ssh_host, settings.ssh_port, settings.ssh_user, settings.ssh_key, settings.ssh_known_hosts, settings.connect_timeout)


class Command(BaseModel):
    command: str = Field(min_length=1, max_length=100)


class SftpMutation(BaseModel):
    operation: str = Field(pattern="^(mkdir|delete|rename)$")
    path: str = Field(min_length=1, max_length=500)
    destination: str | None = Field(default=None, max_length=500)


@app.get("/api/health")
def health(): return {"service": "SecureTransfer", "status": "ok"}

@app.get("/api/dashboard")
def dashboard(_: str = Depends(auth)):
    data = snapshot()
    try:
        connection = connector().connection_info()
        data["ssh"] = {
            "active": connection["connected"],
            "value": "active" if connection["connected"] else "unavailable",
            "source": "live SSH connection",
        }
        data["connection"] = connection
    except Exception as exc:
        data["ssh"] = {"active": False, "value": "unavailable", "source": "live SSH connection", "error": str(exc)}
        data["connection"] = {"connected": False, "error": str(exc)}
    return data

@app.get("/api/security")
def security(_: str = Depends(auth)):
    remote = connector()
    try:
        sshd_config = remote.run_allowlisted("sudo -n sshd -T")
        ssh_service = remote.run_allowlisted("systemctl is-active ssh").strip()
        ufw_output = remote.run_allowlisted("sudo -n ufw status")
        fail2ban_output = remote.run_allowlisted("sudo -n fail2ban-client status")
        chroot_output = remote.run_allowlisted("sudo -n grep -R ChrootDirectory /etc/ssh/sshd_config.d")
    except TransferError as exc:
        raise HTTPException(502, f"Remote security check failed: {exc}") from exc

    def policy(required: str) -> str:
        if any(marker in sshd_config.lower() for marker in ("permission denied", "password is required", "interactive authentication is required", "not allowed", "not found")):
            return "unavailable"
        return "pass" if required in sshd_config else "fail"

    def command_status(output: str, success_marker: str) -> str:
        if any(marker in output.lower() for marker in ("command not found", "not found", "permission denied", "password is required", "interactive authentication is required", "not allowed")): return "unavailable"
        return "pass" if success_marker in output else "warn"

    try:
        remote_info = remote.connection_info()
    except TransferError as exc:
        raise HTTPException(502, f"Remote connection check failed: {exc}") from exc
    return {"checks": [
        {"name": "SSH Key Authentication", "status": policy("pubkeyauthentication yes"), "source": "remote sudo -n sshd -T"},
        {"name": "Root Login", "status": policy("permitrootlogin no"), "source": "remote sudo -n sshd -T"},
        {"name": "Password Authentication", "status": policy("passwordauthentication no"), "source": "remote sudo -n sshd -T"},
        {"name": "Chroot Jail", "status": "unavailable" if not settings.sftp_user else ("pass" if "ChrootDirectory" in chroot_output else "fail"), "source": "remote ssh_config.d; configure SECURETRANSFER_SFTP_USER"},
        {"name": "UFW Firewall", "status": command_status(ufw_output, "Status:"), "source": "remote ufw status"},
        {"name": "Fail2ban", "status": command_status(fail2ban_output, "Status"), "source": "remote fail2ban-client"},
    ], "ssh_service": {"active": ssh_service == "active", "value": ssh_service or "unknown", "source": "remote systemctl"}, "connection": remote_info}

@app.get("/api/audit")
def audit_events(_: str = Depends(auth)): return {"events": audit.recent()}

@app.get("/api/connection")
def connection(_: str = Depends(auth)):
    try:
        return connector().connection_info()
    except Exception as exc:
        return {"connected": False, "error": str(exc)}

@app.post("/api/terminal")
def terminal(payload: Command, _: str = Depends(auth)):
    try:
        output = connector().run_allowlisted(payload.command); audit.record("ssh.command", settings.ssh_user, "success", detail=payload.command); return {"output": output}
    except TransferError as exc:
        audit.record("ssh.command", settings.ssh_user, "denied", detail=str(exc)); raise HTTPException(403, str(exc))

@app.get("/api/sftp/list")
def sftp_list(path: str = ".", _: str = Depends(auth)):
    try: return connector().list(path)
    except Exception as exc: raise HTTPException(502, f"SFTP list failed: {exc}")

@app.get("/api/sftp")
def sftp_root(_: str = Depends(auth)):
    return sftp_list(".")

@app.post("/api/sftp/upload")
async def sftp_upload(remote_path: str, file: UploadFile = File(...), _: str = Depends(auth)):
    try:
        result = connector().put(file.file, remote_path); audit.record("sftp.upload", settings.ssh_user, "success", remote_path, str(result)); return result
    except Exception as exc: audit.record("sftp.upload", settings.ssh_user, "failed", remote_path, str(exc)); raise HTTPException(502, f"SFTP upload failed: {exc}")

@app.get("/api/sftp/download")
def sftp_download(remote_path: str, background_tasks: BackgroundTasks, _: str = Depends(auth)):
    temp = tempfile.NamedTemporaryFile(prefix="securetransfer-download-", delete=False)
    target = Path(temp.name); temp.close()
    try:
        result = connector().get(remote_path, target)
        filename = Path(safe_remote_path(remote_path)).name or "download"
        background_tasks.add_task(os.unlink, target)
        audit.record("sftp.download", settings.ssh_user, "success", remote_path, str(result))
        return FileResponse(target, filename=filename, media_type="application/octet-stream", background=background_tasks)
    except Exception as exc:
        target.unlink(missing_ok=True)
        audit.record("sftp.download", settings.ssh_user, "failed", remote_path, str(exc))
        raise HTTPException(502, f"SFTP download failed: {exc}")

@app.post("/api/sftp/mutate")
def sftp_mutate(payload: SftpMutation, _: str = Depends(auth)):
    try:
        result = connector().mutate(payload.operation, payload.path, payload.destination)
        audit.record(f"sftp.{payload.operation}", settings.ssh_user, "success", payload.path)
        return result
    except Exception as exc:
        audit.record(f"sftp.{payload.operation}", settings.ssh_user, "failed", payload.path, str(exc))
        raise HTTPException(502, f"SFTP {payload.operation} failed: {exc}")

@app.post("/api/scp/upload")
async def scp_upload(remote_path: str, file: UploadFile = File(...), _: str = Depends(auth)):
    try:
        result = connector().scp_put(file.file, remote_path)
        audit.record("scp.upload", settings.ssh_user, "success", remote_path, str(result))
        return result
    except TransferError as exc:
        audit.record("scp.upload", settings.ssh_user, "failed", remote_path, str(exc))
        raise HTTPException(502, str(exc))

@app.get("/api/scp/download")
def scp_download(remote_path: str, _: str = Depends(auth)):
    # OpenSSH 9+ scp defaults to SFTP; this endpoint deliberately uses Paramiko SFTP and exposes the same integrity contract.
    target = Path("data/downloads") / Path(safe_remote_path(remote_path)).name
    try:
        result = connector().get(remote_path, target); audit.record("scp.download", settings.ssh_user, "success", remote_path, str(result)); return {"file": str(target), **result}
    except TransferError as exc: raise HTTPException(502, str(exc))
