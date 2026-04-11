# ============================================================================
# adventureworks-dspy-demo — PostgreSQL image
#
# Bundles pgvector (for the fact and knowledge embedding systems) and the
# AdventureWorks OLTP dataset (sales analytics queried by the SQL agent).
#
# Two databases are created on first boot by the initdb scripts:
#   - postgres       application DB (chat history, facts, knowledge, etc.)
#   - adventureworks OLTP DB loaded from the committed install.sql + CSVs
# ============================================================================
FROM pgvector/pgvector:pg16

# Locale packages to keep Postgres happy with UTF-8 text data in Address.csv
# and the other internationalized columns.
RUN apt-get update \
    && apt-get install -y --no-install-recommends locales \
    && localedef -i en_US -c -f UTF-8 -A /usr/share/locale/locale.alias en_US.UTF-8 \
    && rm -rf /var/lib/apt/lists/*

ENV LANG=en_US.UTF-8 \
    LC_ALL=en_US.UTF-8

# ----------------------------------------------------------------------------
# Bake the AdventureWorks data into the image at build time so container
# startup does not need network access.
# ----------------------------------------------------------------------------
# Build context: repo root (docker-compose sets context: ..).
# The paths below are relative to that root.
COPY data/adventureworks/install.sql                /docker-entrypoint-initdb.d/aw-data/install.sql
COPY data/adventureworks/adventureworks-csvs.tar.gz /tmp/adventureworks-csvs.tar.gz

RUN tar -xzf /tmp/adventureworks-csvs.tar.gz -C /docker-entrypoint-initdb.d/aw-data/ \
    && rm /tmp/adventureworks-csvs.tar.gz \
    && ls /docker-entrypoint-initdb.d/aw-data/ | wc -l \
    && chown -R postgres:postgres /docker-entrypoint-initdb.d/aw-data

# ----------------------------------------------------------------------------
# initdb.d shell scripts — executed in filename order by the postgres
# entrypoint on first boot. See docker/postgres/initdb/.
# ----------------------------------------------------------------------------
COPY docker/postgres/initdb/ /docker-entrypoint-initdb.d/

RUN chmod +x /docker-entrypoint-initdb.d/*.sh
