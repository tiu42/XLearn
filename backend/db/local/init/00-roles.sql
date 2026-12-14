-- Local only: login roles for the apps, with dev passwords.
-- Runs once, when the postgres volume is first created.
-- Privileges are granted by the Alembic migrations, never here.
-- In other environments these roles are created by ops with real secrets.
CREATE ROLE xl_core LOGIN PASSWORD 'xl_core';
CREATE ROLE xl_ai LOGIN PASSWORD 'xl_ai';
CREATE ROLE xl_report LOGIN PASSWORD 'xl_report';
