from pathlib import Path
import pytest
from backend.transfer import TransferError, safe_remote_path


def test_remote_paths_are_normalized_and_rooted():
    assert safe_remote_path("docs/report.txt") == "docs/report.txt"
    with pytest.raises(TransferError): safe_remote_path("../../etc/passwd")


def test_remote_path_rejects_null_and_windows_separators():
    with pytest.raises(TransferError): safe_remote_path("a\\b")
    with pytest.raises(TransferError): safe_remote_path("a\x00b")


@pytest.mark.parametrize("path", ["../secret", "a/../secret", "a//b", "file name", "x;id", "a:b"])
def test_remote_path_rejects_traversal_and_shell_metacharacters(path):
    with pytest.raises(TransferError):
        safe_remote_path(path)


def test_audit_search_uses_filters_and_escapes_wildcards(tmp_path):
    from backend.audit import AuditLog

    log = AuditLog(tmp_path / "audit.sqlite3")
    log.record("sftp.upload", "admin", "success", "/home/admin/file.txt", "sha256=abc")
    log.record("ssh.command", "admin", "denied", detail="command rejected")

    assert len(log.search(event="sftp.upload")) == 1
    assert len(log.search(status="denied")) == 1
    assert len(log.search(query="file%")) == 0
    assert len(log.search(query="file.txt")) == 1


def test_transfer_progress_is_scoped_to_its_role():
    from backend.progress import TransferProgress

    progress = TransferProgress()
    assert progress.start("transfer-id", "connecting", total=100, owner="sftp")
    assert not progress.start("transfer-id", "connecting", total=100, owner="admin")
    progress.update("transfer-id", 50, 100, 25.0)
    assert progress.get("transfer-id", "admin") is None
    state = progress.get("transfer-id", "sftp")
    assert state["percent"] == 50
    assert state["bytes_per_second"] == 25.0
    assert "owner" not in state


def test_no_private_keys_are_tracked_by_test_fixture():
    workspace_pem_files = [path for path in Path(".").glob("**/*.pem") if ".venv" not in path.parts and ".git" not in path.parts]
    assert not workspace_pem_files
