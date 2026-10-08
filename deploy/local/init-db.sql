-- ==============================================================================
-- KAIVINAI — LOCAL DEVELOPMENT DATABASE INITIALIZATION SCRIPT
-- Mounted to /docker-entrypoint-initdb.d/init-db.sql
-- Enables required PostgreSQL extensions on container initialization.
-- Zero table schema modifications (Alembic manages tables in Stage 06).
-- ==============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector";
