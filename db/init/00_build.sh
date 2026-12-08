#!/bin/bash
# Runs once, on the first start of an empty pgdata volume (postgres entrypoint).
# Loads role passwords from the compose secret (infra/.env) into this process only,
# then builds the lab database with db/build.sql.
set -euo pipefail

set -a
# shellcheck disable=SC1091
. /run/secrets/lab_env
set +a

psql -v ON_ERROR_STOP=1 --no-psqlrc -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /lab/db/build.sql
