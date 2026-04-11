# Product Hierarchy

AdventureWorks organizes products in a four-level hierarchy:

```
productcategory            (Bikes, Components, Clothing, Accessories)
    └── productsubcategory (Mountain Bikes, Road Bikes, Helmets, …)
            └── productmodel  (Mountain-100, Road-150, Sport-100, …)
                    └── product   (a specific size/colour variant)
```

## Joining the hierarchy

```sql
production.product p
  LEFT JOIN production.productsubcategory psc
    ON psc.productsubcategoryid = p.productsubcategoryid
  LEFT JOIN production.productcategory pc
    ON pc.productcategoryid = psc.productcategoryid
  LEFT JOIN production.productmodel pm
    ON pm.productmodelid = p.productmodelid
```

All four joins are `LEFT JOIN` because:

- `productsubcategoryid` is nullable on `product` (raw components and
  sub-assemblies have no subcategory — usually filter them out for
  sales questions).
- `productmodelid` is nullable on `product` (accessories like "Water
  Bottle - 30 oz." may or may not have a model).

## Category roll-ups

For a revenue-by-category bar chart, group on
`productcategory.name`. For a finer-grained drilldown ("which road
bike models sell best?"), group on `productsubcategory.name` and
filter the category to "Bikes".

## Model vs. product

A `productmodel` is the conceptual product (e.g. "Mountain-200") and
a `product` is a SKU variant (e.g. "Mountain-200 Silver, 38"). Most
marketing-level questions ("top-selling bike models", "catalog
coverage") want the model. Inventory or specific-SKU questions want
the product row.

## List price vs. standard cost

- `product.listprice` is the current catalog MSRP.
- `product.standardcost` is the COGS for accounting.
- `salesorderdetail.unitprice` is the price that was actually charged
  on the order — use this for historical revenue, not `listprice`,
  because list prices change over time and the OLTP schema does not
  retain the historical list price per order.

## Sales reasons

`sales.salesorderheadersalesreason` is a junction table tying an order
to zero or more rows in `sales.salesreason` (e.g. "Price", "On
Promotion", "Quality", "Magazine Advertisement"). Use this for
"why are customers buying?" questions. Note: one order can have
multiple reasons, so `count(distinct soh.salesorderid)` is the right
way to count orders here.
