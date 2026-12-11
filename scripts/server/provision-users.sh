#!/usr/bin/env bash
set -Eeuo pipefail

die() { printf 'ERROR: %s\n' "$1" >&2; exit 1; }
(( EUID == 0 )) || die 'Run with sudo.'
command -v useradd >/dev/null || die 'useradd is required.'
command -v usermod >/dev/null || die 'usermod is required.'
command -v sshd >/dev/null || die 'openssh-server is required.'
command -v systemctl >/dev/null || die 'systemctl is required.'

[[ $# -eq 2 ]] || die "Usage: $0 <admin-shell-user> <sftp-only-user>"
ADMIN_USER="$1"
SFTP_USER="$2"
JAIL_ROOT="/srv/securetransfer/jails/${SFTP_USER}"
[[ "$ADMIN_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || die 'Invalid admin username.'
[[ "$SFTP_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || die 'Invalid SFTP username.'
[[ "$ADMIN_USER" != "$SFTP_USER" ]] || die 'Admin and SFTP users must differ.'

install -d -o root -g root -m 755 /srv/securetransfer /srv/securetransfer/jails "$JAIL_ROOT"
install -d -o root -g root -m 755 "$JAIL_ROOT/home"
install -d -o root -g root -m 755 "$JAIL_ROOT/home/$SFTP_USER"
for path in /srv /srv/securetransfer /srv/securetransfer/jails "$JAIL_ROOT"; do
  [[ "$(stat -c '%u' "$path")" == 0 ]] || die "Chroot path component is not root-owned: $path"
  mode="$(stat -c '%a' "$path")"
  (( (8#$mode & 0022) == 0 )) || die "Chroot path component is group/world-writable: $path"
done

DROPIN=/etc/ssh/sshd_config.d/20-securetransfer-sftp.conf
BACKUP_DIR="$(mktemp -d "/var/backups/securetransfer-ssh-$(date +%Y%m%d-%H%M%S)-XXXXXX")"
chmod 700 "$BACKUP_DIR"
cp -a /etc/ssh "$BACKUP_DIR/"
printf 'INFO: SSH configuration backup: %s/ssh\n' "$BACKUP_DIR"
install -d -m 755 /etc/ssh/sshd_config.d
DROPIN_EXISTED=0
if [[ -e "$DROPIN" ]]; then
  cp -a "$DROPIN" "$BACKUP_DIR/previous-dropin"
  DROPIN_EXISTED=1
fi
CHANGED=0
SUCCESS=0
ADMIN_CREATED=0
SFTP_CREATED=0
SFTP_SHELL_CHANGED=0
SFTP_OLD_SHELL=""
rollback() {
  local status=$?
  if (( SFTP_SHELL_CHANGED && ! SUCCESS )); then
    if ! usermod --shell "$SFTP_OLD_SHELL" "$SFTP_USER"; then
      printf 'ERROR: Could not restore the previous login shell for %s.\n' "$SFTP_USER" >&2
    fi
  fi
  if (( CHANGED && ! SUCCESS )); then
    printf 'WARNING: Provisioning failed; restoring the previous SSH drop-in.\n' >&2
    if (( DROPIN_EXISTED )); then
      if ! cp -a "$BACKUP_DIR/previous-dropin" "$DROPIN"; then
        printf 'ERROR: Could not restore the SSH drop-in from %s.\n' "$BACKUP_DIR" >&2
        exit 1
      fi
    else
      if ! rm -f "$DROPIN"; then
        printf 'ERROR: Could not remove the failed SSH drop-in.\n' >&2
        exit 1
      fi
    fi
    if sshd -t && systemctl reload ssh; then
      printf 'WARNING: SSH configuration restored and service reloaded.\n' >&2
    else
      printf 'ERROR: Automatic rollback could not validate/reload SSH; use the UTM console and backup %s/ssh.\n' "$BACKUP_DIR" >&2
    fi
  fi
  if (( (ADMIN_CREATED || SFTP_CREATED) && ! SUCCESS )); then
    printf 'WARNING: A newly created account remains; review accounts %s and %s manually.\n' "$ADMIN_USER" "$SFTP_USER" >&2
  fi
  exit "$status"
}
trap rollback EXIT

TEMP_DROPIN="$(mktemp /etc/ssh/sshd_config.d/.securetransfer.XXXXXX)"
{
  printf '# Managed by SecureTransfer. Chroot must remain root-owned.\n'
  printf 'Match User %s\n' "$SFTP_USER"
  printf '    ChrootDirectory %s\n' "$JAIL_ROOT"
  printf '    ForceCommand internal-sftp -d /home/%s\n' "$SFTP_USER"
  printf '    AllowTcpForwarding no\n    X11Forwarding no\n    PermitTunnel no\n'
} > "$TEMP_DROPIN"
chmod 600 "$TEMP_DROPIN"
CHANGED=1
mv -f "$TEMP_DROPIN" "$DROPIN"
sshd -t
EFFECTIVE="$(sshd -T -C "user=$SFTP_USER,host=localhost,addr=127.0.0.1")"
grep -Fxq "chrootdirectory $JAIL_ROOT" <<<"$EFFECTIVE" || die 'Effective ChrootDirectory does not match the jail.'
grep -Fxq "forcecommand internal-sftp -d /home/$SFTP_USER" <<<"$EFFECTIVE" || die 'Effective ForceCommand is not internal-sftp.'
grep -Fxq 'allowtcpforwarding no' <<<"$EFFECTIVE" || die 'TCP forwarding is not disabled for the SFTP account.'
effective_users="$(awk '$1 == "allowusers" { for (i = 2; i <= NF; i++) print $i }' <<<"$EFFECTIVE")"
if [[ -n "$effective_users" ]] && ! grep -Fxq "$SFTP_USER" <<<"$effective_users"; then
  die 'An effective AllowUsers policy excludes the SFTP account.'
fi

if ! getent passwd "$ADMIN_USER" >/dev/null; then
  useradd --create-home --shell /bin/bash "$ADMIN_USER"
  ADMIN_CREATED=1
fi
if ! getent passwd "$SFTP_USER" >/dev/null; then
  useradd --create-home --shell /usr/sbin/nologin "$SFTP_USER"
  SFTP_CREATED=1
else
  SFTP_OLD_SHELL="$(getent passwd "$SFTP_USER" | cut -d: -f7)"
  if [[ "$SFTP_OLD_SHELL" != /usr/sbin/nologin ]]; then
    usermod --shell /usr/sbin/nologin "$SFTP_USER"
    SFTP_SHELL_CHANGED=1
  fi
fi
chown "$SFTP_USER:$(id -gn "$SFTP_USER")" "$JAIL_ROOT/home/$SFTP_USER"
chmod 700 "$JAIL_ROOT/home/$SFTP_USER"
systemctl reload ssh
systemctl is-active --quiet ssh || die 'SSH service is not active after reload.'
SUCCESS=1
printf 'Provisioned admin shell=%s and SFTP-only user=%s\n' "$ADMIN_USER" "$SFTP_USER"
printf 'Chroot=%s (must remain root-owned)\n' "$JAIL_ROOT"
