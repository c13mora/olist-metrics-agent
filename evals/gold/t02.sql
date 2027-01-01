-- Canceled OR unavailable, over all orders.
select 100 * count(*) filter (where order_status in ('canceled', 'unavailable')) / count(*) as answer
from main_marts.fct_deliveries
where purchase_date between '2017-01-01' and '2017-12-31'
