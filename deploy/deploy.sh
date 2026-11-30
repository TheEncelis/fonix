#!/usr/bin/env bash
# Deploy the current code to the production server (run from Git Bash or any Unix shell).
#
#   bash deploy/deploy.sh               # code only: database and uploads on the server are kept
#   bash deploy/deploy.sh --with-data   # ALSO replace the server database and media with the local ones
#
# Override the target with FONIX_HOST=user@host and FONIX_SSH_KEY=path/to/key.
set -euo pipefail
cd "$(dirname "$0")/.."

HOST=${FONIX_HOST:-ubuntu@130.210.48.24}
KEY=${FONIX_SSH_KEY:-ssh-key-2026-11-30.key}
SSH_OPTS=(-i "$KEY" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20)
WITH_DATA=0
[[ "${1:-}" == "--with-data" ]] && WITH_DATA=1

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

echo "Packing code..."
tar -czf "$work/release.tgz" \
  --exclude=./.git --exclude=./.claude --exclude=./node_modules --exclude=./backups \
  --exclude=./.env --exclude='*.key' --exclude='*.pem' --exclude=__pycache__ --exclude='*.pyc' \
  --exclude=./staticfiles --exclude=./media --exclude=./private_media --exclude=./db.sqlite3 \
  --exclude='./db.sqlite3-*' --exclude=./logo.png --exclude=./deploy/.admin-password \
  .

files=("$work/release.tgz")
if (( WITH_DATA )); then
  echo "Packing database and uploads..."
  python -c "import sqlite3,sys; s=sqlite3.connect('db.sqlite3'); d=sqlite3.connect(sys.argv[1]); s.backup(d); d.close()" "$work/db.sqlite3"
  tar -czf "$work/data.tgz" -C "$work" db.sqlite3 -C "$PWD" media private_media
  files+=("$work/data.tgz")
fi

echo "Uploading to $HOST..."
scp "${SSH_OPTS[@]}" -q "${files[@]}" "$HOST:/tmp/"

remote="sudo /usr/local/sbin/fonix-update /tmp/release.tgz"
(( WITH_DATA )) && remote+=" /tmp/data.tgz"
ssh "${SSH_OPTS[@]}" "$HOST" "$remote; rm -f /tmp/release.tgz /tmp/data.tgz"
echo "Done: https://fonix-uz.duckdns.org"
