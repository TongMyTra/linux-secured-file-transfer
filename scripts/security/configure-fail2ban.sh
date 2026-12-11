#!/usr/bin/env bash
set -Eeuo pipefail

die() { printf 'ERROR: %s\n' "$1" >&2; exit 1; }
(( EUID == 0 )) || die 'Run with sudo.'
[[ -r /etc/os-release ]] || die 'Cannot identify the operating system.'
. /etc/os-release
[[ "${ID:-}" == ubuntu ]] || die 'This script supports Ubuntu only.'
command -v apt-get >/dev/null || die 'apt-get is required.'
command -v systemctl >/dev/null || die 'systemctl is required.'

if ! dpkg-query -W -f='${Status}' fail2ban 2>/dev/null | grep -q 'install ok installed'; then
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y fail2ban
fi

JAIL_DIR=/etc/fail2ban/jail.d
DROPIN="$JAIL_DIR/securetransfer.local"
install -d -m 755 "$JAIL_DIR"
BACKUP_DIR="$(mktemp -d "/var/backups/securetransfer-fail2ban-$(date +%Y%m%d-%H%M%S)-XXXXXX")"
chmod 700 "$BACKUP_DIR"
printf 'INFO: Fail2ban configuration backup: %s\n' "$BACKUP_DIR"
EXISTED=0
if [[ -e "$DROPIN" ]]; then
  cp -a "$DROPIN" "$BACKUP_DIR/securetransfer.local"
  EXISTED=1
fi

CHANGED=0
SUCCESS=0
rollback() {
  local status=$?
  if (( CHANGED && ! SUCCESS )); then
    printf 'WARNING: Restoring the previous Fail2ban jail configuration.\n' >&2
    if (( EXISTED )); then
      if ! cp -a "$BACKUP_DIR/securetransfer.local" "$DROPIN"; then
        printf 'ERROR: Could not restore the Fail2ban configuration from %s.\n' "$BACKUP_DIR" >&2
        exit 1
      fi
    elif ! rm -f "$DROPIN"; then
      printf 'ERROR: Could not remove the failed Fail2ban configuration.\n' >&2
      exit 1
    fi
    if fail2ban-client -t && systemctl restart fail2ban; then
      printf 'WARNING: Previous Fail2ban configuration restored.\n' >&2
    else
      printf 'ERROR: Fail2ban rollback/restart failed; inspect %s and the UTM console.\n' "$BACKUP_DIR" >&2
    fi
  fi
  exit "$status"
}
trap rollback EXIT

TEMP_FILE="$(mktemp "$JAIL_DIR/.securetransfer.XXXXXX")"
cat >"$TEMP_FILE" <<'EOF'
[sshd]
enabled = true
backend = systemd
maxretry = 5
findtime = 10m
bantime = 1h
EOF
chmod 644 "$TEMP_FILE"
CHANGED=1
mv -f "$TEMP_FILE" "$DROPIN"
fail2ban-client -t
systemctl enable --now fail2ban
systemctl restart fail2ban
systemctl is-active --quiet fail2ban || die 'Fail2ban service is not active.'
fail2ban-client status sshd
SUCCESS=1
printf 'PASS: Fail2ban SSH jail is configured and active.\n'
