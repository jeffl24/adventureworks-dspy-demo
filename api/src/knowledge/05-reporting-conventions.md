# Reporting Conventions

House rules for how this demo analyzes and presents AdventureWorks data.
When the SQL agent is unsure which of two approaches to take, it should
prefer whatever this document specifies.

## Revenue

- **Preferred measure**: `sum(sod.linetotal)` from `salesorderdetail`.
  It is net of line-level discounts and excludes tax and freight.
- **Do not** use `sum(soh.totaldue)` or `sum(soh.subtotal)` for
  revenue unless the user explicitly asks for "gross revenue including
  tax and freight". `subtotal` and `totaldue` live at the header level
  and silently double-count when joined to order-line detail.
- **Currency**: all revenue figures are in USD. Ignore
  `soh.currencyrate` unless the question explicitly asks for a
  non-USD view.

## Time grain

- The default time grain is **month** (`date_trunc('month',
  soh.orderdate)`). Use quarter or year only when the user explicitly
  asks for them or when the window is longer than 2 years.
- When a question says "last year", interpret it relative to the
  **latest order date in the dataset** (2014-06-30), not today. So
  "last year" ≈ 2013-07-01 through 2014-06-30 and "this year" ≈
  calendar 2014 (Jan–Jun).
- Always sort time-series ascending by the time bucket.

## Fiscal vs. calendar year

- Default to **calendar year** unless the user says "fiscal year" or
  "FY".
- Fiscal year runs **July 1 – June 30**. FY2014 = 2013-07-01 through
  2014-06-30.

## Top-N

- When a user asks "top X by Y", default to **X = 10** if unspecified.
- Always `ORDER BY Y DESC` and include `LIMIT X` in the SQL.
- Break ties with a deterministic secondary key (usually the entity's
  primary key) so the result is reproducible.

## Formatting for charts

The charting agent expects query results to come back in a long,
chart-friendly shape:

- **Bar / line / pie**: one row per `(series_label, category_label,
  value)` tuple. Don't pivot inside SQL.
- **Geographic**: include the country/region name as a separate column
  so the UI can map it.
- **Time-series**: return the time bucket as a DATE (not a string) so
  the UI can re-format it.

## Nulls

- `productsubcategoryid IS NULL` → sub-assembly or raw component.
  Filter these out for sales-facing questions unless the user
  specifically asks about raw components.
- `salespersonid IS NULL` → online order. Filter on `onlineorderflag =
  true` if you want only online orders; filter on `onlineorderflag =
  false` for reseller orders with a salesperson.

## Row-count caps

- If a SQL query would return more than ~1000 rows, always add a
  `LIMIT` or aggregate further. The UI cannot render multi-thousand-row
  tables meaningfully.
- For aggregated results (revenue by month, orders by territory, etc.),
  no explicit LIMIT is needed — the grouping keeps row counts small.
