select sum(items.price) as answer
from main_marts.fct_order_items as items
inner join main_marts.fct_deliveries as orders on items.order_id = orders.order_id
where orders.customer_state = 'MG'
    and items.purchase_date between '2017-10-01' and '2017-12-31'
