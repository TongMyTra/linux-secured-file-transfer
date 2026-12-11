# SecureTransfer

Final project: Secured Network Service Configuration with SCP, SFTP and SSH.

SecureTransfer combines a hardened Ubuntu/OpenSSH lab service with a FastAPI
control plane and a React operations console. It supports live host telemetry,
an allow-listed SSH terminal, SCP/SFTP integrity checks, SFTP-only chroot users,
security policy inspection and SQLite audit events.

## Quick start (local control plane)

Install dependencies and generate local-only environment templates:

```bash
./scripts/install-control-plane.sh
```

Edit `.env` before starting the API:

- Set the observed Ubuntu Server address, SSH account, port, private-key path,
  separate Admin/SFTP private-key paths, and verified `known_hosts` file. The
  SFTP public key must be installed on the chroot account before its role can
  connect.
- Set distinct random Admin and SFTP API tokens (at least 32 characters each).
- Configure the dedicated SFTP account and exact browser origin.
- Do not paste private keys or API tokens into source files or `VITE_*` variables.

Edit `source-code/frontend/.env.local` with the actual local API URL and
loopback bind values. Then use two terminals:

```bash
./scripts/start-backend.sh
```

```bash
./scripts/start-frontend.sh
```

For a real Ubuntu Server, follow [docs/installation-guide.md](docs/installation-guide.md),
then [docs/ssh-hardening.md](docs/ssh-hardening.md). Provision users with
`sudo ./scripts/server/provision-users.sh <admin-user> <sftp-user>`. Read the
script's backup/rollback messages and verify key login from a new Client
session before changing firewall or SSH policy.

The application reads live server state over verified SSH. If host-key
verification or the network connection fails, it reports offline/error; it
does not substitute demo metrics. The SSH terminal intentionally supports an
allow-list of read-only commands rather than arbitrary shell access.

## Security operations

- Host key verification is mandatory for Paramiko and OpenSSH SCP.
- Admin and SFTP roles use separate Linux accounts and separate configured SSH
  identities; the SFTP account has no remote shell channel.
- Admin and SFTP API tokens are distinct; SFTP tokens can only access the
  SFTP file-manager APIs and their transfer progress.
- File transfers reject unsafe paths and symlink components, refuse overwrite,
  use temporary files for commit, enforce a configured size limit, and compare
  SHA-256 values.
- SSH hardening, SFTP chroot, UFW and Fail2ban scripts target Ubuntu and include
  backups/validation. Review each script and keep UTM console recovery
  available; firewall/hardening scripts require explicit operator action.
- Backend should run as a normal, non-root user on loopback behind an approved
  deployment boundary. The included dev server is not a production deployment.

## Verification

```bash
PYTHONPATH=source-code .venv/bin/python -m pytest -q
cd source-code/frontend && npm run build
```

The GitHub Actions workflow is configured to run the unit/API tests and
frontend production build. Real SSH/SCP/SFTP
integration tests are opt-in: configure `.env`, verify `known_hosts`, and set
`SECURETRANSFER_INTEGRATION=1` only when the Ubuntu lab is reachable. A skipped
integration test is not a pass. See [docs/test-report.md](docs/test-report.md)
and the five-minute script in [demo/demo-guide.md](demo/demo-guide.md).

Never commit `.env`, private keys, passwords or host secrets. Do not push to
`main`; implementation belongs on `develop`.
