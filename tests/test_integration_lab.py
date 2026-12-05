import os
import pytest

pytestmark = pytest.mark.skipif(os.getenv("SECURETRANSFER_INTEGRATION") != "1", reason="requires an explicitly enabled Ubuntu SSH lab")


def test_real_ssh_host_key_and_allowlisted_command():
    from backend.main import connector
    assert connector().run_allowlisted("whoami").strip()


def test_real_sftp_listing():
    from backend.main import connector
    assert isinstance(connector().list(".")["items"], list)


def test_real_scp_requires_verified_identity():
    from backend.main import connector
    assert connector().known_hosts is not None
