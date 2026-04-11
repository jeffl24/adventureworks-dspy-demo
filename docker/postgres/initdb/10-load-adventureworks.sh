#!/bin/bash
# ============================================================================
# Load AdventureWorks schema and data into the `adventureworks` database.
#
# `install.sql` is lorint's Postgres port — it creates schemas, tables,
# constraints, views, and runs `\copy` against each of the 67 CSVs it expects
# in the current working directory.
# ============================================================================
set -euo pipefail

AW_DATA_DIR="/docker-entrypoint-initdb.d/aw-data"

echo "[initdb] Loading AdventureWorks into the adventureworks database..."
echo "[initdb]   data dir: ${AW_DATA_DIR}"
echo "[initdb]   CSV count: $(ls "${AW_DATA_DIR}"/*.csv 2>/dev/null | wc -l)"

# install.sql uses `\copy ./Xyz.csv` (relative paths). `cd` into the data dir
# so those relative paths resolve correctly.
cd "${AW_DATA_DIR}"

psql -v ON_ERROR_STOP=1 \
     --username "$POSTGRES_USER" \
     --dbname adventureworks \
     -f install.sql

echo "[initdb] AdventureWorks load complete."

# Quick sanity check
psql -v ON_ERROR_STOP=1 \
     --username "$POSTGRES_USER" \
     --dbname adventureworks \
     -c "SELECT count(*) AS sales_orders FROM sales.salesorderheader;" \
     -c "SELECT count(*) AS sales_order_lines FROM sales.salesorderdetail;" \
     -c "SELECT count(*) AS products FROM production.product;"
