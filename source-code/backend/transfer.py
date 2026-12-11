import errno
import base64
import hashlib
import os
import posixpath
import pty
import re
import select
import shlex
import stat
import struct
import subprocess
import tempfile
import termios
import time
from contextlib import suppress
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO, Callable

import paramiko

ProgressCallback = Callable[[int, int, float], None]
SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9._-]+$")


class TransferError(RuntimeError):
    pass


def safe_remote_path(value: str) -> str:
    if not value or "\x00" in value or "\\" in value or value.startswith("//"):
        raise TransferError("Invalid remote path")
    if value == ".":
        return value

    components = value.lstrip("/").split("/")
    if any(
        component in {"", ".", ".."} or not SAFE_COMPONENT.fullmatch(component)
        for component in components
    ):
        raise TransferError("Remote path contains an unsupported or unsafe component")
    return value


def _permissions(mode: int) -> str:
    return stat.filemode(mode)


class SSHTransfer:
    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        key_file: Path | None,
        known_hosts: Path | None,
        timeout: float = 8,
        allow_shell: bool = True,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.key_file = key_file
        self.known_hosts = known_hosts
        self.timeout = timeout
        self.allow_shell = allow_shell

    def _client(self) -> paramiko.SSHClient:
        if not self.host or not self.username:
            raise TransferError("SSH host and username must be configured in .env")
        if not self.known_hosts or not self.known_hosts.expanduser().is_file():
            raise TransferError("Known-hosts file is required; refusing an unverified host key")
        if not self.key_file:
            raise TransferError("An explicit SSH identity file is required")
        if not self.key_file.expanduser().is_file():
            raise TransferError("Configured SSH identity file does not exist")

        client = paramiko.SSHClient()
        client.load_host_keys(str(self.known_hosts.expanduser()))
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        kwargs: dict[str, object] = {
            "hostname": self.host,
            "port": self.port,
            "username": self.username,
            "timeout": self.timeout,
            "banner_timeout": self.timeout,
            "auth_timeout": self.timeout,
            "allow_agent": True,
            "look_for_keys": False,
        }
        if self.key_file:
            kwargs["key_filename"] = str(self.key_file.expanduser())
        try:
            client.connect(**kwargs)
        except (OSError, paramiko.SSHException) as exc:
            client.close()
            raise TransferError(f"SSH connection failed: {exc}") from exc
        return client

    @staticmethod
    def _home(sftp: paramiko.SFTPClient) -> str:
        try:
            return posixpath.normpath(sftp.normalize("."))
        except (OSError, IOError) as exc:
            raise TransferError(f"Cannot resolve the remote SFTP home: {exc}") from exc

    @classmethod
    def _resolve_path(cls, sftp: paramiko.SFTPClient, value: str) -> tuple[str, str]:
        safe_remote_path(value)
        home = cls._home(sftp)
        if value in ("", "."):
            return home, home

        candidate = value if value.startswith("/") else posixpath.join(home, value)
        candidate = posixpath.normpath(candidate)
        if candidate != home and not candidate.startswith(home.rstrip("/") + "/"):
            raise TransferError("Path is outside the permitted SFTP home")

        relative = posixpath.relpath(candidate, home)
        parts = [] if relative == "." else relative.split("/")
        current = home
        for index, part in enumerate(parts):
            current = posixpath.join(current, part)
            try:
                attrs = sftp.lstat(current)
            except OSError as exc:
                if SSHTransfer._is_missing(exc) and index == len(parts) - 1:
                    return candidate, home
                if SSHTransfer._is_missing(exc):
                    raise TransferError("Remote path component does not exist") from exc
                raise TransferError(f"Cannot inspect remote path component: {exc}") from exc
            if stat.S_ISLNK(attrs.st_mode):
                raise TransferError("Symlink paths are not permitted")

        try:
            resolved = posixpath.normpath(sftp.normalize(candidate))
        except (OSError, IOError) as exc:
            raise TransferError(f"Cannot resolve remote path: {exc}") from exc
        if resolved != home and not resolved.startswith(home.rstrip("/") + "/"):
            raise TransferError("Symlink target is outside the permitted SFTP home")
        return resolved, home

    @staticmethod
    def _protected(path: str, home: str) -> bool:
        relative = posixpath.relpath(path, home)
        parts = set(relative.split("/"))
        return (
            ".ssh" in parts
            or "authorized_keys" in parts
            or posixpath.basename(path) in {"sshd_config", "sshd_config.d"}
        )

    @classmethod
    def _guard_file_operation(cls, path: str, home: str) -> None:
        if cls._protected(path, home):
            raise TransferError("Operation denied for protected SSH or system configuration file")

    @staticmethod
    def _is_missing(exc: OSError) -> bool:
        return getattr(exc, "errno", None) == errno.ENOENT or "no such file" in str(exc).lower()

    @classmethod
    def _guard_new_target(cls, sftp: paramiko.SFTPClient, path: str, home: str) -> None:
        cls._guard_file_operation(path, home)
        try:
            attrs = sftp.lstat(path)
        except OSError as exc:
            if cls._is_missing(exc):
                return
            raise TransferError(f"Cannot inspect remote destination: {exc}") from exc
        if stat.S_ISLNK(attrs.st_mode):
            raise TransferError("Destination is a symlink")
        raise TransferError("Remote destination already exists; overwrites are not allowed")

    @staticmethod
    def _item(path: str, home: str, entry: paramiko.SFTPAttributes) -> dict:
        item_path = posixpath.join(path, entry.filename)
        mode = entry.st_mode or 0
        try:
            safe_remote_path(item_path)
            operable = True
        except TransferError:
            operable = False
        return {
            "name": entry.filename,
            "path": item_path,
            "operable": operable,
            "size": entry.st_size or 0,
            "directory": stat.S_ISDIR(mode),
            "symlink": stat.S_ISLNK(mode),
            "mode": _permissions(mode),
            "modified": datetime.fromtimestamp(entry.st_mtime or 0, timezone.utc).isoformat(),
            "protected": SSHTransfer._protected(item_path, home),
        }

    @staticmethod
    def _run_command(client: paramiko.SSHClient, command: str) -> tuple[str, str, int]:
        try:
            _, stdout, stderr = client.exec_command(command, timeout=15)
            status = stdout.channel.recv_exit_status()
            return (
                stdout.read().decode("utf-8", errors="replace"),
                stderr.read().decode("utf-8", errors="replace"),
                status,
            )
        except (OSError, paramiko.SSHException) as exc:
            raise TransferError(f"Remote SSH command failed: {exc}") from exc

    def connection_info(self) -> dict:
        client = self._client()
        try:
            sftp = client.open_sftp()
            try:
                home = self._home(sftp)
            finally:
                sftp.close()
            hostname = None
            if self.allow_shell:
                hostname_output, _, status = self._run_command(client, "hostname")
                if status != 0:
                    raise TransferError("Could not read the remote hostname")
                hostname = hostname_output.strip()
            transport = client.get_transport()
            remote_key = transport.get_remote_server_key() if transport else None
            key_type = remote_key.get_name() if remote_key else "unknown"
            key_fingerprint = (
                "SHA256:" + base64.b64encode(hashlib.sha256(remote_key.asbytes()).digest()).decode().rstrip("=")
                if remote_key else "unavailable"
            )
            return {
                "connected": True,
                "username": self.username,
                "home": home,
                "host": self.host,
                "hostname": hostname,
                "port": self.port,
                "host_key_verified": True,
                "host_key_type": key_type,
                "host_key_fingerprint": key_fingerprint,
            }
        except (OSError, IOError, paramiko.SSHException) as exc:
            raise TransferError(f"SSH connection verification failed: {exc}") from exc
        finally:
            client.close()

    def system_snapshot(self) -> dict:
        client = self._client()
        try:
            before, _, status = self._run_command(client, "cat /proc/stat")
            if status != 0:
                raise TransferError("Could not read remote CPU counters")
            time.sleep(0.2)
            after, _, status = self._run_command(client, "cat /proc/stat")
            if status != 0:
                raise TransferError("Could not read remote CPU counters")

            meminfo, _, status = self._run_command(client, "cat /proc/meminfo")
            if status != 0:
                raise TransferError("Could not read remote memory information")
            disk, _, status = self._run_command(client, "df -Pk /")
            if status != 0:
                raise TransferError("Could not read remote disk usage")
            uptime, _, status = self._run_command(client, "cat /proc/uptime")
            if status != 0:
                raise TransferError("Could not read remote uptime")
            hostname, _, _ = self._run_command(client, "hostname")
            kernel, _, _ = self._run_command(client, "uname -sr")
            service, _, service_status = self._run_command(client, "systemctl is-active ssh")
            listeners, _, listener_status = self._run_command(client, "ss -ltn")
        except (OSError, IOError, paramiko.SSHException) as exc:
            raise TransferError(f"Could not read live server telemetry: {exc}") from exc
        finally:
            client.close()

        def cpu_values(text: str) -> tuple[int, int]:
            fields = text.splitlines()[0].split()
            counters = [int(value) for value in fields[1:]]
            return sum(counters), counters[3] + (counters[4] if len(counters) > 4 else 0)

        total_before, idle_before = cpu_values(before)
        total_after, idle_after = cpu_values(after)
        total_delta = total_after - total_before
        cpu_percent = (
            round(100 * (1 - (idle_after - idle_before) / total_delta), 1)
            if total_delta > 0 else None
        )
        memory = {
            line.split(":", 1)[0]: int(line.split()[1])
            for line in meminfo.splitlines()
            if ":" in line and len(line.split()) >= 2
        }
        total_kb = memory.get("MemTotal", 0)
        available_kb = memory.get("MemAvailable", 0)
        disk_lines = disk.splitlines()
        disk_values = disk_lines[1].split() if len(disk_lines) > 1 else []
        if len(disk_values) < 6:
            raise TransferError("Unexpected output from remote df command")
        uptime_values = uptime.split()
        if not uptime_values:
            raise TransferError("Unexpected output from remote uptime command")
        return {
            "cpu_percent": cpu_percent,
            "memory_percent": (
                round(100 * (total_kb - available_kb) / total_kb, 1)
                if total_kb > 0 else None
            ),
            "memory_total_kb": total_kb,
            "memory_available_kb": available_kb,
            "disk_percent": disk_values[4].rstrip("%"),
            "disk_total_kb": int(disk_values[1]),
            "disk_used_kb": int(disk_values[2]),
            "disk_available_kb": int(disk_values[3]),
            "uptime_seconds": int(float(uptime_values[0])),
            "hostname": hostname.strip(),
            "kernel": kernel.strip(),
            "ssh": {
                "active": service_status == 0 and service.strip() == "active",
                "value": service.strip() or "unknown",
                "source": "remote systemctl",
                "listening": listeners.splitlines() if listener_status == 0 else [],
            },
            "source": "live Ubuntu Server over SSH",
        }
    def security_snapshot(self, sftp_username: str = "") -> dict:
        client = self._client()
        try:
            transport = client.get_transport()
            remote_key = transport.get_remote_server_key() if transport else None
            host_key_type = remote_key.get_name() if remote_key else "unknown"
            host_key_fingerprint = (
                "SHA256:" + base64.b64encode(hashlib.sha256(remote_key.asbytes()).digest()).decode().rstrip("=")
                if remote_key else "unavailable"
            )
            sshd_config, sshd_error, sshd_status = self._run_command(client, "sshd -T")
            sshd_test, sshd_test_error, sshd_test_status = self._run_command(client, "sshd -t")
            service, service_error, service_status = self._run_command(
                client, "systemctl is-active ssh"
            )
            ufw, ufw_error, ufw_status = self._run_command(client, "ufw status")
            fail2ban, fail2ban_error, fail2ban_status = self._run_command(
                client, "fail2ban-client status"
            )
            version, version_error, version_status = self._run_command(client, "ssh -V")
            chroot = ""
            chroot_error = ""
            chroot_status = 127
            if sftp_username:
                command = (
                    "sshd -T -C "
                    f"user={sftp_username},host=localhost,addr=127.0.0.1"
                )
                chroot, chroot_error, chroot_status = self._run_command(client, command)
        except (OSError, IOError, paramiko.SSHException) as exc:
            raise TransferError(f"Could not read live security configuration: {exc}") from exc
        finally:
            client.close()

        policy = {
            key: value
            for line in sshd_config.splitlines()
            if len(parts := line.split(None, 1)) == 2
            for key, value in [parts]
        }
        chroot_policy = {
            key: value
            for line in chroot.splitlines()
            if len(parts := line.split(None, 1)) == 2
            for key, value in [parts]
        }

        def check(name: str, status: str, observed: str, source: str) -> dict[str, str]:
            return {"name": name, "status": status, "observed": observed, "source": source}

        checks = [
            check(
                "Effective SSH policy parsed",
                "pass" if sshd_status == 0 and bool(policy) else "fail",
                "available" if sshd_status == 0 and bool(policy) else sshd_error.strip() or "unavailable",
                "remote sshd -T",
            ),
            check(
                "Public-key authentication",
                "pass" if policy.get("pubkeyauthentication") == "yes" else "fail",
                policy.get("pubkeyauthentication", "unavailable"),
                "remote sshd -T",
            ),
            check(
                "Empty passwords disabled",
                "pass" if policy.get("permitemptypasswords") == "no" else "fail",
                policy.get("permitemptypasswords", "unavailable"),
                "remote sshd -T",
            ),
            check(
                "Verified Ed25519 host key",
                "pass" if host_key_type == "ssh-ed25519" else "warn",
                f"{host_key_type} ({host_key_fingerprint})",
                "verified SSH transport host key",
            ),
            check(
                "Root SSH login disabled",
                "pass" if policy.get("permitrootlogin") == "no" else "fail",
                policy.get("permitrootlogin", "unavailable"),
                "remote sshd -T",
            ),
            check(
                "Maximum authentication attempts",
                "pass" if policy.get("maxauthtries") == "3" else "fail",
                policy.get("maxauthtries", "unavailable"),
                "remote sshd -T",
            ),
            check(
                "Login grace period",
                "pass" if policy.get("logingracetime") in {"30", "30s"} else "fail",
                policy.get("logingracetime", "unavailable"),
                "remote sshd -T",
            ),
            check(
                "X11 forwarding disabled",
                "pass" if policy.get("x11forwarding") == "no" else "fail",
                policy.get("x11forwarding", "unavailable"),
                "remote sshd -T",
            ),
            check(
                "OpenSSH configuration syntax",
                "pass" if sshd_test_status == 0 else "fail",
                "valid" if sshd_test_status == 0 else sshd_test_error.strip() or sshd_test.strip() or "invalid",
                "remote sshd -t",
            ),
            check(
                "Password authentication disabled",
                "pass" if policy.get("passwordauthentication") == "no" else "warn",
                policy.get("passwordauthentication", "unavailable"),
                "remote sshd -T",
            ),
            check(
                "SSH service",
                "pass" if service_status == 0 and service.strip() == "active" else "fail",
                service.strip() or service_error.strip() or "unavailable",
                "remote systemctl",
            ),
            check(
                "UFW firewall",
                (
                    "pass" if ufw_status == 0 and "Status: active" in ufw
                    else "fail" if ufw_status == 0 and "Status: inactive" in ufw
                    else "unavailable"
                ),
                ufw.strip() or ufw_error.strip() or "unavailable",
                "remote ufw status",
            ),
            check(
                "Fail2ban",
                (
                    "pass" if fail2ban_status == 0 and re.search(r"Jail list:\s*\S+", fail2ban)
                    else "warn" if fail2ban_status == 0
                    else "unavailable"
                ),
                fail2ban.strip() or fail2ban_error.strip() or "unavailable",
                "remote fail2ban-client status",
            ),
            check(
                "SFTP chroot",
                (
                    "unavailable" if not sftp_username or chroot_status != 0
                    else "pass" if (
                        chroot_policy.get("chrootdirectory", "none") != "none"
                        and chroot_policy.get("forcecommand", "").startswith("internal-sftp")
                    )
                    else "fail"
                ),
                (
                    (
                        f"chrootdirectory {chroot_policy.get('chrootdirectory', 'unavailable')}; "
                        f"forcecommand {chroot_policy.get('forcecommand', 'unavailable')}"
                    )
                    if chroot_status == 0 else chroot_error.strip() or "unavailable"
                ),
                f"remote sshd -T -C user={sftp_username}" if sftp_username else "SFTP user not configured",
            ),
        ]
        return {
            "checks": checks,
            "ssh_service": {
                "active": service_status == 0 and service.strip() == "active",
                "value": service.strip() or service_error.strip() or "unavailable",
            },
            "ssh_version": version.strip() or version_error.strip() or "unavailable",
            "firewall": ufw.strip() or ufw_error.strip() or "unavailable",
            "chroot_error": chroot_error.strip() if chroot_status != 0 else "",
            "source": "live Ubuntu Server over SSH",
        }

    def run_allowlisted(self, command: str) -> str:
        if not self.allow_shell:
            raise TransferError("Shell commands are disabled for the SFTP-only account")
        allowed = {
            "whoami", "hostname", "uptime", "id", "pwd", "df -h", "free -h",
            "systemctl is-active ssh", "sshd -T", "ufw status",
            "fail2ban-client status", "ss -ltn",
        }
        if command not in allowed:
            raise TransferError("Command is not in the SSH terminal allow-list")
        client = self._client()
        try:
            stdout, stderr, _ = self._run_command(client, command)
            return stdout + stderr
        finally:
            client.close()

    @staticmethod
    def _progress_pty(
        command: list[str],
        total: int,
        timeout: float,
        progress: ProgressCallback | None,
    ) -> None:
        master, slave = pty.openpty()
        try:
            import fcntl

            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 120, 0, 0))
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=slave,
                stderr=slave,
                close_fds=True,
                shell=False,
            )
        except OSError as exc:
            os.close(master)
            os.close(slave)
            raise TransferError(f"Could not start OpenSSH scp: {exc}") from exc
        os.close(slave)
        started = time.monotonic()
        deadline = started + max(timeout, min(3600.0, total / (1024 * 1024) * 120 + 30))
        output = bytearray()
        last_percent = -1
        eof = False
        try:
            while not eof:
                if time.monotonic() > deadline:
                    process.kill()
                    process.wait()
                    raise TransferError("OpenSSH scp timed out")
                readable, _, _ = select.select([master], [], [], 0.2)
                if readable:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        chunk = b""
                    if not chunk:
                        eof = True
                    else:
                        output.extend(chunk)
                        for match in re.finditer(rb"(?<!\d)(\d{1,3})%", chunk):
                            percent = min(100, int(match.group(1)))
                            if percent > last_percent:
                                last_percent = percent
                                transferred = int(total * percent / 100)
                                elapsed = max(time.monotonic() - started, 0.001)
                                if progress:
                                    progress(transferred, total, transferred / elapsed)
                elif process.poll() is not None:
                    eof = True
            status = process.wait(timeout=2)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.wait()
            raise TransferError("OpenSSH scp did not exit after closing its terminal") from exc
        finally:
            os.close(master)
        if status != 0:
            message = output.decode("utf-8", errors="replace").strip()
            raise TransferError(message[-1000:] or f"OpenSSH scp exited with status {status}")
        if progress:
            elapsed = max(time.monotonic() - started, 0.001)
            progress(total, total, total / elapsed)

    def _ssh_options(self) -> list[str]:
        if not self.key_file or not self.known_hosts:
            raise TransferError("OpenSSH SCP requires an explicit identity and known_hosts file")
        return [
            "-F", "/dev/null",
            "-i", str(self.key_file.expanduser()),
            "-o", "BatchMode=yes",
            "-o", "IdentitiesOnly=yes",
            "-o", "StrictHostKeyChecking=yes",
            "-o", "GlobalKnownHostsFile=/dev/null",
            "-o", "UpdateHostKeys=no",
            "-o", f"UserKnownHostsFile={self.known_hosts.expanduser()}",
            "-o", f"ConnectTimeout={max(1, int(self.timeout))}",
        ]

    def _remote_hash(self, path: str) -> str:
        command = f"sha256sum -- {shlex.quote(path)}"
        try:
            result = subprocess.run(
                [
                    "ssh", "-p", str(self.port), *self._ssh_options(),
                    f"{self.username}@{self.host}", command,
                ],
                capture_output=True,
                text=True,
                timeout=self.timeout * 3,
                shell=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise TransferError(f"Remote SHA-256 verification failed: {exc}") from exc
        if result.returncode != 0:
            raise TransferError("Remote SHA-256 verification failed")
        digest = result.stdout.split()[0] if result.stdout.split() else ""
        if not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
            raise TransferError("Remote SHA-256 command returned an invalid digest")
        return digest.lower()

    def _resolve(self, sftp: paramiko.SFTPClient, value: str) -> tuple[str, str]:
        return type(self)._resolve_path(sftp, value)

    def list(self, path: str = ".") -> dict:
        client = self._client()
        try:
            sftp = client.open_sftp()
            try:
                remote, home = self._resolve(sftp, path)
                attrs = sftp.stat(remote)
                if not stat.S_ISDIR(attrs.st_mode):
                    raise TransferError("SFTP listing target is not a directory")
                entries = sftp.listdir_attr(remote)
                return {
                    "path": remote,
                    "home": home,
                    "parent": (
                        home if remote == home
                        else posixpath.dirname(remote)
                    ),
                    "items": [
                        self._item(remote, home, entry)
                        for entry in sorted(entries, key=lambda item: item.filename.casefold())
                        if entry.filename not in {".", ".."}
                    ],
                    "source": "live Ubuntu Server SFTP",
                }
            finally:
                sftp.close()
        except (OSError, IOError, paramiko.SSHException) as exc:
            raise TransferError(f"SFTP directory listing failed: {exc}") from exc
        finally:
            client.close()

    def scp_put(
        self,
        stream: BinaryIO,
        remote_path: str,
        progress: ProgressCallback | None = None,
        max_bytes: int | None = None,
    ) -> dict:
        safe_remote_path(remote_path)
        validation_client = self._client()
        try:
            sftp = validation_client.open_sftp()
            try:
                remote, home = self._resolve(sftp, remote_path)
                self._guard_new_target(sftp, remote, home)
                parent = posixpath.dirname(remote)
                self._resolve(sftp, posixpath.relpath(parent, home) or ".")
            finally:
                sftp.close()
        except (OSError, IOError, paramiko.SSHException) as exc:
            raise TransferError(f"SCP destination validation failed: {exc}") from exc
        finally:
            validation_client.close()

        local_temp = None
        try:
            digest = hashlib.sha256()
            size = 0
            with tempfile.NamedTemporaryFile(prefix="securetransfer-", delete=False) as tmp:
                local_temp = tmp.name
                while chunk := stream.read(1024 * 1024):
                    size += len(chunk)
                    if max_bytes is not None and size > max_bytes:
                        raise TransferError("File exceeds the configured upload limit")
                    digest.update(chunk)
                    tmp.write(chunk)
            expected_digest = digest.hexdigest()
            remote_temp = f"{remote}.securetransfer-{uuid.uuid4().hex}.part"
            options = self._ssh_options()
            remote_spec = f"{self.username}@{self.host}:{remote_temp}"
            started = time.monotonic()
            try:
                self._progress_pty(
                    ["scp", "-P", str(self.port), *options, "--", local_temp, remote_spec],
                    size,
                    self.timeout * 3,
                    progress,
                )
                if self._remote_hash(remote_temp) != expected_digest:
                    raise TransferError("SHA-256 mismatch after OpenSSH SCP upload")
                commit = (
                    f"mv -n -- {shlex.quote(remote_temp)} {shlex.quote(remote)} "
                    f"&& test ! -e {shlex.quote(remote_temp)}"
                )
                result = subprocess.run(
                    [
                        "ssh", "-p", str(self.port), *options,
                        f"{self.username}@{self.host}", commit,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=self.timeout * 3,
                    shell=False,
                )
                if result.returncode != 0:
                    raise TransferError("Remote destination exists or atomic SCP commit failed")
            except Exception as exc:
                try:
                    subprocess.run(
                        [
                            "ssh", "-p", str(self.port), *options,
                            f"{self.username}@{self.host}",
                            f"rm -f -- {shlex.quote(remote_temp)}",
                        ],
                        capture_output=True,
                        text=True,
                        timeout=self.timeout * 3,
                        shell=False,
                    )
                except (OSError, subprocess.SubprocessError):
                    pass
                if isinstance(exc, (OSError, subprocess.SubprocessError)):
                    raise TransferError(f"OpenSSH SCP upload failed: {exc}") from exc
                raise
            elapsed = max(time.monotonic() - started, 0.001)
            return {
                "path": remote,
                "bytes": size,
                "sha256": expected_digest,
                "remote_sha256": expected_digest,
                "seconds": round(elapsed, 3),
                "bytes_per_second": round(size / elapsed, 1),
                "verified": True,
                "protocol": "openssh-scp",
            }
        finally:
            if local_temp:
                Path(local_temp).unlink(missing_ok=True)

    def scp_get(
        self,
        remote_path: str,
        target: Path,
        progress: ProgressCallback | None = None,
    ) -> dict:
        validation_client = self._client()
        try:
            sftp = validation_client.open_sftp()
            try:
                remote, home = self._resolve(sftp, remote_path)
                attrs = sftp.stat(remote)
                if not stat.S_ISREG(attrs.st_mode):
                    raise TransferError("Only regular files can be downloaded")
                self._guard_file_operation(remote, home)
                size = attrs.st_size or 0
            finally:
                sftp.close()
        except (OSError, IOError, paramiko.SSHException) as exc:
            raise TransferError(f"SCP source validation failed: {exc}") from exc
        finally:
            validation_client.close()

        remote_digest = self._remote_hash(remote)
        target.parent.mkdir(parents=True, exist_ok=True)
        local_temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.part")
        started = time.monotonic()
        options = self._ssh_options()
        try:
            self._progress_pty(
                [
                    "scp", "-P", str(self.port), *options, "--",
                    f"{self.username}@{self.host}:{remote}", str(local_temp),
                ],
                size,
                self.timeout * 3,
                progress,
            )
            digest = hashlib.sha256()
            received = 0
            with local_temp.open("rb") as source:
                while chunk := source.read(1024 * 1024):
                    digest.update(chunk)
                    received += len(chunk)
            local_digest = digest.hexdigest()
            if local_digest.lower() != remote_digest:
                raise TransferError("SHA-256 mismatch after OpenSSH SCP download")
            os.replace(local_temp, target)
            elapsed = max(time.monotonic() - started, 0.001)
            return {
                "path": remote,
                "bytes": received,
                "sha256": local_digest,
                "remote_sha256": remote_digest,
                "seconds": round(elapsed, 3),
                "bytes_per_second": round(received / elapsed, 1),
                "verified": True,
                "protocol": "openssh-scp",
            }
        except (OSError, IOError, paramiko.SSHException, subprocess.SubprocessError) as exc:
            raise TransferError(f"OpenSSH SCP download failed: {exc}") from exc
        finally:
            local_temp.unlink(missing_ok=True)

    def put(
        self,
        stream: BinaryIO,
        remote_path: str,
        expected_sha256: str | None = None,
        progress: ProgressCallback | None = None,
        max_bytes: int | None = None,
    ) -> dict:
        client = self._client()
        temp = None
        committed = False
        start = time.monotonic()
        try:
            sftp = client.open_sftp()
            remote, home = self._resolve(sftp, remote_path)
            self._guard_new_target(sftp, remote, home)
            temp = f"{remote}.securetransfer-{uuid.uuid4().hex}.part"
            digest = hashlib.sha256()
            sent = 0
            total = 0
            try:
                position = stream.tell()
                stream.seek(0, os.SEEK_END)
                total = stream.tell() - position
                stream.seek(position)
            except (AttributeError, OSError):
                total = 0
            # Paramiko enables writes only when the mode includes ``w``; ``x``
            # adds exclusive creation so an existing temporary path is never reused.
            with sftp.file(temp, "wx") as dest:
                while chunk := stream.read(1024 * 1024):
                    if max_bytes is not None and sent + len(chunk) > max_bytes:
                        raise TransferError("File exceeds the configured upload limit")
                    digest.update(chunk)
                    dest.write(chunk)
                    sent += len(chunk)
                    if progress:
                        elapsed = max(time.monotonic() - start, 0.001)
                        progress(sent, total, sent / elapsed)
            local_digest = digest.hexdigest()
            if expected_sha256 and local_digest.lower() != expected_sha256.lower():
                raise TransferError("SHA-256 mismatch before SFTP commit")
            sftp.rename(temp, remote)
            committed = True
            remote_digest = self._hash_remote(sftp, remote)
            if remote_digest != local_digest:
                raise TransferError("SHA-256 mismatch after SFTP upload")
            elapsed = max(time.monotonic() - start, 0.001)
            return {
                "path": remote,
                "bytes": sent,
                "sha256": local_digest,
                "remote_sha256": remote_digest,
                "seconds": round(elapsed, 3),
                "bytes_per_second": round(sent / elapsed, 1),
                "verified": True,
                "protocol": "sftp",
            }
        except Exception as exc:
            if committed and "remote" in locals():
                with suppress(Exception):
                    sftp.remove(remote)
            raise TransferError(f"SFTP upload failed: {exc}") from exc
        finally:
            if "sftp" in locals():
                cleanup_path = remote if committed and "remote" in locals() else temp
                if cleanup_path and committed is False:
                    try:
                        sftp.remove(cleanup_path)
                    except (OSError, IOError):
                        pass
                sftp.close()
            client.close()

    @staticmethod
    def _hash_remote(sftp: paramiko.SFTPClient, remote: str) -> str:
        digest = hashlib.sha256()
        with sftp.file(remote, "rb") as source:
            while chunk := source.read(1024 * 1024):
                digest.update(chunk)
        return digest.hexdigest()

    def get(
        self,
        remote_path: str,
        target: Path,
        progress: ProgressCallback | None = None,
    ) -> dict:
        client = self._client()
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.part")
        start = time.monotonic()
        try:
            sftp = client.open_sftp()
            remote, home = self._resolve(sftp, remote_path)
            attrs = sftp.stat(remote)
            if not stat.S_ISREG(attrs.st_mode):
                raise TransferError("Only regular files can be downloaded")
            self._guard_file_operation(remote, home)
            total = attrs.st_size or 0
            remote_digest = self._hash_remote(sftp, remote)
            digest = hashlib.sha256()
            received = 0
            with sftp.file(remote, "rb") as source, temp.open("xb") as dest:
                while chunk := source.read(1024 * 1024):
                    digest.update(chunk)
                    dest.write(chunk)
                    received += len(chunk)
                    if progress:
                        elapsed = max(time.monotonic() - start, 0.001)
                        progress(received, total, received / elapsed)
            local_digest = digest.hexdigest()
            if local_digest != remote_digest:
                raise TransferError("SHA-256 mismatch after SFTP download")
            os.replace(temp, target)
            elapsed = max(time.monotonic() - start, 0.001)
            return {
                "path": remote,
                "bytes": received,
                "sha256": local_digest,
                "remote_sha256": remote_digest,
                "seconds": round(elapsed, 3),
                "bytes_per_second": round(received / elapsed, 1),
                "verified": True,
                "protocol": "sftp",
            }
        except (OSError, IOError, paramiko.SSHException) as exc:
            raise TransferError(f"SFTP download failed: {exc}") from exc
        finally:
            temp.unlink(missing_ok=True)
            if "sftp" in locals():
                sftp.close()
            client.close()

    def mutate(self, operation: str, path: str, destination: str | None = None) -> dict:
        client = self._client()
        try:
            sftp = client.open_sftp()
            try:
                remote, home = self._resolve(sftp, path)
                self._guard_file_operation(remote, home)
                if operation == "mkdir":
                    sftp.mkdir(remote, mode=0o700)
                elif operation == "delete":
                    attrs = sftp.lstat(remote)
                    if stat.S_ISLNK(attrs.st_mode):
                        sftp.remove(remote)
                    elif stat.S_ISDIR(attrs.st_mode):
                        sftp.rmdir(remote)
                    else:
                        sftp.remove(remote)
                elif operation == "rename" and destination:
                    target, _ = self._resolve(sftp, destination)
                    self._guard_new_target(sftp, target, home)
                    sftp.rename(remote, target)
                else:
                    raise TransferError("Unsupported SFTP operation")
                return {"operation": operation, "path": remote, "success": True}
            finally:
                sftp.close()
        except (OSError, IOError, paramiko.SSHException) as exc:
            raise TransferError(f"SFTP {operation} failed: {exc}") from exc
        finally:
            client.close()
