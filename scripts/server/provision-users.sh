#!/usr/bin/env bash
set -Eeuo pipefail

die() { printf 'ERROR: %s\n' "$1" >&2; exit 1; }
(( EUID == 0 )) || die 'Run with sudo.'
command -v useradd >/dev/null || die 'useradd is required.'
command -v usermod >/dev/null || die 'usermod is required.'
command -v sshd >/dev/null || die 'openssh-server is required.'

[[ $# -eq 2 ]] || die "Usage: $0 <admin-shell-user> <sftp-only-user>"
ADMIN_USER="$1"
SFTP_USER="$2"
JAIL_ROOT="/srv/securetransfer/jails/${SFTP_USER}"
[[ "$ADMIN_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || die 'Invalid admin username.'
[[ "$SFTP_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || die 'Invalid SFTP username.'
[[ "$ADMIN_USER" != "$SFTP_USER" ]] || die 'Admin and SFTP users must differ.'

getent passwd "$ADMIN_USER" >/dev/null || useradd --create-home --shell /bin/bash "$ADMIN_USER"
getent passwd "$SFTP_USER" >/dev/null || useradd --create-home --shell /usr/sbin/nologin "$SFTP_USER"
usermod --shell /usr/sbin/nologin "$SFTP_USER"
install -d -o root -g root -m 755 "$(dirname "$JAIL_ROOT")" "$JAIL_ROOT"
install -d -o root -g root -m 755 "$JAIL_ROOT/home"
install -d -o "$SFTP_USER" -g "$SFTP_USER" -m 700 "$JAIL_ROOT/home/$SFTP_USER"

DROPIN=/etc/ssh/sshd_config.d/20-securetransfer-sftp.conf
install -d -m 755 /etc/ssh/sshd_config.d
{
  printf '# Managed by SecureTransfer. Chroot must remain root-owned.\n'
  printf 'Match User %s\n' "$SFTP_USER"
  printf '    ChrootDirectory %s\n' "$JAIL_ROOT"
  printf '    ForceCommand internal-sftp -d /home/%s\n' "$SFTP_USER"
  printf '    AllowTcpForwarding no\n    X11Forwarding no\n    PermitTunnel no\n'
} > "$DROPIN"
chmod 600 "$DROPIN"
sshd -t
systemctl reload ssh
printf 'Provisioned admin shell=%s and SFTP-only user=%s\n' "$ADMIN_USER" "$SFTP_USER"
printf 'Chroot=%s (must remain root-owned)\n' "$JAIL_ROOT"
