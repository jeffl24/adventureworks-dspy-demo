# Adventure Works Cycles — Company Overview

Adventure Works Cycles is a fictional multinational bicycle manufacturer
used as the sample dataset for Microsoft's AdventureWorks databases. The
company designs, manufactures, and sells metal and composite bicycles
and accessories across North American, European, and Pacific markets.

This demo uses the **AdventureWorks OLTP** schema (the order-processing
system — not the data-warehouse `AdventureWorksDW` variant). All examples
in this knowledge base assume the OLTP tables under the `sales`,
`production`, `person`, and `humanresources` PostgreSQL schemas.

## Business at a glance

- **Headquarters**: Bothell, Washington, USA.
- **Fiscal year**: July 1 through June 30 (so fiscal year 2014 runs
  2013-07-01 through 2014-06-30).
- **Data coverage in this demo**: sales orders span **2011-05-31 through
  2014-06-30**. Any question phrased without an explicit year should be
  interpreted against this window — the dataset does not contain
  anything after June 2014.
- **Reporting currency**: US dollars. The OLTP schema does store per-
  order `currencyrate`, but unless a question explicitly asks for a
  non-USD breakdown, prefer raw USD values.

## Product lines

Adventure Works sells four top-level product categories:

1. **Bikes** — the company's flagship line. Subcategories include
   *Mountain Bikes*, *Road Bikes*, and *Touring Bikes*. Bikes are the
   largest revenue contributor by far.
2. **Components** — frames, handlebars, brakes, cranksets, derailleurs,
   pedals, saddles, seats, wheels. Mostly sold through the reseller
   channel for repair shops.
3. **Clothing** — jerseys, shorts, gloves, caps, socks, tights, vests.
4. **Accessories** — bike racks, bottles and cages, cleaners, fenders,
   helmets, hydration packs, lights, locks, pumps, tires and tubes.

Every product rolls up through this hierarchy:
`productcategory → productsubcategory → productmodel → product`.
Products without a subcategory (`productsubcategoryid IS NULL`) are
typically raw components or sub-assemblies — ignore them for
sales-facing questions.

## Sales channels

Adventure Works uses two distinct channels:

- **Online / B2C** — `sales.salesorderheader.onlineorderflag = true`.
  Individual customers (`sales.customer.personid IS NOT NULL`). These
  orders have `salespersonid IS NULL`.
- **Reseller / B2B** — `onlineorderflag = false`. Sold through stores
  (`sales.customer.storeid IS NOT NULL`) with an assigned salesperson
  (`soh.salespersonid IS NOT NULL`).

When a question mentions "online sales", "web orders", or "direct
customers", filter on `onlineorderflag = true`. When it mentions
"resellers", "B2B", "stores", or "dealer network", filter on
`onlineorderflag = false`.
