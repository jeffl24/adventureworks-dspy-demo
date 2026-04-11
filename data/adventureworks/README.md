# AdventureWorks Data Files

This directory contains the **AdventureWorks OLTP** database schema and data,
adapted for PostgreSQL. The files here are loaded into the `adventureworks`
database by the postgres Docker image at first boot (see
`docker/postgres/initdb/`).

## Files in this directory

| File                           | Size | Source                                                                                    |
| ------------------------------ | ---- | ----------------------------------------------------------------------------------------- |
| `install.sql`                  | 190K | [lorint/AdventureWorks-for-Postgres](https://github.com/lorint/AdventureWorks-for-Postgres) — MIT License. Creates schemas, tables, primary/foreign keys, views. Kept as plain text so schema changes are visible in git history. |
| `adventureworks-csvs.tar.gz`   | 18M  | 69 tab-delimited CSV files from Microsoft's [AdventureWorks OLTP archive](https://github.com/Microsoft/sql-server-samples/releases/download/adventureworks/AdventureWorks-oltp-install-script.zip), post-processed by lorint's `update_csvs.rb` (Address.csv transcoded from Windows-1252 to UTF-8). MIT License. |
| `LICENSE.lorint`               | 1K   | MIT License from `lorint/AdventureWorks-for-Postgres`.                                    |

The Docker build extracts the tarball into `/docker-entrypoint-initdb.d/aw-data/` so that at first container boot the initdb scripts can run `\copy` against the CSVs.

The dataset represents a fictitious bicycle-parts wholesaler **Adventure Works
Cycles**. It ships with:

- **68 tables** across 5 schemas: `person`, `humanresources`, `production`,
  `purchasing`, `sales`
- ~290 employees, ~500 products, ~20 000 customers, ~31 000 sales orders
- ~121 000 sales order line items

> **Note on case**: Although `install.sql` references tables and columns in
> CamelCase (e.g. `Sales.SalesOrderHeader`, `ProductID`), unquoted identifiers
> are folded to lowercase by PostgreSQL. The live database has lowercase
> identifiers (e.g. `sales.salesorderheader`, `productid`). The SQL agent must
> generate queries using lowercase names.

## How to regenerate the files

If you ever need to regenerate `install.sql` or the CSVs from scratch (e.g. to
upgrade to a newer release):

```bash
# 1. Clone the Postgres port and grab install.sql + update_csvs.rb
git clone https://github.com/lorint/AdventureWorks-for-Postgres.git /tmp/awpg

# 2. Download Microsoft's OLTP CSV archive
curl -L -o /tmp/aw-oltp.zip \
  https://github.com/Microsoft/sql-server-samples/releases/download/adventureworks/AdventureWorks-oltp-install-script.zip

# 3. Unzip into the same directory as update_csvs.rb
mkdir -p /tmp/awpg/data && cd /tmp/awpg/data
unzip /tmp/aw-oltp.zip
cp /tmp/awpg/update_csvs.rb /tmp/awpg/install.sql .

# 4. Run the ruby post-processor (only Address.csv is actually rewritten)
ruby update_csvs.rb

# 5. Rebuild the committed artifacts
tar -czf adventureworks-csvs.tar.gz *.csv
cp install.sql adventureworks-csvs.tar.gz \
  /Users/jefflim/projects/adventureworks-dspy-demo/data/adventureworks/
```

## License

Both upstream projects are MIT-licensed. A copy of lorint's LICENSE ships with
this directory as `LICENSE.lorint`.
