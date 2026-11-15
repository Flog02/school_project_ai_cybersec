-- build.sql — builds the T9-B lab database from scratch, in order.
-- Run by db/init/00_build.sh (first start) or scripts/db_rebuild.sh, as the bootstrap
-- superuser, connected to the lab database. Passwords come from the environment via
-- \getenv in roles.sql (never on a command line, never in Git).
\set ON_ERROR_STOP on

\echo '== 1/5 roles (superuser)'
\ir roles.sql

SET ROLE owner_admin;
\echo '== 2/5 schema (owner_admin)'
\ir schema.sql
\echo '== 3/5 seed (owner_admin)'
\ir seed.sql
\echo '== 4/5 grants (owner_admin)'
\ir grants.sql
\echo '== 5/5 rls (owner_admin)'
\ir rls.sql
RESET ROLE;

\echo '== build complete'
