#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $# -ne 2 || "$2" != "--confirm-replace-database" ]]; then
  printf 'Usage: ops/restore.sh backups/mayaflow-TIMESTAMP --confirm-replace-database\n'
  printf 'This replaces the selected deployment database. Stop backend and worker first.\n'
  exit 2
fi
backup_base="$1"
[[ -f "$backup_base.dump" && -f "$backup_base-uploads.tar.gz" ]]
docker compose exec -T db sh -c 'pg_restore --clean --if-exists --no-owner --exit-on-error -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$backup_base.dump"
docker compose run --rm --no-deps -T backend tar -C /app/data -xzf - < "$backup_base-uploads.tar.gz"
printf 'Restore completed. Run migrations, verify permissions and test the restored application before restarting traffic.\n'
