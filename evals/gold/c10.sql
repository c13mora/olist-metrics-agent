select products.product_category_name_english as label, count(distinct items.order_id) as value
from main_marts.fct_order_items as items
inner join main_marts.dim_products as products on items.product_id = products.product_id
where items.purchase_date between '2018-01-01' and '2018-12-31'
group by 1
order by value desc
limit 3
