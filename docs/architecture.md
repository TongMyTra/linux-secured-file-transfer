# SecureTransfer architecture

```text
React UI (sessionStorage token)
  -> same-origin Vite proxy
  -> FastAPI (non-root, local bind)
       -> Admin token: monitoring, read-only SSH command allow-list, SCP, audit, security
       -> SFTP token: SFTP filesystem APIs only
       -> Paramiko with pinned known_hosts / RejectPolicy
       -> OpenSSH scp + ssh for SCP transfers and remote SHA-256
       -> SQLite audit log (private local directory)
  -> Ubuntu OpenSSH service and internal-sftp chroot account
```

## Trust boundaries

- The API process must run as an unprivileged user on the operator workstation.
  Bind it to loopback unless a separately reviewed TLS/authentication proxy is
  deployed. The dev server is not production hardened.
- SSH host keys must be verified out-of-band and present in the configured
  `known_hosts`; an unknown or changed key fails closed. The frontend displays
  the verified key type/fingerprint from the live session.
- The backend uses separate, high-entropy Admin and SFTP API tokens, Linux
  accounts and SSH identities. Tokens are entered at runtime and held in
  browser `sessionStorage`; they are not built into Vite assets. Admin settings
  never return token or key contents.
- Arbitrary shell execution is disabled. The terminal exposes a fixed
  read-only command allow-list. File operations use SFTP path validation,
  component-by-component symlink checks, a dedicated SFTP account, and a
  server-side chroot as the isolation boundary.
- SCP operations call local OpenSSH with `shell=False`, strict host checking,
  a selected identity, and a generated, shell-quoted remote command for hash
  and atomic commit. SFTP and SCP refuse existing targets. Hash mismatch fails
  the operation and removes temporary data where possible.
- The browser polls for transfer status. The API reports bytes, percentage,
  throughput and final SHA-256 only from the actual transfer operation.
- SQLite audit data is local, parameterized, and stored under restrictive
  directory/file permissions. CSV output neutralizes spreadsheet formulas.
- Dashboard, Security Center and connection status come from the configured
  Ubuntu Server; failures are shown as errors/offline, never replaced with
  sample values.

## Operational limits

The filesystem guard rejects unsafe path components and symlink traversal, but
SFTP path validation alone cannot eliminate server-side TOCTOU races. Keep the
SFTP-only account inside the configured root-owned chroot, restrict its
permissions, and do not treat the Admin SSH account as an untrusted file
boundary. Validate the SFTP jail, firewall rules, and account restrictions on
the target Ubuntu VM. UFW/Fail2ban and SSH policy are inspected by the API;
configuration changes are deliberately done through reviewed, backed-up
server scripts rather than automatic API mutations.
