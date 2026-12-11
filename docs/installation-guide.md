
# OpenSSH Server Installation and Verification

This guide targets Ubuntu Server. Run server commands in the
`tongmytra-server` VM and connectivity tests in the `tongmytra-client` VM.
The installer script does not assume or change a custom SSH port.

## 1. Check Ubuntu Server

Run on `tongmytra-server`:

```bash
lsb_release -a
uname -a
ip addr
hostnamectl
whoami
ip -br link
ip route
```

Confirm the OS is Ubuntu, note the server's reachable lab IP address, and check
that a network interface is up. Do not use `127.0.0.1` as the Client's server
address.

## 2. Check/install OpenSSH Server

From the repository root on the Server, run:

```bash
sudo ./scripts/server/install-ssh.sh
```

The script checks for root, Ubuntu, required commands and the package. If
`openssh-server` is absent, it updates apt package lists and installs it. If
already installed, it skips package installation. It enables/starts `ssh`,
checks the effective SSH port and listening sockets, and reports firewall
status. It does not edit SSH configuration or firewall rules.

Equivalent manual commands on Ubuntu Server are:

```bash
dpkg-query -W openssh-server
sudo apt update
sudo apt install openssh-server -y
sudo systemctl enable --now ssh
sudo systemctl status ssh --no-pager
sudo ss -tlnp | grep ssh
sudo sshd -T | grep '^port '
sudo ufw status verbose
```

For manual installation, run `apt update` and `apt install` only when the
package is missing. The last two commands inspect configuration/firewall and do
not modify them. The script handles the missing-package check automatically.

If UFW is active, confirm an appropriate SSH allow rule exists for the trusted
lab Client before attempting a connection. The installer intentionally does not
enable UFW or add rules because an incorrect firewall change can lock out
administrators. If no UFW status is available, inspect the firewall actually
used by the system/network.

## 3. Check connectivity from Ubuntu Client

On `tongmytra-client`, first inspect its IP and route:

```bash
lsb_release -a
ip addr
ip route
command -v ssh
ssh -V
```

Replace `<SERVER_IP>` with the address observed on the Server and `<SSH_PORT>`
with the port reported by `sshd -T` and confirmed in `ss -tlnp`. Test TCP
reachability:

```bash
nc -vz -w 3 <SERVER_IP> <SSH_PORT>
```

Then test SSH, replacing `<SERVER_USERNAME>` with the intended Server account:

```bash
ssh -p <SSH_PORT> <SERVER_USERNAME>@<SERVER_IP>
```

If `nc` is missing on the Client, install it with:

```bash
sudo apt update
sudo apt install netcat-openbsd -y
```

A failed `ping` alone does not prove SSH is unreachable because ICMP may be
blocked. A successful TCP test verifies reachability to that port, but SSH
authentication must still be tested separately.

## 4. Troubleshoot UTM networking

Do not assume the Client and Server can communicate just because both VMs have
an IP address.

1. In UTM, inspect the Network adapter on **both** VMs. Confirm each adapter is
   enabled and determine the selected mode.
2. Ensure the chosen UTM setup permits a route between the two guests. For a
   private lab, use a shared/host network arrangement that provides guest-to-
   guest connectivity. Bridged networking may depend on the host network and
   may expose the VM to that network; do not enable it outside a trusted lab.
3. On both guests, compare `ip -br addr` and `ip route`. Look for an active
   interface, suitable IP addresses and a route to the peer.
4. If there is no address, check the UTM adapter and the network's DHCP
   service. If addresses exist but `ip route get <SERVER_IP>` fails on the
   Client, the guests do not currently have a usable route.
5. If the route exists but TCP times out, inspect host/server firewall rules
   and UTM networking. If TCP is refused, check the Server service/listener
   and port. Do not disable the firewall as a diagnostic shortcut.
6. NAT port forwarding is only needed when the selected topology requires
   traffic from the Mac/another network into the guest. Configure and document
   the actual forwarding rule; do not assume `127.0.0.1:2222` is present or
   that it connects one guest to another.

If UTM changes require a reboot, shut down and start the affected VM according
to the UTM UI. Recheck IPs after restart because DHCP addresses may change.

## Security notes

- Verify the SSH host-key fingerprint through the Server console or another
  trusted channel before accepting it on the Client.
- Follow [ssh-key-authentication.md](ssh-key-authentication.md) to create and
  verify SSH key authentication. Do not disable password authentication until
  key login has been confirmed in a second session and console recovery is
  available.
- The lab hardening procedure and effective-policy verification are documented
  in [ssh-hardening.md](ssh-hardening.md).
- The SFTP-only account and chroot are provisioned with
  `sudo ./scripts/server/provision-users.sh <existing-admin-user> <sftp-user>`.
  This script requires the repository to be present on the Ubuntu Server. It
  backs up `/etc/ssh`, validates the effective `Match User` policy and reloads
  SSH; keep the UTM console available and verify a new SFTP-only login.
- Configure Fail2ban on the Server with
  `sudo ./scripts/security/configure-fail2ban.sh`. The script backs up its jail
  file, validates it, enables the service, and verifies the `sshd` jail.
- Configure UFW only after identifying the actual Client CIDR. Run
  `sudo ./scripts/security/configure-ufw.sh <trusted-client-CIDR>` on the
  Server and type the exact confirmation shown. When run over SSH, the current
  Client address must be inside that CIDR. The script does not change the SSH
  port or default firewall policy. It refuses to proceed if an existing SSH
  allow rule is broader or for a different source CIDR; review/remove such
  rules manually only after confirming recovery access. It also refuses an
  `allow incoming` default, which must be reviewed manually. Review existing
  services first; enabling a
  firewall may affect other inbound connections. Keep the current SSH session
  open and verify a new Client session before closing it. The script saves
  `/etc/ufw` under `/var/backups/securetransfer-ufw-*`.
- Never commit private keys or passwords.

## SecureTransfer control plane

On the operator workstation, run `./scripts/install-control-plane.sh` to
install dependencies and create environment templates. Then edit `.env`:

- Set `SECURETRANSFER_SSH_HOST`, `SECURETRANSFER_SSH_PORT`,
  `SECURETRANSFER_SSH_USER`, `SECURETRANSFER_SFTP_USER`,
  `SECURETRANSFER_SSH_KEY`, `SECURETRANSFER_SFTP_SSH_KEY` and
  `SECURETRANSFER_SSH_KNOWN_HOSTS` from observed lab values. Use separate
  private keys for Admin and SFTP roles, and install only each public key into
  its corresponding Server account. See
  [ssh-key-authentication.md](ssh-key-authentication.md).
- Generate distinct random Admin and SFTP API tokens locally, each at least
  32 characters. Never commit them or place them in a frontend build variable.
- Set exact browser `SECURETRANSFER_CORS_ORIGINS` only if accessing the API
  cross-origin; the included Vite proxy uses a same-origin `/api` path.

In `source-code/frontend/.env.local`, configure `VITE_API_TARGET`,
`VITE_DEV_HOST` and `VITE_DEV_PORT`. For local development, use a backend URL
of `http://127.0.0.1:8000` and loopback frontend binding. To generate a token,
run the following locally once for each role and copy the output directly to
the corresponding `.env` field (do not share it in chat or commit it):

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

`known_hosts` is mandatory: the API refuses a connection when the host key
cannot be verified. Run both services as a normal user, never root, in
separate terminals:

```bash
./scripts/start-backend.sh
```

```bash
./scripts/start-frontend.sh
```

The default bind is loopback. Do not expose the development API/frontend to a
network without an approved TLS/authentication boundary. If the SSH endpoint
is unavailable, the UI reports the unavailable state; it does not fabricate
telemetry or security PASS results.

Unit/API tests and the frontend build run in CI. Real SSH/SCP/SFTP integration
tests are opt-in and must be run only against a lab server whose host key was
verified. See [test-report.md](test-report.md) for what has and has not been
verified.
