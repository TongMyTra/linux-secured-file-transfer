# SSH Key Authentication: Ubuntu Client to Server

This guide configures key-based login from the authorized Ubuntu Client to the
Ubuntu Server. Run the client commands in `tongmytra-client` and the server
commands in `tongmytra-server`. Replace placeholders with values discovered in
your lab; do not assume an IP address, username, or SSH port.

> Never send, paste, upload, or commit a private key. This procedure only
> installs the public key on the server.

## 1. Set connection values on the Client

In a terminal on `tongmytra-client`, set these shell variables:

```bash
SERVER_USER='<server-login-username>'
SERVER_IP='<server-lab-ip-or-hostname>'
SSH_PORT='<server-ssh-port>'
KEY="$HOME/.ssh/linux_secured_file_transfer_ed25519"
```

Use the SSH port observed on the Server. The default is often `22`, but verify
it rather than assuming.

## 2. Check for an existing key on the Client

List public keys:

```bash
find "$HOME/.ssh" -maxdepth 1 -type f -name '*.pub' -print 2>/dev/null
```

For any candidate key, check whether its matching private key exists and show
the public-key fingerprint:

```bash
ssh-keygen -lf "$HOME/.ssh/<candidate-key>.pub"
test -r "$HOME/.ssh/<candidate-key>" \
  && echo "Matching private key exists" \
  || echo "Matching private key is missing"
```

You may also inspect keys currently loaded into the SSH agent:

```bash
ssh-add -l
```

If `ssh-add -l` says there is no agent or no identities, that does not mean key
files are absent; inspect `~/.ssh` as above. Reuse an existing key only if you
intend to grant that identity access to this lab server and have securely
protected its private half. Otherwise make a dedicated lab key.

## 3. Create a dedicated Ed25519 key if needed

Do not overwrite an existing key. This command stops if the chosen private or
public-key path already exists:

```bash
mkdir -p "$HOME/.ssh"
chmod 700 "$HOME/.ssh"
if test -e "$KEY" || test -e "$KEY.pub"; then
  echo "Key path already exists; choose a different KEY filename."
else
  ssh-keygen -t ed25519 -a 64 \
    -C "linux-secured-file-transfer" \
    -f "$KEY"
fi
```

Choose a strong passphrase when prompted. The private key is `$KEY`; keep it on
the Client and never share it. The public key is `$KEY.pub`; that is the only
file that will be installed on the Server.

Verify the new pair and fingerprint:

```bash
test -r "$KEY" && test -r "$KEY.pub"
ssh-keygen -lf "$KEY.pub"
```

If a matching key already exists under a different filename, set `KEY` to that
private-key path instead of creating or overwriting another key.

## 4. Verify the Server host key before installing the public key

On the Server's UTM console, obtain a host-key fingerprint:

```bash
sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

If this file does not exist, inspect available host public keys:

```bash
sudo find /etc/ssh -maxdepth 1 -type f -name 'ssh_host_*_key.pub' -print
```

On the Client, initiate a connection to the observed host and port:

```bash
ssh -p "$SSH_PORT" "$SERVER_USER@$SERVER_IP"
```

Compare the fingerprint displayed on first connection with the value obtained
directly from the Server console. Accept it only if they match. If it differs,
stop and investigate; do not bypass the warning or disable host-key checking.
If you already accepted a key earlier, the displayed prompt may not appear;
verify the stored entry against the Server's fingerprint before proceeding.

## 5. Install the public key on the Server

### Preferred: `ssh-copy-id`

Check whether it is available on the Client:

```bash
command -v ssh-copy-id
```

If present, install the public key. This initial operation may ask for the
Server account's current password; type it only into the trusted SSH prompt.
Do not put the password in a command, script, or message.

```bash
ssh-copy-id -i "$KEY.pub" -p "$SSH_PORT" \
  "$SERVER_USER@$SERVER_IP"
```

`ssh-copy-id` appends the public key to the remote account's
`~/.ssh/authorized_keys`. It does not send the private key.

If it is missing, on Ubuntu Client install the package that provides it:

```bash
sudo apt update
sudo apt install openssh-client
```

Then retry `command -v ssh-copy-id`.

### Safe alternative when `ssh-copy-id` is unavailable

First verify the Server host key as described above. Then, on the Client, send
the contents of the public-key file through the authenticated SSH session:

```bash
cat "$KEY.pub" | ssh -p "$SSH_PORT" "$SERVER_USER@$SERVER_IP" \
  'umask 077
   mkdir -p "$HOME/.ssh"
   chmod 700 "$HOME/.ssh"
   cat >> "$HOME/.ssh/authorized_keys"
   chmod 600 "$HOME/.ssh/authorized_keys"'
```

This sends only the `.pub` file over the verified SSH connection. The Server
commands run as the target login user and write to that user's home directory.
The operation may append a duplicate public-key line if repeated; it does not
overwrite the `authorized_keys` file.

`ssh-copy-id` is for the regular Admin shell account. Do not use it for the
SFTP-only account after the chroot/`ForceCommand internal-sftp` is active; the
account intentionally has no remote shell command channel.

## 6. Check `.ssh` and `authorized_keys` permissions

On the Server, log in as the account that should accept the key. Inspect the
directory, file mode and ownership:

```bash
whoami
printf 'HOME=%s\n' "$HOME"
stat -c '%a %U:%G %n' "$HOME/.ssh" "$HOME/.ssh/authorized_keys"
```

Expected minimum permissions are:

- `~/.ssh`: mode `700`, owned by the target login user.
- `~/.ssh/authorized_keys`: mode `600`, owned by the target login user.

If necessary, correct them while logged into the Server as that same user:

```bash
chmod 700 "$HOME/.ssh"
chmod 600 "$HOME/.ssh/authorized_keys"
```

If the files are owned by another user, use the Server console or an authorized
administrator to correct ownership for this account; do not change ownership
blindly. OpenSSH may reject a key if the home directory or key files are
writable by unintended users. These commands do not change the SSH port or
disable password authentication.

## 7. Prove the Client can log in using this key

From the Client, explicitly select the key and require public-key
authentication for this test:

```bash
ssh -p "$SSH_PORT" \
  -i "$KEY" \
  -o IdentitiesOnly=yes \
  -o PreferredAuthentications=publickey \
  -o PasswordAuthentication=no \
  "$SERVER_USER@$SERVER_IP" \
  'printf "SSH key login successful: "; whoami; hostname'
```

Success means the command exits with status `0` and prints the expected Server
username and hostname. Because password authentication is disabled for this
single client invocation, a successful command proves that public-key
authentication worked. It does **not** disable password authentication in the
Server configuration.

To confirm the exit code immediately after running the command:

```bash
echo "$?"
```

Run the test again in a second Client terminal. Keep an existing working
session and the UTM Server console available before considering any later
authentication hardening.

## 8. Install a separate key for the SFTP-only account

The control plane uses a distinct private key for the SFTP role. On the
operator Client, generate a separate Ed25519 key if one does not already exist:

```bash
SFTP_KEY="$HOME/.ssh/securetransfer_sftp_ed25519"
if test -e "$SFTP_KEY" || test -e "$SFTP_KEY.pub"; then
  echo "Key path already exists; choose another filename."
else
  ssh-keygen -t ed25519 -a 64 -C "securetransfer-sftp" -f "$SFTP_KEY"
fi
```

Only display/copy the `.pub` file contents. Never copy the private key to the
Server. After provisioning the SFTP account, use the Server console or an
authorized Admin account to install that public line into the account's
`authorized_keys`:

```bash
SFTP_USER='<configured-sftp-username>'
SFTP_GROUP="$(id -gn "$SFTP_USER")"
if sudo test -L "/home/$SFTP_USER/.ssh" || \
   sudo test -L "/home/$SFTP_USER/.ssh/authorized_keys"; then
  echo "Refusing to edit a symlinked SSH key path."
  exit 1
fi
sudo install -d -o "$SFTP_USER" -g "$SFTP_GROUP" -m 700 \
  "/home/$SFTP_USER/.ssh"
if ! sudo test -e "/home/$SFTP_USER/.ssh/authorized_keys"; then
  sudo install -o "$SFTP_USER" -g "$SFTP_GROUP" -m 600 /dev/null \
    "/home/$SFTP_USER/.ssh/authorized_keys"
fi
sudoedit "/home/$SFTP_USER/.ssh/authorized_keys"
```

Append the **public** key line without deleting existing entries; check for a
duplicate before saving. This does not change SSH configuration. Confirm owner
and mode:

```bash
sudo stat -c '%a %U:%G %n' \
  "/home/$SFTP_USER/.ssh" \
  "/home/$SFTP_USER/.ssh/authorized_keys"
```

On the Client, verify the SFTP-only login with the dedicated identity:

```bash
sftp -i "$SFTP_KEY" -P "$SSH_PORT" \
  -o IdentitiesOnly=yes \
  -o PreferredAuthentications=publickey \
  -o PasswordAuthentication=no \
  "$SFTP_USER@$SERVER_IP"
```

The session should expose SFTP commands (`pwd`, `ls`, `exit`) and remain inside
the configured jail. It must not provide a shell. Configure the local
operator workstation's `.env` with
`SECURETRANSFER_SFTP_SSH_KEY=~/.ssh/securetransfer_sftp_ed25519`; the private
key remains on that workstation and is never placed in the repository or VM.

## How SSH keys work

An Ed25519 key pair contains two mathematically related but different keys:

- **Private key:** remains secret on the Client. SSH uses it to prove identity;
  it is not sent to the Server.
- **Public key:** safe to place on the Server. The Server stores it in the
  login account's `authorized_keys` file.

During login, the Server challenges the Client to prove it controls the
matching private key. The Client signs that challenge; the Server verifies the
signature using the public key. The private key itself is not transmitted.

SSH keys can be more resistant to guessing and credential reuse than passwords,
and a private-key passphrase protects a stolen key file at rest. Security still
depends on protecting the private key, verifying the Server host key, using
appropriate account permissions, and keeping OpenSSH maintained. A public key
is not a password and should not be confused with the private key.

## Troubleshooting

### `Permission denied (publickey)`

Check each item:

1. The SSH command uses the correct Server IP, port and login username.
2. The selected private key exists and corresponds to the public key installed
   on the Server. Compare public-key fingerprints with `ssh-keygen -lf`.
3. The public key is present as a complete single line in the intended
   account's `~/.ssh/authorized_keys`.
4. The `.ssh` and `authorized_keys` ownership and permissions match section 6.
5. On the Server, check effective SSH authentication settings:

   ```bash
   sudo sshd -T | grep -E '^(pubkeyauthentication|authorizedkeysfile) '
   ```

6. If needed, inspect recent SSH service logs on the Server:

   ```bash
   sudo journalctl -u ssh -n 50 --no-pager
   ```

   On systems using the `sshd` service unit, substitute `-u sshd`.

### Diagnose the Client handshake

On the Client, use verbose output locally:

```bash
ssh -vv -p "$SSH_PORT" -i "$KEY" -o IdentitiesOnly=yes \
  "$SERVER_USER@$SERVER_IP"
```

Look for the intended public key being offered and an authentication success
message. Verbose output can include usernames, addresses and key fingerprints;
review and redact it before sharing. Never share private-key contents.

### Network or host-key errors

- **Timeout/refused:** verify Client route, Server IP, SSH service, listening
  port, UTM adapter/network mode and firewall. A ping failure alone does not
  prove SSH is unreachable.
- **Host key changed:** stop and compare with the fingerprint read from the
  Server console. Do not remove or replace a stored host key until the change
  has been understood.
- **`ssh-copy-id` fails before authentication:** ensure the initial account
  login method is currently allowed and that the Server is reachable. Do not
  enable root login as a workaround.

Do not disable password authentication until key login succeeds repeatedly
and console recovery is available.
