#!/usr/bin/env bash
# Installed on the server as /usr/local/sbin/fonix-update (run as root by deploy/deploy.sh).
#   fonix-update <release.tgz> [data.tgz]
# Replaces the code in /srv/fonix/app, keeps .env, the database and uploads,
# then installs requirements, migrates, collects static files and restarts gunicorn.
# If data.tgz is given (db.sqlite3 + media + private_media), the server data is
# backed up to /srv/fonix/backups and replaced.
set -euo pipefail

APP=/srv/fonix/app
VENV=/srv/fonix/venv
RELEASE=${1:?release archive required}
DATA=${2:-}

as_fonix() { sudo -u fonix -H "$@"; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tar -xzf "$RELEASE" -C "$tmp"

install -d -o fonix -g www-data -m 750 "$APP"
rsync -a --delete \
  --exclude=/.env --exclude=/db.sqlite3 --exclude=/media/ --exclude=/private_media/ --exclude=/staticfiles/ \
  "$tmp"/ "$APP"/

if [[ -n "$DATA" ]]; then
  stamp=$(date +%Y%m%d-%H%M%S)
  install -d -m 700 /srv/fonix/backups
  if [[ -f "$APP/db.sqlite3" ]]; then
    tar -czf "/srv/fonix/backups/data-$stamp.tgz" -C "$APP" db.sqlite3 media private_media 2>/dev/null || true
    echo "Previous data saved to /srv/fonix/backups/data-$stamp.tgz"
  fi
  systemctl stop fonix 2>/dev/null || true
  rm -rf "$APP/media" "$APP/private_media" "$APP/db.sqlite3"
  tar -xzf "$DATA" -C "$APP"
fi

# Ownership and permissions: nginx (www-data) may read code, static and media only.
chown -R fonix:www-data "$APP"
find "$APP" -type d -exec chmod 750 {} +
find "$APP" -type f -exec chmod 640 {} +
[[ -f "$APP/.env" ]] && chmod 600 "$APP/.env"
[[ -f "$APP/db.sqlite3" ]] && chmod 600 "$APP/db.sqlite3"
install -d -o fonix -g www-data -m 750 "$APP/media"
install -d -o fonix -g fonix -m 700 "$APP/private_media"
chown -R fonix:fonix "$APP/private_media"

as_fonix "$VENV/bin/pip" install --quiet --disable-pip-version-check -r "$APP/requirements.txt"
cd "$APP"
as_fonix "$VENV/bin/python" manage.py migrate --noinput
as_fonix "$VENV/bin/python" manage.py collectstatic --noinput --clear -v 0
as_fonix "$VENV/bin/python" manage.py check --deploy --fail-level ERROR

systemctl restart fonix
systemctl is-active --quiet fonix && echo "Fonix is running."
