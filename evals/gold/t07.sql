-- Distinct orders containing at least one such item, not item rows.
select count(distinct items.order_id) as answer
from main_marts.fct_order_items as items
inner join main_marts.dim_products as products on items.product_id = products.product_id
where products.product_category_name_english = 'health_beauty'
    and items.purchase_date between '2018-01-01' and '2018-12-31'
