# Sales Process and Order Lifecycle

This document explains how sales data is structured in the AdventureWorks
OLTP schema and which columns to use for common sales questions.

## The order-line spine

Every revenue question in this dataset eventually walks the
**order-line spine**:

```
sales.salesorderheader soh
  JOIN sales.salesorderdetail sod ON sod.salesorderid = soh.salesorderid
  JOIN production.product p       ON p.productid     = sod.productid
```

- `salesorderheader` is one row per order (one customer, one ship date,
  one billing address).
- `salesorderdetail` is one row per line item on that order — this is
  where unit prices, discounts, and line totals live.
- Each line points at a single `production.product`.

### Preferred revenue measure

Always compute revenue as
`sum(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount))`. The
Microsoft SQL Server original exposes this as a computed `linetotal`
column, but the lorint postgres port **dropped it** — if you try to
`SELECT sod.linetotal` the query will fail with an "undefined column"
error. Do **not** use `sum(soh.totaldue)` for product revenue either —
that includes freight and tax and will over-count.

| You want…                       | Use                                            |
|---------------------------------|------------------------------------------------|
| Net product revenue             | `sum(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount))` |
| Gross revenue incl. tax/freight | `sum(soh.totaldue)`                            |
| Units sold                      | `sum(sod.orderqty)`                            |
| Order count                     | `count(distinct soh.salesorderid)`             |
| Average order value             | `sum(soh.subtotal) / count(*)` at header level |

## Dates

- `soh.orderdate` — the date the order was placed. This is the column
  you almost always want for time-series questions.
- `soh.duedate` — when the customer expected delivery.
- `soh.shipdate` — when the order actually shipped. NULL until shipped.

For monthly/quarterly/yearly breakdowns, group by
`date_trunc('month', soh.orderdate)` (or `'quarter'`, `'year'`).

## Order status

`soh.status` is a tinyint with these values:

| Code | Meaning    |
|------|------------|
| 1    | In process |
| 2    | Approved   |
| 3    | Backordered|
| 4    | Rejected   |
| 5    | Shipped    |
| 6    | Cancelled  |

For "completed sales", filter on `status = 5`. For "all historical
orders including cancellations", use any status. The demo dataset is
largely `status = 5`, so omitting the filter is also fine when the
user just asks for totals.

## Territories and geography

Every order is tagged with a `territoryid` that links to
`sales.salesterritory`. The territory has both a `name` (e.g.
"Northwest", "France") and a `countryregioncode` + `group` (e.g.
"North America", "Europe", "Pacific"). Prefer the **group** for
high-level regional roll-ups and the **name** for country-like
granularity.

## Salespeople (reseller channel only)

For B2B questions about salespeople or sales quotas, join through
`sales.salesperson` → `humanresources.employee` →
`person.person`. `soh.salespersonid` is NULL for online orders, so
any salesperson-focused query should either use an `INNER JOIN` on
`salespersonid` or filter with `soh.onlineorderflag = false`.

## Customers

Exactly one of `sales.customer.personid` or `sales.customer.storeid`
is populated per row:

- **Individual customer** (B2C): `personid` set, `storeid` NULL — join
  to `person.person` for the customer name.
- **Store customer** (B2B): `storeid` set, `personid` NULL — join to
  `sales.store` for the store name.

When both are possible and you want "the customer name", use
`COALESCE(person.firstname || ' ' || person.lastname, store.name)`.
