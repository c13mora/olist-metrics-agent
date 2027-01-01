with by_category as (
    select products.product_category_name_english as category, sum(items.price) as gmv
    from main_marts.fct_order_items as items
    inner join main_marts.dim_products as products on items.product_id = products.product_id
    where items.purchase_date between '2018-01-01' and '2018-12-31'
    group by 1
),
ranked as (
    select gmv, row_number() over (order by gmv desc) as position
    from by_category
)
select 100 * sum(gmv) filter (where position <= 3) / sum(gmv) as answer
from ranked
