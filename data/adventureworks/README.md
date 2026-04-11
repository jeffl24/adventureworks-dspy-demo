# AdventureWorks Data Files

This directory contains the **AdventureWorks OLTP** database schema and data,
adapted for PostgreSQL. The files here are loaded into the `adventureworks`
database by the postgres Docker image at first boot (see
`docker/postgres/initdb/`).

## Provenance

| File                  | Source                                                                                    |
| --------------------- | ----------------------------------------------------------------------------------------- |
| `install.sql`         | [lorint/AdventureWorks-for-Postgres](https://github.com/lorint/AdventureWorks-for-Postgres) — MIT License |
| `update_csvs.rb`      | Same repo — converts Microsoft's CSVs into a Postgres-friendly format                     |
| `*.csv`               | [Microsoft/sql-server-samples](https://github.com/Microsoft/sql-server-samples/releases/download/adventureworks/AdventureWorks-oltp-install-script.zip) — MIT License, post-processed by `update_csvs.rb` |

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

# 4. Run the ruby post-processor (converts SQL Server CSVs to tab-delimited)
ruby update_csvs.rb

# 5. Copy into this repo
cp install.sql *.csv \
  /Users/jefflim/projects/adventureworks-dspy-demo/data/adventureworks/
```

## License

Both upstream projects are MIT-licensed. A copy of lorint's LICENSE ships with
this directory as `LICENSE.lorint`.
