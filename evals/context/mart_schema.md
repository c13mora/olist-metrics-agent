# Olist marts: schema

DuckDB database, schema `main_marts`. Reference tables as
`main_marts.<table>`. Money is in Brazilian reais (R$).

## main_marts.fct_order_items

One row per order item, the finest grain for sales. Order attributes (person, status, purchase date) repeat on each of the order's items, so count orders with `count(distinct order_id)`. Orders without items are not here; see `fct_deliveries` for every order. See decision record 003.

| column | type | description |
|---|---|---|
| order_item_key | VARCHAR | Surrogate key of the item, built from `order_id` and `item_sequence`. |
| order_id | VARCHAR | Unique identifier of an order. |
| item_sequence | INTEGER | Sequential number of an item within an order (1, 2, 3...). An order with two units of the same product has two rows. |
| customer_unique_id | VARCHAR | Identifier of the person behind a `customer_id`. Stable across orders, so it is the key for repeat-purchase and cohort analysis. |
| product_id | VARCHAR | Unique identifier of a product. |
| seller_id | VARCHAR | Unique identifier of a seller on the Olist marketplace. |
| order_status | VARCHAR | Order status as of the simulated date: `created`, `approved`, `invoiced`, `processing`, `shipped`, `delivered`, `canceled` or `unavailable`. The replay rebuilds it from the milestone timestamps; see decision record 001. |
| purchase_date | DATE | Date the order was placed. Joins to `dim_date`. |
| purchased_at | TIMESTAMP | When the customer placed the order. |
| shipping_limit_at | TIMESTAMP | Deadline for the seller to hand the item to the carrier. |
| price | DECIMAL(28,6) | Item price in Brazilian reais (BRL), excluding freight. |
| freight_value | DECIMAL(28,6) | Freight charged for the item in BRL. When an order has several items, the freight is split between them. |
| total_item_value | DECIMAL(29,6) | Price plus freight for the item, in BRL. |
| _loaded_at | TIMESTAMP | The later of the item's and its order's load time (UTC). Moves forward whenever the order is reloaded, e.g. on a status change, so incremental runs use it to find new and changed items. |

## main_marts.fct_deliveries

One row per order, covering every order, delivered or not. Carrier and delivery dates only exist per order, and keeping undelivered orders gives on-time and cancellation rates the right denominator. See decision record 003.

| column | type | description |
|---|---|---|
| order_id | VARCHAR | Unique identifier of an order. |
| customer_unique_id | VARCHAR | Identifier of the person behind a `customer_id`. Stable across orders, so it is the key for repeat-purchase and cohort analysis. |
| customer_zip_code_prefix | VARCHAR | First five digits of a Brazilian postal code (CEP), kept as text to preserve leading zeros (e.g. `01037`). Where this order was delivered, which can differ from the person's current location in `dim_customers`. |
| customer_state | VARCHAR | Two-letter Brazilian state code (UF), e.g. `SP`, `RJ`. Where this order was delivered. |
| order_status | VARCHAR | Order status as of the simulated date: `created`, `approved`, `invoiced`, `processing`, `shipped`, `delivered`, `canceled` or `unavailable`. The replay rebuilds it from the milestone timestamps; see decision record 001. |
| purchase_date | DATE | Date the order was placed. Joins to `dim_date`. |
| purchased_at | TIMESTAMP | When the customer placed the order. |
| approved_at | TIMESTAMP | When the payment was approved. Null until approval happens. |
| shipped_at | TIMESTAMP | When the seller handed the order to the logistics carrier. Null until then. Sometimes earlier than the approval or even the purchase (a source data issue). |
| delivered_at | TIMESTAMP | When the order was delivered to the customer. Null until then. |
| estimated_delivery_date | DATE | Delivery date promised to the customer at checkout (date only). Joins to `dim_date`. |
| delivery_date | DATE | Date the order was delivered. Null until then. Joins to `dim_date`. |
| item_count | BIGINT | Number of items in the order. Zero for the orders without items. |
| seller_count | BIGINT | Number of distinct sellers in the order. |
| total_freight_value | DECIMAL(38,6) | Freight for the whole order in BRL. Null for orders without items. |
| days_to_carrier | BIGINT | Calendar days from purchase to carrier pickup. Null until pickup. |
| days_in_transit | BIGINT | Calendar days from carrier pickup to delivery. Null until delivery. |
| days_to_deliver | BIGINT | Calendar days from purchase to delivery. Null until delivery. |
| days_late_vs_estimate | BIGINT | Calendar days between the promised and the actual delivery date. Positive when late, negative when early, null until delivery. |
| delivery_status | VARCHAR | `on_time` (delivered on or before the promised date), `late`, or `not_delivered`. Based on the delivery date rather than the order status, because 6 canceled orders were still delivered. |
| has_timestamp_anomaly | BOOLEAN | True when the source timestamps are out of order: carrier pickup before approval or purchase, or delivery before pickup. Such orders are kept but can be excluded from SLA analysis. |

## main_marts.fct_payments

One row per payment. Kept separate from order items, because joining the two would multiply rows for orders with several of both. The one order without payments is not here. See decision record 003.

| column | type | description |
|---|---|---|
| payment_key | VARCHAR | Surrogate key of the payment, built from `order_id` and `payment_sequence`. |
| order_id | VARCHAR | Unique identifier of an order. |
| payment_sequence | INTEGER | Sequence number of a payment within an order. 2,961 orders are paid in more than one payment, e.g. a credit card plus vouchers. |
| customer_unique_id | VARCHAR | Identifier of the person behind a `customer_id`. Stable across orders, so it is the key for repeat-purchase and cohort analysis. |
| order_status | VARCHAR | Order status as of the simulated date: `created`, `approved`, `invoiced`, `processing`, `shipped`, `delivered`, `canceled` or `unavailable`. The replay rebuilds it from the milestone timestamps; see decision record 001. |
| purchase_date | DATE | Date the order was placed. Joins to `dim_date`. |
| payment_type | VARCHAR | Payment method: `credit_card`, `boleto` (Brazilian bank slip), `voucher`, `debit_card` or `not_defined`. |
| payment_installments | INTEGER | Number of installments the customer chose (0 to 24). |
| payment_value | DECIMAL(28,6) | Amount of this payment in BRL. |

## main_marts.fct_reviews

One row per customer review (the satisfaction survey sent after an order). The key is (`review_id`, `order_id`), because 789 review ids appear on more than one order; an order can have up to three reviews. Join to `fct_deliveries` on `order_id` to relate scores to delivery times. The Portuguese comment text stays in staging; `has_comment` says whether there was one.

| column | type | description |
|---|---|---|
| review_key | VARCHAR | Surrogate key of the review, built from `review_id` and `order_id`. |
| review_id | VARCHAR | Identifier of a review survey. Not unique on its own: 789 review ids are attached to more than one order, so the key is (`review_id`, `order_id`). |
| order_id | VARCHAR | Unique identifier of an order. |
| customer_unique_id | VARCHAR | Identifier of the person behind a `customer_id`. Stable across orders, so it is the key for repeat-purchase and cohort analysis. |
| purchase_date | DATE | Date the reviewed order was placed. Joins to `dim_date`. |
| review_score | INTEGER | Customer satisfaction score from 1 (worst) to 5 (best). |
| review_created_at | TIMESTAMP | When the satisfaction survey was sent to the customer. |
| review_answered_at | TIMESTAMP | When the customer answered the survey. |
| has_comment | BOOLEAN | True when the review has a comment title or message. |
| review_date | DATE | Date the survey was sent. Joins to `dim_date`. |

## main_marts.dim_customers

One row per person (`customer_unique_id`), not per order. Location comes from the person's most recent order as of the simulated date; the location of each specific order is in `fct_deliveries`. See decision record 003.

| column | type | description |
|---|---|---|
| customer_unique_id | VARCHAR | Identifier of the person behind a `customer_id`. Stable across orders, so it is the key for repeat-purchase and cohort analysis. |
| customer_zip_code_prefix | VARCHAR | First five digits of a Brazilian postal code (CEP), kept as text to preserve leading zeros (e.g. `01037`). From the most recent order. |
| customer_city | VARCHAR | City name, lowercase and mostly without accents, as entered in the source. From the most recent order. |
| customer_state | VARCHAR | Two-letter Brazilian state code (UF), e.g. `SP`, `RJ`. From the most recent order. |
| customer_latitude | DOUBLE | Latitude of the zip code prefix. Null when the source has no geolocation for it. |
| customer_longitude | DOUBLE | Longitude of the zip code prefix. Null when the source has no geolocation for it. |
| first_purchased_at | TIMESTAMP | When the person placed their first order. Defines their cohort. |
| last_purchased_at | TIMESTAMP | When the person placed their most recent order. |
| order_count | BIGINT | Number of orders the person placed, in any status, as of the simulated date. |

## main_marts.dim_products

Product catalog, one row per product, with the category name in Portuguese and English. Translations come from Olist's table plus a seed for the two categories it lacks; products without a category are 'unknown' in English.

| column | type | description |
|---|---|---|
| product_id | VARCHAR | Unique identifier of a product. |
| product_category_name | VARCHAR | Product category in Portuguese. Null for 610 products. Translate with `product_category_name_translation`, which lacks two categories (`pc_gamer`, `portateis_cozinha_e_preparadores_de_alimentos`). |
| product_category_name_english | VARCHAR | Product category in English. 'unknown' for the 610 products without a category. Never null: a category missing from both translation sources fails the not_null test. |
| product_name_length | INTEGER | Number of characters in the product name. |
| product_description_length | INTEGER | Number of characters in the product description. |
| product_photos_qty | INTEGER | Number of photos published for the product. |
| product_weight_g | INTEGER | Product weight in grams. |
| product_length_cm | INTEGER | Product length in centimeters. |
| product_height_cm | INTEGER | Product height in centimeters. |
| product_width_cm | INTEGER | Product width in centimeters. |

## main_marts.dim_sellers

Sellers on the marketplace, one row per seller, with coordinates of their zip code prefix.

| column | type | description |
|---|---|---|
| seller_id | VARCHAR | Unique identifier of a seller on the Olist marketplace. |
| seller_zip_code_prefix | VARCHAR | First five digits of a Brazilian postal code (CEP), kept as text to preserve leading zeros (e.g. `01037`). |
| seller_city | VARCHAR | City name, lowercase and mostly without accents, as entered in the source. |
| seller_state | VARCHAR | Two-letter Brazilian state code (UF), e.g. `SP`, `RJ`. |
| seller_latitude | DOUBLE | Latitude of the zip code prefix. Null for the 7 sellers whose prefix has no geolocation. |
| seller_longitude | DOUBLE | Longitude of the zip code prefix. Null for the 7 sellers whose prefix has no geolocation. |
