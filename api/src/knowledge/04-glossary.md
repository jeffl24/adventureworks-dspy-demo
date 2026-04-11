# Glossary

Plain-English definitions for the most common AdventureWorks terms and
abbreviations the SQL agent may encounter in user questions.

## Product

| Term | Meaning |
|------|---------|
| **SKU** | Stock Keeping Unit — a specific product variant. Maps to one row in `production.product`. |
| **Model** | The marketing-level product (Mountain-200, Road-550-W). Maps to `production.productmodel`. |
| **List price / MSRP** | Manufacturer's suggested retail price. `production.product.listprice`. Changes over time; **not** suitable for historical revenue. |
| **Standard cost** | Accounting COGS per unit. `production.product.standardcost`. |
| **Product line** | The four top-level categories: Bikes, Components, Clothing, Accessories. |

## Sales

| Term | Meaning |
|------|---------|
| **Order** | A single `sales.salesorderheader` row. Identified by `salesorderid`. |
| **Line item** | A single `sales.salesorderdetail` row within an order. Identified by `salesorderdetailid`. |
| **Line total** | `unitprice * (1 - unitpricediscount) * orderqty`. Stored as `linetotal`. This is the preferred revenue measure. |
| **Subtotal** | Header-level sum of all line totals before tax and freight. `salesorderheader.subtotal`. |
| **Total due** | `subtotal + taxamt + freight`. `salesorderheader.totaldue`. |
| **AOV** | Average Order Value. `sum(subtotal) / count(distinct salesorderid)` at header level. |
| **Online order** | `onlineorderflag = true`. B2C, no assigned salesperson. |
| **Reseller order** | `onlineorderflag = false`. B2B through the dealer network, has a salesperson. |

## Customer

| Term | Meaning |
|------|---------|
| **Customer** | A row in `sales.customer`. Exactly one of `personid` or `storeid` is set per row. |
| **Individual customer** | `customer.personid IS NOT NULL`. Name comes from `person.person`. |
| **Store customer** | `customer.storeid IS NOT NULL`. Name comes from `sales.store`. |
| **Customer type** | "Individual" if `personid` set, "Store" if `storeid` set. |

## Geography

| Term | Meaning |
|------|---------|
| **Territory** | A row in `sales.salesterritory`. Scoped by country or US sub-region. |
| **Territory group** | The parent bucket: "North America", "Europe", "Pacific". Use for top-level regional charts. |
| **Ship-to address** | `salesorderheader.shiptoaddressid` → `person.address`. |
| **Country / region code** | ISO-ish two-letter code on `person.countryregion`. |

## Time

| Term | Meaning |
|------|---------|
| **Fiscal year** | July 1 – June 30. FY2014 = 2013-07-01 through 2014-06-30. |
| **Calendar year** | January 1 – December 31. Use this unless the user explicitly says "fiscal". |
| **Order date** | `salesorderheader.orderdate`. Almost always the right column for time-series. |
| **Ship date** | `salesorderheader.shipdate`. NULL until the order ships. |

## Data window

The demo AdventureWorks instance contains orders from
**2011-05-31 through 2014-06-30**. Anything outside that range returns
zero rows — when a user asks about "last month" or "this year", interpret
it relative to the latest `orderdate` in the data, not today's wall-clock
date.
