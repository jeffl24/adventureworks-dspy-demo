# Adventure Works Cycles — Business Domain Knowledge

Adventure Works Cycles is a **fictional multinational bicycle manufacturer**
used by Microsoft as the sample dataset for AdventureWorks. This document
describes the business in enough depth for the SQL agent to interpret
natural-language questions about sales data.

> **Dataset coverage:** the lorint/AdventureWorks-for-Postgres port rolls
> every date in `install.sql` **forward to install time** — concretely, the
> original 2011-05-31 → 2014-06-30 window is shifted so the latest order
> lands near today's wall clock. As a result, the exact year range depends
> on when the postgres image was built. **Do not hardcode years in
> queries.** For "this year" / "last year" / "recent", compute bounds from
> `max(soh.orderdate)` instead of assuming a specific calendar year. If the
> user names a year, verify it exists with a quick `SELECT
> EXTRACT(YEAR FROM orderdate), count(*) FROM sales.salesorderheader GROUP
> BY 1` before running the real query.

---

## 1. The company

Adventure Works Cycles is headquartered in Bothell, Washington (USA) and
sells bicycles and cycling accessories worldwide. Revenue comes from two
distinct sales channels:

- **Internet / online (B2C)** — individual consumers who order directly
  through the Adventure Works website. These orders are attributed to a
  `person.person` record, carry **no salesperson** (`soh.salespersonid IS NULL`),
  and tend to be smaller (one or two line items).
- **Reseller stores (B2B)** — bicycle retailers who stock Adventure Works
  products. These orders are attributed to a `sales.store` record, **always**
  have a `salespersonid`, and tend to be much larger (multi-line bulk orders
  at reseller pricing).

The split between channels is the single most important segmentation for
most sales questions. If a user asks about "customers" without
qualification, they usually mean "both channels together".

---

## 2. Product hierarchy

Every SKU in `production.product` rolls up through two levels of
categorization:

```
production.productcategory
├── Bikes
│   ├── Mountain Bikes
│   ├── Road Bikes
│   └── Touring Bikes
├── Components
│   ├── Handlebars
│   ├── Bottom Brackets
│   ├── Brakes
│   ├── Chains
│   ├── Cranksets
│   ├── Derailleurs
│   ├── Forks
│   ├── Headsets
│   ├── Mountain Frames
│   ├── Pedals
│   ├── Road Frames
│   ├── Saddles
│   ├── Touring Frames
│   └── Wheels
├── Clothing
│   ├── Bib-Shorts
│   ├── Caps
│   ├── Gloves
│   ├── Jerseys
│   ├── Shorts
│   ├── Socks
│   ├── Tights
│   └── Vests
└── Accessories
    ├── Bike Racks
    ├── Bike Stands
    ├── Bottles and Cages
    ├── Cleaners
    ├── Fenders
    ├── Helmets
    ├── Hydration Packs
    ├── Lights
    ├── Locks
    ├── Panniers
    ├── Pumps
    ├── Tires and Tubes
```

**Revenue is heavily concentrated in Bikes** — Mountain Bikes and Road
Bikes together account for the majority of top-line revenue across all
years, even though unit volumes in Accessories and Clothing are higher.
When a user asks for "top products by revenue" they almost always want
the big-ticket bike SKUs at the top.

Products have `sellstartdate` / `sellenddate` columns — some SKUs are
discontinued mid-dataset. For "current products" questions, prefer
`sellenddate IS NULL`.

---

## 3. Geographic structure

Sales are attributed to a **territory** (`sales.salesterritory`) — a
marketing/sales region, not a shipping destination. There are exactly
**10 territories** grouped into **3 groups**:

| Group          | Territories                                                           |
| -------------- | --------------------------------------------------------------------- |
| North America  | Northwest, Northeast, Central, Southwest, Southeast, Canada           |
| Europe         | France, Germany, United Kingdom                                       |
| Pacific        | Australia                                                             |

North America is by far the largest group by revenue; Australia is a
single-country group that punches above its weight per-capita.

For **ship-to geography** (where the package actually went), join through
`soh.shiptoaddressid → person.address → person.stateprovince → person.countryregion`.
Territory and ship-to country usually agree but not always — e.g. a
Canadian customer buying through the US Northwest territory.

---

## 4. Customers

`sales.customer` is the canonical customer table. Each row has either a
`personid` (individual) **or** a `storeid` (reseller) populated, never
both. Headline stats:

- ~18,500 individual customers
- ~700 reseller stores

For a unified display name use
`COALESCE(store.name, person.firstname || ' ' || person.lastname)`.

Resellers tend to reorder repeatedly throughout the dataset window, so
"top customers by total spend" queries are almost always dominated by
reseller stores.

---

## 5. Salespeople

Assigned **only to reseller (B2B) orders**. `sales.salesperson` links
`businessentityid → humanresources.employee → person.person` to give you
the human name. There are ~17 active salespeople across the dataset.
Their `commissionpct` column drives commission calculation; `bonus`,
`salesytd`, and `saleslastyear` are denormalized roll-ups.

If a user asks "top salespeople", rank by attributed revenue
(`sum(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount))` joined
through the salesperson path), not by the denormalized `salesytd` column.

---

## 6. Sales reasons

Why did customers buy? AdventureWorks captures this via a many-to-many
bridge `sales.salesorderheadersalesreason` linking orders to one or more
`sales.salesreason` records. Reason values are:

- **Marketing-driven**: On Promotion, Magazine Advertisement, Television Advertisement, Sponsorship, Demo Event
- **Product-driven**: Manufacturer, Quality, Review
- **Price-driven**: Price
- **Other**

This table is only populated for **online (B2C) orders** — reseller orders
do not carry sales reasons. Keep that in mind when a user asks something
like "what drove our sales last year"; scope to the online channel.

---

## 7. Fiscal conventions

There is **no fiscal calendar table** in AdventureWorks. Unless the user
explicitly says otherwise, treat "fiscal year" as **calendar year** based
on `soh.orderdate`. If you need to bucket time:

- Monthly: `date_trunc('month', soh.orderdate)`
- Quarterly: `date_trunc('quarter', soh.orderdate)`
- Yearly: `extract(year from soh.orderdate)`

---

## 8. Money columns — which to use

> **⚠️ `sod.linetotal` does not exist.** The Microsoft SQL Server original
> defines `LineTotal` as a computed column, but the lorint postgres port
> did **not** carry it over — `\d sales.salesorderdetail` confirms the
> column is absent. Compute it inline with
> `sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount)`.

| Question shape                                           | Preferred expression                    |
| -------------------------------------------------------- | --------------------------------------- |
| "Revenue" / "sales" (line-level, respects discounts)     | `sum(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount))` |
| Order-level subtotal (pre-tax, pre-freight)              | `sum(soh.subtotal)`                     |
| Total collected from customer (incl. tax + freight)      | `sum(soh.totaldue)`                     |
| Average order value                                      | `avg(soh.totaldue)` or `avg(soh.subtotal)` |
| Discount impact                                          | `sum(sod.unitprice * sod.unitpricediscount * sod.orderqty)` |
| Gross margin (approx)                                    | `sum(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount) - p.standardcost * sod.orderqty)` |

Default to the discounted line-total expression above unless the question
explicitly asks for something else — it's the most faithful measure of
"revenue" in this dataset because it accounts for line-level discounts.

---

## 9. Gotchas

- **Identifiers are lowercase** — PostgreSQL folded the CamelCase from
  install.sql, so write `sales.salesorderheader`, never
  `Sales.SalesOrderHeader`.
- **B2C orders have no salesperson** — joining through the salesperson
  path with an inner JOIN will silently drop all online orders.
- **`soh.onlineorderflag`** distinguishes online (true) from reseller
  (false) orders at a glance — simpler than checking salespersonid.
- **`soh.subtotal` ≈ the line-level sum** per order but not always
  exact — rounding differences exist. Prefer the explicit
  `sum(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount))`
  expression for aggregate revenue questions.
- **Currency rate** (`sales.currencyrate`) exists but almost every order
  is in USD; safe to ignore unless a user asks about currency explicitly.
