#!/usr/bin/env bash
set -Eeuo pipefail

die() { printf 'ERROR: %s\n' "$1" >&2; exit 1; }
(( EUID == 0 )) || die 'Run with sudo.'
[[ $# -eq 1 ]] || die "Usage: $0 <trusted-client-CIDR>"
[[ -r /etc/os-release ]] || die 'Cannot identify the operating system.'
. /etc/os-release
[[ "${ID:-}" == ubuntu ]] || die 'This script supports Ubuntu only.'
command -v sshd >/dev/null || die 'openssh-server is required.'
command -v python3 >/dev/null || die 'python3 is required.'
command -v systemctl >/dev/null || die 'systemctl is required.'
command -v apt-get >/dev/null || die 'apt-get is required.'

CLIENT_CIDR="$1"
SSH_CLIENT_ADDR="${SSH_CONNECTION:-}"
SSH_CLIENT_ADDR="${SSH_CLIENT_ADDR%% *}"
python3 - "$CLIENT_CIDR" "$SSH_CLIENT_ADDR" <<'PY'
import ipaddress
import sys

try:
    network = ipaddress.ip_network(sys.argv[1], strict=False)
    if sys.argv[2] and ipaddress.ip_address(sys.argv[2]) not in network:
        raise ValueError("the current SSH client is not inside the allowed CIDR")
except ValueError as exc:
    print(f"ERROR: invalid or unsafe client CIDR: {exc}", file=sys.stderr)
    raise SystemExit(1)
PY

PORTS="$(sshd -T | awk '$1 == "port" { print $2 }' | sort -u)"
[[ "$(wc -l <<<"$PORTS" | tr -d ' ')" == 1 ]] || die 'Expected exactly one effective SSH port; inspect sshd -T manually.'
SSH_PORT="$PORTS"
[[ "$SSH_PORT" =~ ^[0-9]+$ ]] && (( SSH_PORT >= 1 && SSH_PORT <= 65535 )) || die 'Invalid effective SSH port.'

if ! command -v ufw >/dev/null; then
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y ufw
fi
STATUS="$(ufw status verbose)"
[[ "$STATUS" != *"Status: inactive"* ]] && WAS_ACTIVE=1 || WAS_ACTIVE=0
if grep -Eq '^Default:[[:space:]]*allow[[:space:]]+\(incoming\)' <<<"$STATUS"; then
  die 'UFW default incoming policy is allow; review required services and change the default policy manually before restricting SSH.'
fi
if awk -v port="$SSH_PORT/tcp" -v cidr="$CLIENT_CIDR" '
  ($1 == port || $1 == "OpenSSH") {
    for (i = 1; i < NF; i++) {
      if ($i == "ALLOW" && $(i + 1) == "IN" && $(i + 2) != cidr) {
        print
        bad = 1
      }
    }
  }
  END { exit bad ? 0 : 1 }
' <<<"$STATUS"; then
  die 'An existing SSH allow rule is broader or different than the requested CIDR. Review UFW rules manually; no changes were made.'
fi
if (( WAS_ACTIVE )); then
  CONFIRM="ADD SSH RULE FOR $CLIENT_CIDR"
  printf 'UFW is active. This will allow SSH port %s only from %s.\n' "$SSH_PORT" "$CLIENT_CIDR"
else
  CONFIRM="ENABLE UFW WITH SSH ACCESS RESTRICTED TO $CLIENT_CIDR"
  printf 'WARNING: enabling UFW may affect other incoming services. SSH will be allowed from %s only.\n' "$CLIENT_CIDR"
fi
read -r -p "Type '$CONFIRM' to continue: " ANSWER
[[ "$ANSWER" == "$CONFIRM" ]] || die 'Confirmation did not match; no firewall rules changed.'

BACKUP_DIR="$(mktemp -d "/var/backups/securetransfer-ufw-$(date +%Y%m%d-%H%M%S)-XXXXXX")"
chmod 700 "$BACKUP_DIR"
cp -a /etc/ufw "$BACKUP_DIR/"
printf 'INFO: UFW configuration backup: %s/ufw\n' "$BACKUP_DIR"
CHANGED=0
SUCCESS=0
rollback() {
  local status=$?
  if (( CHANGED && ! SUCCESS )); then
    printf 'WARNING: Restoring the previous UFW configuration.\n' >&2
    if ! cp -a "$BACKUP_DIR/ufw/." /etc/ufw/; then
      printf 'ERROR: Could not restore UFW configuration from %s; use the UTM console.\n' "$BACKUP_DIR" >&2
      exit 1
    fi
    if (( WAS_ACTIVE )); then
      if ! ufw reload; then
        printf 'ERROR: UFW reload failed during rollback; use the UTM console and backup %s.\n' "$BACKUP_DIR" >&2
        exit 1
      fi
    else
      if ! ufw --force disable; then
        printf 'ERROR: Could not disable UFW during rollback; use the UTM console.\n' >&2
        exit 1
      fi
    fi
    printf 'WARNING: UFW rollback attempted. Keep the UTM console available.\n' >&2
  fi
  exit "$status"
}
trap rollback EXIT

RULE="$SSH_PORT/tcp ALLOW IN $CLIENT_CIDR"
if ! ufw status | grep -Fq "$RULE"; then
  CHANGED=1
  ufw allow from "$CLIENT_CIDR" to any port "$SSH_PORT" proto tcp comment SecureTransfer-SSH
fi
if (( ! WAS_ACTIVE )); then
  CHANGED=1
  ufw --force enable
fi

if ! ufw status | grep -Fq "$RULE"; then
  printf 'ERROR: expected SSH rule is missing. Restore backup: %s/ufw\n' "$BACKUP_DIR" >&2
  exit 1
fi
ufw status verbose
printf 'PASS: UFW permits SSH port %s from %s. Verify a new SSH session before closing the current one.\n' "$SSH_PORT" "$CLIENT_CIDR"
SUCCESS=1
