# SecureTransfer test report

## Local validation

Executed from the repository working tree:

| Check | Result | Notes |
|---|---|---|
| `PYTHONPATH=source-code .venv/bin/python -m pytest -q` | **20 passed, 6 skipped** | The six `tests/test_integration_lab.py` cases were skipped because `SECURETRANSFER_INTEGRATION=1` was not enabled. They are not VM passes. |
| `cd source-code/frontend && npm run build` | **Passed** | Vite produced the production bundle. It emitted two non-fatal `use client` directive warnings from `lucide-react`. |
| Python `compileall` | **Passed** | Backend and tests compiled. |
| `bash -n scripts/*.sh scripts/security/*.sh scripts/server/*.sh` | **Passed** | Script syntax only; scripts were not executed on this macOS workstation. |
| `git diff --check` | **Passed** | No whitespace errors found. |
| GitHub Actions | **Not run/observed** | Workflow is committed only as a working-tree change; no push or PR was made. |

The local Python interpreter was Python 3.15.2. The GitHub workflow is configured
for Python 3.12 and Node.js 22; the CI environment itself has not yet run.

## Unit/API coverage added

- Fail-closed API token configuration and Admin/SFTP role separation.
- Separate Admin/SFTP SSH identity requirement and SFTP shell guard.
- Transfer-progress ownership isolation and duplicate transfer-ID rejection.
- CSV spreadsheet-formula escaping.
- Audit search filters and wildcard escaping.
- Remote path traversal, separators and shell-metacharacter rejection.
- SFTP-only connector shell guard.

## Not yet verified on Ubuntu UTM

The SSH/SCP/SFTP integration suite is opt-in and has **not** connected to the
Ubuntu Server during this validation. Before presenting any of these as passing,
configure `.env` with the observed server address, username, port, explicit
private-key path and independently verified `known_hosts`; set
`SECURETRANSFER_INTEGRATION=1`; then run:

```bash
PYTHONPATH=source-code .venv/bin/python -m pytest -q tests/test_integration_lab.py
```

The real integration suite checks strict host-key verification, the Admin
read-only SSH allow-list, SFTP listing/chroot, and unique-file SCP/SFTP
upload/download with byte-for-byte comparison, progress callbacks and SHA-256.
It cleans up its unique remote files after the tests.

Also manually verify on the VMs:

1. Key login and SSH hardening policy using `sshd -t`, `sshd -T` and a new
   Client session, keeping the UTM console available.
2. SFTP-only account login, internal-sftp/chroot boundaries and file ownership.
3. UFW's allowed Client CIDR, all other required services, and rollback/recovery.
4. Fail2ban service and active `sshd` jail.
5. Dashboard metrics and SSH service state against direct Server commands.
6. API behavior after disconnect/reconnect and host-key mismatch.

No VM result should be recorded as PASS until the exact check has run on that
VM and the evidence has been reviewed for secrets.
