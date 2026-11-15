#!/bin/bash
# db_rebuild.sh — drop and rebuild the lab database and lab roles from db/*.sql.
# DESTRUCTIVE for the lab database (synthetic, fully reproducible data). It does NOT
# touch the Docker volume or the bootstrap superuser. Requires CONFIRM=yes.
#
#   CONFIRM=yes scripts/db_rebuild.sh        (or: make db-rebuild CONFIRM=yes)
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "${CONFIRM:-}" != "yes" ]]; then
  echo "Refusing: this drops and rebuilds the lab database. Re-run with CONFIRM=yes." >&2
  exit 2
fi

COMPOSE="docker compose -f infra/compose.yaml"

$COMPOSE exec -T -u postgres db bash -euo pipefail -c '
  psql -v ON_ERROR_STOP=1 --no-psqlrc -U "$POSTGRES_USER" -d postgres -q <<SQL
DROP DATABASE IF EXISTS "$POSTGRES_DB" WITH (FORCE);
DROP ROLE IF EXISTS owner_admin, lab_baseline, emp_user, hr_user,
                    mgr_sales, mgr_it, mgr_hr, mgr_finance, mgr_ops;
CREATE DATABASE "$POSTGRES_DB";
SQL
  bash /docker-entrypoint-initdb.d/00_build.sh
'
