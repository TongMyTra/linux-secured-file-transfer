import os
import hashlib
import io
import uuid
from pathlib import Path
import pytest

pytestmark = pytest.mark.skipif(os.getenv("SECURETRANSFER_INTEGRATION") != "1", reason="requires an explicitly enabled Ubuntu SSH lab")


def test_real_ssh_host_key_and_allowlisted_command():
    from backend.main import connector
    connection = connector().connection_info()
    assert connection["connected"] is True
    assert connection["host_key_verified"] is True
    assert connector().run_allowlisted("whoami").strip()


def test_real_sftp_listing():
    from backend.main import connector
    transfer = connector("sftp")
    assert isinstance(transfer.list(".")["items"], list)
    assert transfer.connection_info()["host_key_verified"] is True


def test_real_sftp_chroot_and_internal_sftp_policy():
    from backend.main import connector, settings

    checks = connector().security_snapshot(settings.sftp_user)["checks"]
    chroot = next(check for check in checks if check["name"] == "SFTP chroot")
    assert chroot["status"] == "pass", chroot["observed"]


def test_real_scp_requires_verified_identity():
    from backend.main import connector
    assert connector().known_hosts is not None


def test_real_scp_upload_download_integrity(tmp_path: Path):
    from backend.main import connector

    remote = f"securetransfer-integration-{uuid.uuid4().hex}.bin"
    payload = os.urandom(128 * 1024)
    transfer = connector()
    uploaded = False
    upload_progress = []
    download_progress = []
    try:
        result = transfer.scp_put(
            io.BytesIO(payload), remote,
            lambda transferred, total, rate: upload_progress.append((transferred, total, rate)),
        )
        uploaded = True
        assert result["verified"] is True
        assert result["sha256"] == hashlib.sha256(payload).hexdigest()
        assert upload_progress[-1][:2] == (len(payload), len(payload))

        target = tmp_path / "scp-download.bin"
        downloaded = transfer.scp_get(
            remote, target,
            lambda transferred, total, rate: download_progress.append((transferred, total, rate)),
        )
        assert target.read_bytes() == payload
        assert downloaded["sha256"] == result["sha256"]
        assert downloaded["remote_sha256"] == downloaded["sha256"]
        assert download_progress[-1][:2] == (len(payload), len(payload))
    finally:
        if uploaded:
            transfer.mutate("delete", remote)


def test_real_sftp_upload_download_integrity(tmp_path: Path):
    from backend.main import connector

    remote = f"securetransfer-integration-{uuid.uuid4().hex}.bin"
    payload = os.urandom(96 * 1024)
    transfer = connector("sftp")
    uploaded = False
    upload_progress = []
    download_progress = []
    try:
        result = transfer.put(
            io.BytesIO(payload), remote,
            progress=lambda transferred, total, rate: upload_progress.append((transferred, total, rate)),
        )
        uploaded = True
        assert result["verified"] is True
        assert result["sha256"] == hashlib.sha256(payload).hexdigest()
        assert upload_progress[-1][:2] == (len(payload), len(payload))

        target = tmp_path / "sftp-download.bin"
        downloaded = transfer.get(
            remote, target,
            lambda transferred, total, rate: download_progress.append((transferred, total, rate)),
        )
        assert target.read_bytes() == payload
        assert downloaded["sha256"] == result["sha256"]
        assert downloaded["remote_sha256"] == downloaded["sha256"]
        assert download_progress[-1][:2] == (len(payload), len(payload))
    finally:
        if uploaded:
            transfer.mutate("delete", remote)
