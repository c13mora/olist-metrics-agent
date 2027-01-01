# Official metric definitions

## Rules that apply to every metric

1. **One time axis: the order's purchase date.** "Monthly", "in 2017",
   "last quarter" always mean *by the date the order was placed*, for every
   metric, including reviews and deliveries. A question about delivery or
   review dates is out of scope for the metrics, and the agent should say so.
   Grains: day, week, month, quarter, year.
2. **No hidden period filter.** Metrics cover all the data, 4 Sep 2016 –
   17 Oct 2018. The edges are sparse (329 orders in all of 2016, 20 after
   August 2018), which is stated as a caveat, not filtered out.
   Project 1's dashboard used Jan 2017 – Aug 2018; the reconciliation below
   applies that window explicitly.
3. **A person is `customer_unique_id`,** never Olist's per-order
   `customer_id`.
4. **Money is in Brazilian reais (R$),** as in the source.
5. **Orders by product category or seller means "orders containing".** An
   order can hold items from several categories and sellers (9,803 orders
   have more than one item, 1,278 more than one seller). So order-level
   metrics (Orders, Cancellation rate, On-time delivery rate) are not split
   by them: MetricFlow only joins many-to-one and doesn't offer those
   dimensions. The question "how many orders included category X?" is
   answered by **Orders containing items**, which counts orders with at
   least one matching item. Those counts overlap: across all categories they
   add up to 99,470, against 98,666 orders with items, so they must never be
   summed. Item-level metrics (GMV, freight % of GMV, AOV, Orders containing
   items) can be split by category and seller.

## Dimensions

| Dimension | Source | Available for |
|---|---|---|
| Order date (`metric_time`) | `purchase_date` | every metric |
| Customer state | `fct_deliveries.customer_state` (the state the order shipped to) | every metric |
| Product category | `dim_products.product_category_name_english` | item-level metrics |
| Seller | `fct_order_items.seller_id` | item-level metrics |

## Metrics

| Metric | Definition | Level | Source |
|---|---|---|---|
| **GMV** | Sum of item prices, excluding freight, for orders in **any status**, canceled included | item | `fct_order_items.price` |
| **Orders** | Orders placed, in any status, including the 775 with no items | order | `fct_deliveries` |
| **AOV** (average order value) | GMV ÷ orders with at least one item | item | `fct_order_items` |
| **Orders containing items** | Orders with at least one item matching the filters and split; per category or seller they overlap (rule 5) | item | `fct_order_items.order_id` |
| **On-time delivery rate** | Orders delivered on or before the promised date ÷ delivered orders. Undelivered orders are left out, not counted as late | order | `fct_deliveries.delivery_status` |
| **Average review score** | Mean `review_score` (1–5) over all reviews, including reviews of canceled orders | review | `fct_reviews` |
| **Repeat-customer rate** | Share of customers, grouped by the date of their first order, who ordered again **on a later day**, at any time in the data | customer | `fct_deliveries` |
| **Freight % of GMV** | Sum of freight ÷ GMV, over the same items | item | `fct_order_items.freight_value` |
| **Cancellation rate** | Orders that ended `canceled` or `unavailable` ÷ all orders | order | `fct_deliveries.order_status` |

## Ambiguous cases and how they are resolved

| Question | Rule | Why |
|---|---|---|
| Is "revenue" GMV? | Yes: "revenue", "sales" and "GMV" all mean GMV. Payments are a different number and not a metric here | Olist's data has no net revenue (no commissions or costs); project 1 used the same name |
| Does GMV include freight? | No | Freight is passed to carriers; it also keeps "freight % of GMV" meaningful |
| Does GMV include canceled orders? | Yes, gross GMV: everything ordered | Matches project 1's published figure; "gross" is the usual meaning of GMV |
| Which date makes an order "monthly"? | The purchase date (rule 1) | One axis for every metric, so they can be compared side by side |
| Is a second order on the same day a repeat? | No: only an order on a later day | 30% of second orders are same-day split baskets (project 1, decision record 006) |
| Repeat "ever" or within a window? | Ever, at any time in the data | Matches project 1's headline. Caveat: recent cohorts had less time to come back, so their rate is understated |
| Late or undelivered? | Undelivered orders are excluded from the on-time rate | An order still in transit is not yet late |
| "How many orders included category X?" | Orders containing items, filtered to X | It has a single answer; only summing across categories is wrong (rule 5) |
| Orders with no items? | Counted in Orders and Cancellation rate; not in AOV's denominator | They were placed, but have no value |
