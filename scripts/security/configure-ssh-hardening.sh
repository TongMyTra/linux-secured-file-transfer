#!/usr/bin/env bash

set -Eeuo pipefail

readonly CONFIG_DIR="/etc/ssh/sshd_config.d"
readonly CONFIG_FILE="$CONFIG_DIR/00-00-secured-file-transfer-hardening.conf"
readonly BACKUP_ROOT="/var/backups"

changed=0
backup_dir=""
temp_file=""
allow_users=""
allow_groups=""

usage() {
    cat <<'EOF'
Usage: sudo ./scripts/security/configure-ssh-hardening.sh [--allow-users "user1 user2" | --allow-groups "group1 group2"]

Applies SSH hardening through an OpenSSH drop-in. It does not change the SSH
port or firewall. PasswordAuthentication no is applied only after interactive
confirmation that key login was tested from a separate Client session.
EOF
}

log() {
    printf '%s: %s\n' "$1" "$2"
}

die() {
    log "ERROR" "$1" >&2
    exit 1
}

restore_dropin() {
    local original="$backup_dir/ssh/sshd_config.d/$(basename "$CONFIG_FILE")"

    if [[ -e "$original" ]]; then
        cp -a -- "$original" "$CONFIG_FILE" || return 1
    else
        rm -f -- "$CONFIG_FILE" || return 1
    fi

    if sshd -t && systemctl reload ssh; then
        log "WARNING" "Previous drop-in restored and SSH service reloaded."
        changed=0
        return 0
    fi

    log "CRITICAL" "Could not validate/reload the restored configuration; use the UTM console." >&2
    return 1
}

on_exit() {
    local status=$?
    if (( status != 0 && changed == 1 )); then
        log "WARNING" "An error occurred after the configuration file changed; attempting automatic rollback."
        restore_dropin || true
    fi
    if [[ -n "$temp_file" && -e "$temp_file" ]]; then
        rm -f -- "$temp_file"
    fi
    exit "$status"
}
trap on_exit EXIT

validate_principal_list() {
    local value="$1"
    local kind="$2"
    local principal
    local -a principals=()

    [[ -n "$value" ]] || die "$kind list cannot be empty."
    read -r -a principals <<<"$value"
    (( ${#principals[@]} > 0 )) || die "$kind list cannot be empty."
    for principal in "${principals[@]}"; do
        [[ "$principal" =~ ^[a-zA-Z_][a-zA-Z0-9_.-]*\$?$ ]] \
            || die "Invalid $kind '$principal'; use space-separated Linux account/group names."
    done
    printf -v NORMALIZED_PRINCIPALS '%s ' "${principals[@]}"
    NORMALIZED_PRINCIPALS="${NORMALIZED_PRINCIPALS% }"
}

while (( $# > 0 )); do
    case "$1" in
        --allow-users)
            (( $# >= 2 )) || die "--allow-users requires a space-separated list."
            allow_users="$2"
            shift 2
            ;;
        --allow-groups)
            (( $# >= 2 )) || die "--allow-groups requires a space-separated list."
            allow_groups="$2"
            shift 2
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            usage >&2
            die "Unknown argument: $1"
            ;;
    esac
done

if [[ -n "$allow_users" && -n "$allow_groups" ]]; then
    die "Choose either --allow-users or --allow-groups, not both."
fi
[[ -z "$allow_users" ]] || validate_principal_list "$allow_users" "user"
[[ -z "$allow_users" ]] || allow_users="$NORMALIZED_PRINCIPALS"
[[ -z "$allow_groups" ]] || validate_principal_list "$allow_groups" "group"
[[ -z "$allow_groups" ]] || allow_groups="$NORMALIZED_PRINCIPALS"

if (( EUID != 0 )); then
    die "Run with sudo: sudo ./scripts/security/configure-ssh-hardening.sh"
fi
[[ -r /etc/os-release ]] || die "Cannot identify the operating system."
# shellcheck disable=SC1091
source /etc/os-release
[[ ${ID:-} == ubuntu ]] || die "This script supports Ubuntu only (detected ID=${ID:-unknown})."
[[ -d /run/systemd/system ]] || die "systemd is not running."
command -v sshd >/dev/null 2>&1 || die "OpenSSH server (sshd) is not installed."
command -v systemctl >/dev/null 2>&1 || die "systemctl is unavailable."
systemctl is-active --quiet ssh || die "The ssh service must be active before hardening."
[[ -f /etc/ssh/sshd_config ]] || die "/etc/ssh/sshd_config is missing."

if ! grep -Eq '^[[:space:]]*Include[[:space:]].*/etc/ssh/sshd_config\.d/\*\.conf([[:space:]]|$)' /etc/ssh/sshd_config; then
    die "The main sshd_config does not include /etc/ssh/sshd_config.d/*.conf; refusing to edit the main file automatically."
fi

if [[ -L "$CONFIG_FILE" ]]; then
    die "$CONFIG_FILE is a symlink; refusing to replace it."
fi

if ! current_config="$(sshd -T)"; then
    die "Current effective SSH configuration is invalid; fix it before hardening."
fi

current_ports="$(awk '$1 == "port" { print $2 }' <<<"$current_config" | sort -nu)"
[[ -n "$current_ports" ]] || die "Could not read the current effective SSH port."

log "INFO" "Current effective SSH policy:"
awk '$1 ~ /^(permitrootlogin|pubkeyauthentication|passwordauthentication|permitemptypasswords|maxauthtries|logingracetime|x11forwarding|allowusers|allowgroups)$/ { print }' \
    <<<"$current_config"
log "INFO" "Current effective SSH port(s): $current_ports"

printf '%s\n' \
    "Before continuing, verify on the Ubuntu Client that SSH key login succeeds" \
    "in a separate, new session to this server account."
printf 'Type KEY-LOGIN-VERIFIED to confirm (anything else cancels): '
IFS= read -r confirmation
[[ "$confirmation" == "KEY-LOGIN-VERIFIED" ]] \
    || die "Key-login confirmation not received; no changes made."

if [[ ! -d "$CONFIG_DIR" ]]; then
    die "$CONFIG_DIR does not exist; refusing to create an unverified Include path."
fi
umask 077
backup_dir="$(mktemp -d "$BACKUP_ROOT/ssh-hardening-$(date +%Y%m%d-%H%M%S)-XXXXXX")"
chmod 700 "$backup_dir"
cp -a -- /etc/ssh "$backup_dir/ssh"
log "INFO" "Full /etc/ssh backup created at: $backup_dir/ssh"

temp_file="$(mktemp "$CONFIG_DIR/.hardening.XXXXXX")"
{
    printf '%s\n' \
        '# Managed by linux-secured-file-transfer/scripts/security/configure-ssh-hardening.sh' \
        'PermitRootLogin no' \
        'PubkeyAuthentication yes' \
        'PasswordAuthentication no' \
        'PermitEmptyPasswords no' \
        'MaxAuthTries 3' \
        'LoginGraceTime 30' \
        'X11Forwarding no'
    if [[ -n "$allow_users" ]]; then
        printf 'AllowUsers %s\n' "$allow_users"
    elif [[ -n "$allow_groups" ]]; then
        printf 'AllowGroups %s\n' "$allow_groups"
    fi
} >"$temp_file"
chmod 600 "$temp_file"
mv -f -- "$temp_file" "$CONFIG_FILE"
temp_file=""
changed=1

if ! sshd -t; then
    die "sshd -t rejected the new configuration; automatic rollback will run."
fi

effective_config="$(sshd -T)" \
    || die "Could not read the effective SSH configuration; automatic rollback will run."

expected_values=(
    "permitrootlogin no"
    "pubkeyauthentication yes"
    "passwordauthentication no"
    "permitemptypasswords no"
    "maxauthtries 3"
    "x11forwarding no"
)
for expected in "${expected_values[@]}"; do
    grep -Fxq -- "$expected" <<<"$effective_config" \
        || die "Effective configuration does not contain '$expected'; automatic rollback will run."
done
if ! awk '$1 == "logingracetime" && ($2 == "30" || $2 == "30s") { found = 1 } END { exit !found }' \
    <<<"$effective_config"; then
    die "Effective LoginGraceTime is not 30 seconds; automatic rollback will run."
fi

effective_ports="$(awk '$1 == "port" { print $2 }' <<<"$effective_config" | sort -nu)"
[[ "$effective_ports" == "$current_ports" ]] \
    || die "The effective SSH port changed unexpectedly; automatic rollback will run."

if [[ -n "$allow_users" ]]; then
    grep -Fxq -- "allowusers $allow_users" <<<"$effective_config" \
        || die "Effective AllowUsers does not match the requested list; automatic rollback will run."
elif [[ -n "$allow_groups" ]]; then
    grep -Fxq -- "allowgroups $allow_groups" <<<"$effective_config" \
        || die "Effective AllowGroups does not match the requested list; automatic rollback will run."
fi

if ! systemctl reload ssh; then
    die "Could not reload the ssh service; automatic rollback will run."
fi
if ! systemctl is-active --quiet ssh; then
    die "The ssh service is not active after reload; automatic rollback will run."
fi

changed=0
log "INFO" "SSH hardening applied; effective configuration:"
awk '$1 ~ /^(permitrootlogin|pubkeyauthentication|passwordauthentication|permitemptypasswords|maxauthtries|logingracetime|x11forwarding|allowusers|allowgroups|port)$/ { print }' \
    <<<"$effective_config"
log "INFO" "SSH port unchanged: $effective_ports"
log "INFO" "Backup retained at: $backup_dir/ssh"
log "WARNING" "From the Client, open a NEW SSH key-authenticated session before closing the current session."
