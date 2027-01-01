-- Denominator is delivered orders; undelivered ones are left out.
select 100 * count(*) filter (where delivery_status = 'on_time')
    / count(*) filter (where delivery_status <> 'not_delivered') as answer
from main_marts.fct_deliveries
where purchase_date between '2017-01-01' and '2017-12-31'
