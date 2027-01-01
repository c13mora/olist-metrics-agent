-- GMV divided by orders that have at least one item.
select sum(price) / count(distinct order_id) as answer
from main_marts.fct_order_items
where purchase_date between '2018-01-01' and '2018-12-31'
