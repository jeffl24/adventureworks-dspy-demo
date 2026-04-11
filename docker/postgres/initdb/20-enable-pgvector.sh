#!/bin/bash
# ============================================================================
# Enable the `vector` extension on the application database so the fact
# learning system and the knowledge RAG agent can store/query embeddings.
# ============================================================================
set -euo pipefail

echo "[initdb] Enabling pgvector on ${POSTGRES_DB}..."

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE EXTENSION IF NOT EXISTS vector;
EOSQL

echo "[initdb] pgvector enabled on ${POSTGRES_DB}."
