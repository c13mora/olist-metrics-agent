select 100 * sum(freight_value) / sum(price) as answer
from main_marts.fct_order_items
where purchase_date between '2018-01-01' and '2018-12-31'
