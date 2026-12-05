# SecureTransfer

Final project: Secured Network Service Configuration with SCP, SFTP and SSH.

SecureTransfer combines a hardened Ubuntu/OpenSSH lab service with a FastAPI
control plane and a React operations console. It supports live host telemetry,
an allow-listed SSH terminal, SCP/SFTP integrity checks, SFTP-only chroot users,
security policy inspection and SQLite audit events.

## Quick start (local control plane)

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env: key path and the verified known_hosts path are required
PYTHONPATH=source-code uvicorn backend.main:app --reload --port 8000
```

Build the UI with Node 20+:

```bash
cd source-code/frontend
cp .env.example .env.local
# edit .env.local with the actual FastAPI URL and frontend bind values
npm install
npm run build
```

For a real Ubuntu Server, follow [docs/installation-guide.md](docs/installation-guide.md),
then [docs/ssh-hardening.md](docs/ssh-hardening.md). Provision users with
`sudo ./scripts/server/provision-users.sh tongmytra-server employee`.

## Verification

```bash
pytest -q
```

Tests that do not need a VM validate API/auth/path safety. SSH/SCP/SFTP
integration tests require explicit lab variables and must not be reported PASS
until they have run against the Ubuntu target. The five-minute script is in
[demo/demo-guide.md](demo/demo-guide.md).

Never commit `.env`, private keys, passwords or host secrets. Do not push to
`main`; implementation belongs on `develop`.
