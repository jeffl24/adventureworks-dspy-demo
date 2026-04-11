#!/bin/bash
# ============================================================================
# Create the `adventureworks` OLTP database. The default `postgres` database
# already exists from the image's POSTGRES_DB env var — we reuse that for the
# application DB (chat history, facts, knowledge embeddings).
# ============================================================================
set -euo pipefail

echo "[initdb] Creating adventureworks database..."

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE DATABASE adventureworks;
EOSQL

echo "[initdb] adventureworks database created."
