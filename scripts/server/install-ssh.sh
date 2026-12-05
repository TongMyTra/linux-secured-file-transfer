#!/usr/bin/env bash

set -Eeuo pipefail

on_error() {
    local exit_code=$?
    printf 'ERROR: command failed at line %s (exit %s).\n' "$1" "$exit_code" >&2
    exit "$exit_code"
}
trap 'on_error "$LINENO"' ERR

fail() {
    printf 'ERROR: %s\n' "$1" >&2
    exit 1
}

info() {
    printf 'INFO: %s\n' "$1"
}

warn() {
    printf 'WARNING: %s\n' "$1" >&2
}

if [[ ${EUID} -ne 0 ]]; then
    fail "Run this script with sudo: sudo bash scripts/server/install-ssh.sh"
fi

if [[ ! -r /etc/os-release ]]; then
    fail "/etc/os-release is missing or unreadable; cannot identify the operating system."
fi

# shellcheck disable=SC1091
source /etc/os-release
if [[ ${ID:-} != "ubuntu" ]]; then
    fail "This script supports Ubuntu only (detected ID=${ID:-unknown}). No changes were made."
fi

if ! command -v apt-get >/dev/null 2>&1; then
    fail "apt-get is unavailable; this does not appear to be a supported Ubuntu system."
fi

for required_command in systemctl dpkg-query; do
    if ! command -v "$required_command" >/dev/null 2>&1; then
        fail "Required command '$required_command' is unavailable."
    fi
done

if [[ ! -d /run/systemd/system ]]; then
    fail "systemd is not running; this script requires a normal Ubuntu Server system."
fi

if dpkg-query -W -f='${db:Status-Status}' openssh-server 2>/dev/null | grep -qx 'installed'; then
    info "OpenSSH Server package is already installed; skipping package installation."
else
    info "OpenSSH Server is missing; updating package lists."
    apt-get update
    info "Installing OpenSSH Server."
    DEBIAN_FRONTEND=noninteractive apt-get install -y openssh-server
fi

if ! command -v sshd >/dev/null 2>&1; then
    fail "The openssh-server package is installed, but sshd was not found."
fi

if ! command -v ss >/dev/null 2>&1; then
    fail "The 'ss' command is unavailable; install the Ubuntu iproute2 package and rerun."
fi

info "Enabling and starting the ssh service."
systemctl enable --now ssh

if ! systemctl is-active --quiet ssh; then
    systemctl status ssh --no-pager || true
    fail "The ssh service is not active."
fi

if ! systemctl is-enabled --quiet ssh; then
    fail "The ssh service is not enabled to start at boot."
fi

info "SSH service status:"
systemctl status ssh --no-pager --full

info "Validating the effective SSH configuration without changing it."
if ! effective_config="$(sshd -T)"; then
    fail "sshd rejected the current configuration. Review it before proceeding."
fi

mapfile -t ssh_ports < <(awk '$1 == "port" { print $2 }' <<<"$effective_config" | sort -nu)
if (( ${#ssh_ports[@]} == 0 )); then
    fail "Could not determine the effective SSH port from sshd -T."
fi

info "Effective SSH port(s): ${ssh_ports[*]}"
info "Listening TCP sockets:"
ss -tlnp

listeners="$(ss -H -tlnp)"
sshd_listeners="$(awk '/sshd/ { print }' <<<"$listeners")"
if [[ -z "$sshd_listeners" ]]; then
    fail "No listening TCP socket owned by sshd was found."
fi

for port in "${ssh_ports[@]}"; do
    if ! awk -v expected_port="$port" '
        /sshd/ {
            count = split($4, address, ":")
            if (address[count] == expected_port) {
                found = 1
            }
        }
        END { exit !found }
    ' <<<"$listeners"; then
        fail "sshd is configured for port $port, but no matching listener was found."
    fi
done

info "Checking firewall status (no firewall rules will be changed)."
if command -v ufw >/dev/null 2>&1; then
    ufw status verbose
    if ufw status 2>/dev/null | grep -q '^Status: active'; then
        warn "UFW is active. Confirm that an appropriate rule permits SSH from the trusted Client."
    else
        warn "UFW is not active. This script will not enable or configure it."
    fi
elif command -v firewall-cmd >/dev/null 2>&1 && systemctl is-active --quiet firewalld; then
    firewall-cmd --state
    firewall-cmd --list-all
    warn "Review the firewalld rules and confirm SSH is reachable from the trusted Client."
elif command -v nft >/dev/null 2>&1; then
    info "UFW/firewalld status is unavailable; nftables ruleset follows if readable."
    nft list ruleset || warn "Could not read the nftables ruleset."
    warn "Confirm that the active firewall permits SSH from the trusted Client."
else
    warn "No supported firewall status command was found; verify host/network firewall rules manually."
fi

info "Server hostname: $(hostname)"
server_addresses="$(hostname -I 2>/dev/null || true)"
if [[ -n "$server_addresses" ]]; then
    info "Server IP address(es): $server_addresses"
else
    warn "No non-loopback IP address was reported; verify the UTM network adapter and IP configuration."
fi

server_user="$(id -un)"
for port in "${ssh_ports[@]}"; do
    printf '\nFrom the authorized Ubuntu Client, test this server:\n'
    printf '  nc -vz -w 3 <SERVER_IP> %s\n' "$port"
    printf '  ssh -p %s %s@<SERVER_IP>\n' "$port" "$server_user"
done

info "OpenSSH Server is active and enabled. Client connectivity must be verified from the Client VM."
