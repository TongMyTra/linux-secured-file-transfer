#!/usr/bin/env bash
set -Eeuo pipefail
[[ $# -ge 2 ]] || { echo "Usage: $0 <local-file> <remote-user@host:/absolute/path> [port]" >&2; exit 2; }
LOCAL=$1; DEST=$2; PORT=${3:-22}
[[ -f "$LOCAL" ]] || { echo "Local file does not exist: $LOCAL" >&2; exit 1; }
command -v scp >/dev/null || { echo 'scp is required.' >&2; exit 1; }
command -v sha256sum >/dev/null || { echo 'sha256sum is required.' >&2; exit 1; }
BEFORE=$(sha256sum "$LOCAL" | awk '{print $1}')
echo "SHA256 before: $BEFORE"
scp -P "$PORT" -o StrictHostKeyChecking=yes "$LOCAL" "$DEST"
REMOTE_PATH=${DEST#*:}
REMOTE_HASH=$(ssh -p "$PORT" -o StrictHostKeyChecking=yes "${DEST%%:*}" "sha256sum -- $(printf '%q' "$REMOTE_PATH")" | awk '{print $1}')
echo "SHA256 remote: $REMOTE_HASH"
[[ "$BEFORE" == "$REMOTE_HASH" ]] || { echo 'FAIL: digest mismatch' >&2; exit 1; }
echo 'PASS: SHA-256 matches'
