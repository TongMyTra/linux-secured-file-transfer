# Ubuntu OpenSSH Hardening

This procedure applies a small, auditable set of SSH server policies to the
authorized Ubuntu Server VM. It does not change the SSH port or firewall. Run
commands on `tongmytra-server`, from the repository root.

## Policies

| Directive | Value | Purpose |
|---|---|---|
| `PermitRootLogin` | `no` | Prevent direct root SSH login; use an authorized regular account and privilege escalation locally. |
| `PubkeyAuthentication` | `yes` | Allow public-key authentication. |
| `PasswordAuthentication` | `no` | Disable password-based SSH only after a new Client session has verified key login. |
| `PermitEmptyPasswords` | `no` | Reject empty account passwords over SSH. |
| `MaxAuthTries` | `3` | Limit authentication attempts per connection. |
| `LoginGraceTime` | `30` | Limit the time allowed to authenticate. `sshd -T` normally renders this as `30s`. |
| `X11Forwarding` | `no` | Disable X11 forwarding when it is not required by the lab. |
| `AllowUsers` or `AllowGroups` | Optional | Restrict eligible accounts only when the team has confirmed the full required user/group list. |

OpenSSH versions may print the effective `LoginGraceTime` from `sshd -T` as
either `30` or `30s`; both represent 30 seconds. The scripts accept either
rendering.

`AllowUsers` and `AllowGroups` can unintentionally block administrators. Do
not use either option unless the allowed identities are known and tested. The
script accepts one optional, space-separated list; it rejects using both.

## 1. Prerequisites and key-login gate

Before hardening:

1. Follow [ssh-key-authentication.md](ssh-key-authentication.md) to verify the
   server host key and install the Client's **public** key.
2. From the Client, open a fresh SSH session using the key and confirm it logs
   into the expected Server account.
3. Keep a working SSH session open and the UTM Server console available.
4. Confirm the current SSH port and how the Client reaches the Server.

Do not share or copy the private key to the Server. Do not proceed if key login
has not been verified from the Client.

## 2. Inspect current effective configuration

On the Server:

```bash
sudo sshd -t
sudo sshd -T | grep -E '^(port|permitrootlogin|pubkeyauthentication|passwordauthentication|permitemptypasswords|maxauthtries|logingracetime|x11forwarding|allowusers|allowgroups) '
sudo systemctl status ssh --no-pager
sudo ss -tlnp
```

`sshd -T` parses the main configuration and active `Include` files, then
reports effective global values. Do not infer the effective policy from one
line in `/etc/ssh/sshd_config`. If connection-specific `Match` blocks exist,
inspect the effective values for the actual login context as well:

```bash
sudo sshd -T -C user='<SERVER_USERNAME>',host='<SERVER_HOSTNAME>',addr='<CLIENT_IP>' \
  | grep -E '^(permitrootlogin|pubkeyauthentication|passwordauthentication|permitemptypasswords|maxauthtries|logingracetime|x11forwarding|allowusers|allowgroups) '
```

Replace placeholders with observed values. Do not paste credentials.

## 3. Apply the hardening drop-in

The script requires root, Ubuntu, an active `ssh` service, a valid current
configuration, and the standard `/etc/ssh/sshd_config.d/*.conf` Include. It
backs up all of `/etc/ssh` under `/var/backups/ssh-hardening-*/ssh`, creates a
dedicated `00-00-secured-file-transfer-hardening.conf` drop-in, validates
`sshd -t`, verifies the effective values with `sshd -T`, confirms the SSH port
did not change, then reloads the service.

Run on the Server:

```bash
sudo ./scripts/security/configure-ssh-hardening.sh
```

The script prints the current effective policy and asks for the exact
confirmation `KEY-LOGIN-VERIFIED`. Type it only if you have already tested
key-based login successfully from a separate Client session. Otherwise press
Enter or type anything else to cancel; no configuration changes will be made.

Optionally restrict SSH access to known accounts. First verify the complete
list, including the account you use for administration:

```bash
sudo ./scripts/security/configure-ssh-hardening.sh \
  --allow-users "tongmytra-server"
```

Or, instead of users, use a confirmed group:

```bash
sudo ./scripts/security/configure-ssh-hardening.sh \
  --allow-groups "ssh-lab-admins"
```

Replace example account/group values with actual server identities. A typo or
omitted administrator can deny new logins. The script refuses conflicting or
invalid lists and verifies the effective allow-list before reload.

The script does not change SSH port, UFW, nftables, or other firewall settings.
If the existing configuration does not include the drop-in directory, the
script stops rather than editing the main file automatically.

## 4. Verify after reload

On the Server, run:

```bash
sudo ./scripts/security/verify-ssh.sh
```

The verifier checks service active/enabled, `sshd -t`, the effective settings
from `sshd -T`, and that each effective SSH port has a listening TCP socket. It
also displays read-only firewall status. It does not claim that a remote
Client login succeeded.

From the Client, open a **new** terminal and test the actual login with
public-key authentication only:

```bash
ssh -p <SSH_PORT> \
  -o PreferredAuthentications=publickey \
  -o PasswordAuthentication=no \
  <SERVER_USERNAME>@<SERVER_IP>
```

Replace the placeholders with observed values. Confirm the expected account
and hostname, then open a second fresh session before closing the old one.
Keep the UTM console available. Do not claim completion based only on
`systemctl reload` or `sshd -T`; the Client login is a separate acceptance
check.

## 5. Rollback

The script retains a full backup directory and prints its path. It also
automatically restores the previous drop-in (or removes the newly created one)
if syntax, effective-setting, reload, or service checks fail after the change.

If a new Client connection fails, keep any existing session open and use the
UTM Server console. Find the backup directory printed by the script:

```bash
sudo ls -dt /var/backups/ssh-hardening-*/ssh | head
```

Set `BACKUP_SSH` to the exact path returned, then restore only this managed
drop-in. This preserves unrelated host keys and other SSH files:

```bash
BACKUP_SSH='<exact-backup-path-ending-in-/ssh>'
DROPIN=/etc/ssh/sshd_config.d/00-00-secured-file-transfer-hardening.conf

if sudo test -e "$BACKUP_SSH/sshd_config.d/00-00-secured-file-transfer-hardening.conf"; then
  sudo cp -a "$BACKUP_SSH/sshd_config.d/00-00-secured-file-transfer-hardening.conf" "$DROPIN"
else
  sudo rm -f "$DROPIN"
fi

sudo sshd -t
sudo systemctl reload ssh
sudo systemctl status ssh --no-pager
```

If `sshd -t` fails after restoring, do not reload. Use the UTM console and
inspect the backup/configuration before proceeding. Keep the backup until both
the server-side checks and new Client key login pass.

## Limitations

- The scripts target Ubuntu with systemd and the `ssh` service unit.
- `sshd -T` is used because configuration may be assembled from `Include`
  files. For `Match`-specific policy, also use `sshd -T -C` with the actual
  connection context.
- The scripts do not configure firewall policy or alter the port.
- No script can prove an independent Client session is usable. The operator
  confirmation and post-reload Client test are required.
- This is a lab hardening baseline, not a complete or certified security
  assessment.
