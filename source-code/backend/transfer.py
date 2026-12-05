import hashlib
import os
import posixpath
import shlex
import stat
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO

import paramiko


class TransferError(RuntimeError):
    pass


def safe_remote_path(value: str) -> str:
    if not value or "\\" in value or "\x00" in value:
        raise TransferError("Invalid remote path")
    if any(part == ".." for part in value.split("/")):
        raise TransferError("Path traversal is not allowed")
    return value


def _permissions(mode: int) -> str:
    return stat.filemode(mode)


class SSHTransfer:
    def __init__(self, host: str, port: int, username: str, key_file: Path | None, known_hosts: Path | None, timeout: float = 8):
        self.host, self.port, self.username = host, port, username
        self.key_file, self.known_hosts, self.timeout = key_file, known_hosts, timeout

    def _client(self) -> paramiko.SSHClient:
        if not self.host or not self.username:
            raise TransferError("SSH host and username must be configured in .env")
        client = paramiko.SSHClient()
        if not self.known_hosts or not self.known_hosts.expanduser().exists():
            raise TransferError("Known-hosts file is required; refusing unverified host key")
        client.load_host_keys(str(self.known_hosts.expanduser()))
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        kwargs = {"hostname": self.host, "port": self.port, "username": self.username, "timeout": self.timeout, "allow_agent": True, "look_for_keys": True}
        if self.key_file:
            kwargs["key_filename"] = str(self.key_file.expanduser())
        try:
            client.connect(**kwargs)
        except Exception as exc:
            raise TransferError(f"SSH connection failed: {exc}") from exc
        return client

    @staticmethod
    def _home(sftp: paramiko.SFTPClient) -> str:
        try:
            return sftp.normalize(".")
        except (OSError, IOError) as exc:
            raise TransferError(f"Cannot resolve the remote SFTP home: {exc}") from exc

    @classmethod
    def _resolve(cls, sftp: paramiko.SFTPClient, value: str) -> tuple[str, str]:
        safe_remote_path(value)
        home = cls._home(sftp)
        candidate = home if value in ("", ".") else (value if value.startswith("/") else posixpath.join(home, value))
        resolved = posixpath.normpath(candidate)
        if resolved != home and not resolved.startswith(home.rstrip("/") + "/"):
            raise TransferError("Path is outside the permitted SFTP home")
        return resolved, home

    @staticmethod
    def _protected(path: str, home: str) -> bool:
        relative = posixpath.relpath(path, home)
        parts = set(relative.split("/"))
        return ".ssh" in parts or "authorized_keys" in parts or posixpath.basename(path) in {"sshd_config", "sshd_config.d"}

    @classmethod
    def _guard_file_operation(cls, path: str, home: str) -> None:
        if cls._protected(path, home):
            raise TransferError("Operation denied for protected SSH or system configuration file")

    @staticmethod
    def _item(path: str, home: str, entry: paramiko.SFTPAttributes) -> dict:
        item_path = posixpath.join(path, entry.filename)
        return {"name": entry.filename, "path": item_path, "size": entry.st_size, "directory": stat.S_ISDIR(entry.st_mode), "mode": _permissions(entry.st_mode), "modified": datetime.fromtimestamp(entry.st_mtime, timezone.utc).isoformat(), "protected": SSHTransfer._protected(item_path, home)}

    def connection_info(self) -> dict:
        client = self._client()
        try:
            sftp = client.open_sftp(); home = self._home(sftp)
            return {"connected": True, "username": self.username, "home": home, "host": self.host, "port": self.port}
        finally:
            client.close()

    def list(self, path: str = ".") -> dict:
        client = self._client()
        try:
            sftp = client.open_sftp(); remote, home = self._resolve(sftp, path)
            entries = [self._item(remote, home, entry) for entry in sftp.listdir_attr(remote)]
            entries.sort(key=lambda item: (not item["directory"], item["name"].lower()))
            parent = home if remote == home else posixpath.dirname(remote)
            return {"home": home, "path": remote, "parent": parent, "items": entries}
        finally:
            client.close()

    def run_allowlisted(self, command: str) -> str:
        allowed = {"whoami", "hostname", "uptime", "id", "pwd", "df -h", "free -h", "systemctl is-active ssh", "sshd -T", "sudo -n sshd -T", "ufw status", "sudo -n ufw status", "fail2ban-client status", "sudo -n fail2ban-client status", "grep -R ChrootDirectory /etc/ssh/sshd_config.d", "sudo -n grep -R ChrootDirectory /etc/ssh/sshd_config.d"}
        if command not in allowed:
            raise TransferError("Command is not in the SSH terminal allow-list")
        client = self._client()
        try:
            _, stdout, stderr = client.exec_command(command, timeout=self.timeout)
            return stdout.read().decode(errors="replace") + stderr.read().decode(errors="replace")
        finally:
            client.close()

    def scp_put(self, stream: BinaryIO, remote_path: str) -> dict:
        safe_remote_path(remote_path)
        validation_client = self._client()
        try:
            sftp = validation_client.open_sftp(); remote, home = self._resolve(sftp, remote_path)
            self._guard_file_operation(remote, home)
        finally:
            validation_client.close()
        if not self.key_file or not self.known_hosts:
            raise TransferError("SCP requires an explicit identity and known_hosts file")
        digest, size = hashlib.sha256(), 0
        with tempfile.NamedTemporaryFile(prefix="securetransfer-", delete=False) as tmp:
            temp_name = tmp.name
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk); size += len(chunk); tmp.write(chunk)
        try:
            options = ["-o", f"UserKnownHostsFile={self.known_hosts.expanduser()}", "-o", "StrictHostKeyChecking=yes"]
            result = subprocess.run(["scp", "-P", str(self.port), "-i", str(self.key_file.expanduser()), *options, temp_name, f"{self.username}@{self.host}:{remote}"], capture_output=True, text=True, timeout=self.timeout * 10)
            if result.returncode != 0:
                raise TransferError(result.stderr.strip() or "scp failed")
            remote_result = subprocess.run(["ssh", "-p", str(self.port), "-i", str(self.key_file.expanduser()), *options, f"{self.username}@{self.host}", "sha256sum -- " + shlex.quote(remote)], capture_output=True, text=True, timeout=self.timeout)
            remote_digest = remote_result.stdout.split()[0] if remote_result.returncode == 0 and remote_result.stdout.split() else ""
            if remote_digest.lower() != digest.hexdigest().lower():
                raise TransferError("SHA-256 mismatch after SCP transfer")
            return {"bytes": size, "sha256": digest.hexdigest(), "verified": True, "protocol": "openssh-scp"}
        finally:
            os.unlink(temp_name)

    def put(self, stream: BinaryIO, remote_path: str, expected_sha256: str | None = None) -> dict:
        client = self._client()
        temp = None
        committed = False
        try:
            sftp = client.open_sftp(); remote, home = self._resolve(sftp, remote_path)
            self._guard_file_operation(remote, home)
            temp = remote + ".securetransfer.part"; sha = hashlib.sha256(); sent = 0; start = time.monotonic()
            with sftp.file(temp, "wb") as dest:
                while chunk := stream.read(1024 * 1024):
                    sha.update(chunk); dest.write(chunk); sent += len(chunk)
            digest = sha.hexdigest()
            if expected_sha256 and digest.lower() != expected_sha256.lower():
                raise TransferError("SHA-256 mismatch before commit")
            sftp.rename(temp, remote)
            committed = True
            if self._hash_remote(sftp, remote) != digest:
                raise TransferError("SHA-256 mismatch after SFTP transfer")
            return {"path": remote, "bytes": sent, "sha256": digest, "seconds": round(time.monotonic() - start, 3), "verified": True}
        except Exception:
            if 'sftp' in locals():
                cleanup_path = remote if committed else temp
                if cleanup_path:
                    try: sftp.remove(cleanup_path)
                    except (OSError, IOError): pass
            raise
        finally:
            client.close()

    @staticmethod
    def _hash_remote(sftp: paramiko.SFTPClient, remote: str) -> str:
        digest = hashlib.sha256()
        with sftp.file(remote, "rb") as source:
            while chunk := source.read(1024 * 1024):
                digest.update(chunk)
        return digest.hexdigest()

    def get(self, remote_path: str, target: Path) -> dict:
        client = self._client(); sha = hashlib.sha256(); received = 0; start = time.monotonic()
        try:
            sftp = client.open_sftp(); remote, home = self._resolve(sftp, remote_path)
            self._guard_file_operation(remote, home); target.parent.mkdir(parents=True, exist_ok=True)
            with sftp.file(remote, "rb") as source, target.open("wb") as dest:
                while chunk := source.read(1024 * 1024):
                    sha.update(chunk); dest.write(chunk); received += len(chunk)
            return {"path": remote, "bytes": received, "sha256": sha.hexdigest(), "seconds": round(time.monotonic() - start, 3), "verified": True}
        finally:
            client.close()

    def mutate(self, operation: str, path: str, destination: str | None = None) -> dict:
        client = self._client()
        try:
            sftp = client.open_sftp(); remote, home = self._resolve(sftp, path)
            self._guard_file_operation(remote, home)
            if operation == "mkdir": sftp.mkdir(remote, mode=0o700)
            elif operation == "delete":
                if stat.S_ISDIR(sftp.stat(remote).st_mode): sftp.rmdir(remote)
                else: sftp.remove(remote)
            elif operation == "rename" and destination:
                target, _ = self._resolve(sftp, destination); self._guard_file_operation(target, home); sftp.rename(remote, target)
            else: raise TransferError("Unsupported SFTP operation")
            return {"operation": operation, "path": remote, "success": True}
        except (OSError, IOError) as exc:
            raise TransferError(str(exc)) from exc
        finally:
            client.close()
