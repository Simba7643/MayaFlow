#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
backup_dir="${1:-backups}"
mkdir -p "$backup_dir"
chmod 700 "$backup_dir"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
umask 077
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$backup_dir/mayaflow-$stamp.dump"
docker compose exec -T backend tar -C /app/data -czf - uploads > "$backup_dir/mayaflow-$stamp-uploads.tar.gz"
sha256sum "$backup_dir/mayaflow-$stamp.dump" "$backup_dir/mayaflow-$stamp-uploads.tar.gz" > "$backup_dir/mayaflow-$stamp.sha256"
printf 'Backup created: %s/mayaflow-%s\n' "$backup_dir" "$stamp"
printf 'Encrypt these files before off-site transfer and test recovery in staging.\n'
