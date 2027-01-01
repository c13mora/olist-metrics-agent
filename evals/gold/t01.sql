-- "Revenue" means GMV: item prices, no freight, any status.
select sum(price) as answer
from main_marts.fct_order_items
where purchase_date between '2017-01-01' and '2017-12-31'
