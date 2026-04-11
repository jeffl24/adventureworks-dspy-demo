# AdventureWorks — Canonical Join Paths (Sales-Focused Subset)

This document captures the **preferred join paths** the SQL agent should use
when answering sales analytics questions over the AdventureWorks OLTP schema.
It is consumed by `config/sql-agent-config.json` and surfaced in the SQL
agent's schema context prompt.

All identifiers below are **lowercase** — PostgreSQL folds unquoted
CamelCase from the original `install.sql` to lowercase at create time, so
`Sales.SalesOrderHeader` becomes `sales.salesorderheader` in the live DB.

---

## 1. Order-line spine

The central fact relationship for virtually every sales question:

```
sales.salesorderheader  (soh)           -- one row per order
  │  soh.salesorderid  =  sod.salesorderid
  ▼
sales.salesorderdetail  (sod)           -- one row per line item
  │  sod.productid     =  p.productid
  ▼
production.product      (p)             -- product master
  │  p.productsubcategoryid = psc.productsubcategoryid
  ▼
production.productsubcategory (psc)
  │  psc.productcategoryid  = pc.productcategoryid
  ▼
production.productcategory    (pc)
```

**Key columns per hop**

| Table                         | Grain                    | Money columns                                           | Date columns                           |
| ----------------------------- | ------------------------ | ------------------------------------------------------- | -------------------------------------- |
| `sales.salesorderheader`      | one per order            | `subtotal`, `taxamt`, `freight`, `totaldue`             | `orderdate`, `shipdate`, `duedate`     |
| `sales.salesorderdetail`      | one per line item        | `unitprice`, `unitpricediscount`, `orderqty` (no `linetotal` — compute inline) | (carries `modifieddate` only)          |
| `production.product`          | one per SKU              | `listprice`, `standardcost`                             | `sellstartdate`, `sellenddate`         |
| `production.productsubcategory` | one per subcategory      | —                                                       | —                                      |
| `production.productcategory`  | one per top-level cat    | —                                                       | —                                      |

> **Preferred monetary measure**: compute line totals inline as
> `sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount)`. The
> Microsoft original exposes this as a computed `linetotal` column, but
> the lorint postgres port dropped it — the column does **not** exist.
> Fall back to `soh.subtotal` for order-level totals or `soh.totaldue`
> when tax/freight should be included.

---

## 2. Territory / geography path

```
sales.salesorderheader
  │  soh.territoryid = st.territoryid
  ▼
sales.salesterritory  (st)
     st.name         -- e.g. "Northwest", "Southeast", "France"
     st.countryregioncode
     st.group        -- "North America", "Europe", "Pacific"
```

For ship-to address geography (when the question is about
where orders were *delivered*):

```
sales.salesorderheader
  │  soh.shiptoaddressid = a.addressid
  ▼
person.address             (a)
  │  a.stateprovinceid    = sp.stateprovinceid
  ▼
person.stateprovince       (sp)
  │  sp.countryregioncode = cr.countryregioncode
  ▼
person.countryregion       (cr)
```

---

## 3. Customer path

`sales.customer` is the join hub. Customers are either **individual** people
OR **stores**, never both — exactly one of `personid` and `storeid` is set.

```
sales.salesorderheader
  │  soh.customerid = c.customerid
  ▼
sales.customer  (c)
  │
  ├─ c.personid = pe.businessentityid       → person.person          (individual buyers)
  │
  └─ c.storeid  = s.businessentityid        → sales.store            (reseller stores)
```

For a unified "customer display name" use:
`COALESCE(s.name, pe.firstname || ' ' || pe.lastname)`.

---

## 4. Salesperson path

```
sales.salesorderheader
  │  soh.salespersonid = sp.businessentityid
  ▼
sales.salesperson        (sp)
  │  sp.businessentityid = e.businessentityid
  ▼
humanresources.employee  (e)
  │  e.businessentityid  = pe.businessentityid
  ▼
person.person            (pe)           -- firstname, lastname
```

> Sales to **individuals** (B2C) typically have `salespersonid IS NULL`
> because they come through the online store. Sales to **resellers** (B2B)
> will have a salesperson assigned.

---

## 5. Sales-reason attribution

Many questions ask "why customers bought" — this is captured via an m:n table:

```
sales.salesorderheader
  │  soh.salesorderid      = sor.salesorderid
  ▼
sales.salesorderheadersalesreason (sor)
  │  sor.salesreasonid     = r.salesreasonid
  ▼
sales.salesreason          (r)
     r.name        -- e.g. "Manufacturer", "Price", "On Promotion"
     r.reasontype
```

---

## 6. Canonical time bucketing

The lorint postgres port of AdventureWorks shifts order dates forward to
install time, so the exact window depends on when the postgres image was
built (roughly the last three calendar years). Anchor "last year" /
"most recent" off `max(soh.orderdate)` rather than hardcoding a year.
Prefer `soh.orderdate` over `soh.duedate` or `soh.shipdate` for revenue
timing.

Common bucketings:

```sql
-- by calendar month
date_trunc('month', soh.orderdate) AS order_month

-- by calendar quarter
date_trunc('quarter', soh.orderdate) AS order_quarter

-- by calendar year
extract(year from soh.orderdate) AS order_year
```

There is no fiscal-calendar table in AdventureWorks — if a user asks about
"fiscal year", assume calendar year unless they specify otherwise.

---

## 7. Typical query patterns

### Monthly sales total

```sql
SELECT date_trunc('month', soh.orderdate) AS order_month,
       SUM(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount)) AS revenue
FROM sales.salesorderheader soh
JOIN sales.salesorderdetail sod ON sod.salesorderid = soh.salesorderid
GROUP BY 1
ORDER BY 1;
```

### Sales by territory × month (for stacked-bar charts)

```sql
SELECT date_trunc('month', soh.orderdate) AS order_month,
       st.name                            AS territory,
       SUM(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount)) AS revenue
FROM sales.salesorderheader soh
JOIN sales.salesorderdetail sod ON sod.salesorderid = soh.salesorderid
JOIN sales.salesterritory   st  ON st.territoryid  = soh.territoryid
GROUP BY 1, 2
ORDER BY 1, 2;
```

### Top 10 products by revenue

```sql
SELECT p.name             AS product,
       pc.name            AS category,
       SUM(sod.orderqty * sod.unitprice * (1 - sod.unitpricediscount)) AS revenue
FROM sales.salesorderdetail sod
JOIN production.product              p   ON p.productid             = sod.productid
LEFT JOIN production.productsubcategory psc ON psc.productsubcategoryid = p.productsubcategoryid
LEFT JOIN production.productcategory    pc  ON pc.productcategoryid    = psc.productcategoryid
GROUP BY 1, 2
ORDER BY revenue DESC
LIMIT 10;
```

### Top customers

```sql
SELECT COALESCE(s.name, pe.firstname || ' ' || pe.lastname) AS customer,
       COUNT(DISTINCT soh.salesorderid)                     AS orders,
       SUM(soh.totaldue)                                    AS total_spent
FROM sales.salesorderheader soh
JOIN sales.customer       c  ON c.customerid       = soh.customerid
LEFT JOIN sales.store     s  ON s.businessentityid = c.storeid
LEFT JOIN person.person   pe ON pe.businessentityid = c.personid
GROUP BY 1
ORDER BY total_spent DESC
LIMIT 10;
```

---

## 8. Tables the SQL agent should **not** see

To keep the schema context prompt small and focused, the sub-schema surfaces
only the sales-relevant subset. The following are excluded via
`tableFiltering.excludePatterns` in `config/sql-agent-config.json`:

- `humanresources.*` except `humanresources.employee` (needed for the
  salesperson path)
- `purchasing.*` (upstream supplier data — not used by demo prompts)
- `production.*` except `product`, `productcategory`, `productsubcategory`,
  `productmodel`, and `productlistpricehistory`
- All `dbo.*` legacy tables
- Audit / log tables
