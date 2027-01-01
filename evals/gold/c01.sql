select orders.customer_state as label, sum(items.price) as value
from main_marts.fct_order_items as items
inner join main_marts.fct_deliveries as orders on items.order_id = orders.order_id
where items.purchase_date between '2017-01-01' and '2017-12-31'
group by 1
order by value desc
limit 3
