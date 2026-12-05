#!/usr/bin/env bash

set -Eeuo pipefail

failures=0

fail() {
    printf 'FAIL: %s\n' "$1" >&2
    failures=$((failures + 1))
}

pass() {
    printf 'PASS: %s\n' "$1"
}

if (( EUID != 0 )); then
    printf 'Run with sudo: sudo ./scripts/security/verify-ssh.sh\n' >&2
    exit 1
fi

if [[ ! -r /etc/os-release ]]; then
    printf 'Cannot identify the operating system.\n' >&2
    exit 1
fi
# shellcheck disable=SC1091
source /etc/os-release
if [[ ${ID:-} != ubuntu ]]; then
    printf 'This verifier supports Ubuntu only (detected ID=%s).\n' "${ID:-unknown}" >&2
    exit 1
fi

for command_name in sshd systemctl ss; do
    if ! command -v "$command_name" >/dev/null 2>&1; then
        printf 'Required command is missing: %s\n' "$command_name" >&2
        exit 1
    fi
done

if ! systemctl is-active --quiet ssh; then
    fail "ssh service is not active"
else
    pass "ssh service is active"
fi

if ! systemctl is-enabled --quiet ssh; then
    fail "ssh service is not enabled at boot"
else
    pass "ssh service is enabled at boot"
fi

if ! sshd -t; then
    fail "sshd -t rejected the configuration"
    exit 1
fi
pass "sshd -t accepted the complete configuration"

if ! effective_config="$(sshd -T)"; then
    fail "Could not read effective configuration with sshd -T"
    exit 1
fi

expected_values=(
    "permitrootlogin no"
    "pubkeyauthentication yes"
    "passwordauthentication no"
    "permitemptypasswords no"
    "maxauthtries 3"
    "x11forwarding no"
)
for expected in "${expected_values[@]}"; do
    if grep -Fxq -- "$expected" <<<"$effective_config"; then
        pass "effective setting: $expected"
    else
        fail "effective setting missing or different: $expected"
    fi
done
if awk '$1 == "logingracetime" && ($2 == "30" || $2 == "30s") { found = 1 } END { exit !found }' \
    <<<"$effective_config"; then
    pass "effective setting: logingracetime 30 seconds"
else
    fail "effective setting missing or different: logingracetime 30 seconds"
fi

ports="$(awk '$1 == "port" { print $2 }' <<<"$effective_config" | sort -nu)"
if [[ -z "$ports" ]]; then
    fail "No effective SSH port reported by sshd -T"
else
    listeners="$(ss -H -tlnp)"
    for port in $ports; do
        if awk -v expected_port="$port" '
            {
                count = split($4, address, ":")
                if (address[count] == expected_port) {
                    found = 1
                }
            }
            END { exit !found }
        ' <<<"$listeners"; then
            pass "effective SSH port $port has a listening TCP socket"
        else
            fail "effective SSH port $port has no listening TCP socket"
        fi
    done
fi

printf '\nEffective SSH policy (from sshd -T, including parsed Include files):\n'
awk '$1 ~ /^(port|permitrootlogin|pubkeyauthentication|passwordauthentication|permitemptypasswords|maxauthtries|logingracetime|x11forwarding|allowusers|allowgroups)$/ { print }' \
    <<<"$effective_config"

printf '\nFirewall status (read-only):\n'
if command -v ufw >/dev/null 2>&1; then
    ufw status verbose
elif command -v firewall-cmd >/dev/null 2>&1 && systemctl is-active --quiet firewalld; then
    firewall-cmd --state
    firewall-cmd --list-all
elif command -v nft >/dev/null 2>&1; then
    nft list ruleset || printf 'Could not read nftables ruleset.\n'
else
    printf 'No supported firewall status command found; check firewall/network policy manually.\n'
fi

printf '\nClient-side verification is still required. From the authorized Client, open a NEW session:\n'
printf '  ssh -p <SSH_PORT> -o PreferredAuthentications=publickey -o PasswordAuthentication=no <SERVER_USERNAME>@<SERVER_IP>\n'
printf 'Keep the current session and UTM console available until the new login succeeds.\n'

if (( failures > 0 )); then
    printf '\nVerification failed: %s check(s) failed.\n' "$failures" >&2
    exit 1
fi

printf '\nAll server-side SSH policy checks passed. Client login must still be verified separately.\n'
