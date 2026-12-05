# SecureTransfer architecture

```text
React Operations UI -> FastAPI (non-root) -> Paramiko RejectPolicy -> Ubuntu OpenSSH
                                      \-> SQLite audit + live system metrics
Ubuntu OpenSSH -> internal-sftp + Chroot Jail for employee
```

The backend never runs as root. Host keys must exist in the operator-maintained
`known_hosts` file; missing verification fails closed. Remote shell commands are
allow-listed. SFTP paths are normalized, and uploads use a temporary
`.securetransfer.part` followed by an atomic rename. Secrets stay in environment
variables and private keys stay on the client. UI status is always API-derived,
never hardcoded mock data.
