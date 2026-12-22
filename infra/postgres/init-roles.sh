#!/bin/sh
# Production compose: login roles for the apps, from the passwords in the environment.
# Runs once, when the postgres volume is first created. Privileges come from the migrations.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v core_pw="$XL_CORE_DB_PASSWORD" -v ai_pw="$XL_AI_DB_PASSWORD" -v report_pw="$XL_REPORT_DB_PASSWORD" <<'SQL'
CREATE ROLE xl_core LOGIN PASSWORD :'core_pw';
CREATE ROLE xl_ai LOGIN PASSWORD :'ai_pw';
CREATE ROLE xl_report LOGIN PASSWORD :'report_pw';
SQL
