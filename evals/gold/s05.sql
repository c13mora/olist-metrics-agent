select sum(price) as answer
from main_marts.fct_order_items
where purchase_date between '2017-11-01' and '2017-11-30'
