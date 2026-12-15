#!/bin/sh
set -eu
# Values are supplied as SQL variables, never concatenated into SQL identifiers/literals.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v app_password="$APP_DATABASE_PASSWORD" -v owner_role="$POSTGRES_USER" -v db_name="$POSTGRES_DB" <<'SQL'
SELECT format('CREATE ROLE mayaflow_app LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS', :'app_password') \gexec
GRANT USAGE ON SCHEMA public TO mayaflow_app;
SELECT format('GRANT CONNECT ON DATABASE %I TO mayaflow_app', :'db_name') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO mayaflow_app', :'owner_role') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO mayaflow_app', :'owner_role') \gexec
SQL
