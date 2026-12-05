from pathlib import Path
import pytest
from backend.transfer import TransferError, safe_remote_path


def test_remote_paths_are_normalized_and_rooted():
    assert safe_remote_path("docs/report.txt") == "docs/report.txt"
    with pytest.raises(TransferError): safe_remote_path("../../etc/passwd")


def test_remote_path_rejects_null_and_windows_separators():
    with pytest.raises(TransferError): safe_remote_path("a\\b")
    with pytest.raises(TransferError): safe_remote_path("a\x00b")


def test_no_private_keys_are_tracked_by_test_fixture():
    workspace_pem_files = [path for path in Path(".").glob("**/*.pem") if ".venv" not in path.parts and ".git" not in path.parts]
    assert not workspace_pem_files
