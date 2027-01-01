select sum(items.price) as answer
from main_marts.fct_order_items as items
inner join main_marts.dim_products as products on items.product_id = products.product_id
where products.product_category_name_english = 'watches_gifts'
    and items.purchase_date between '2017-01-01' and '2017-12-31'
