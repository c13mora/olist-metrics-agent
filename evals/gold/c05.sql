with rates as (
    select
        customer_state,
        count(*) filter (where delivery_status = 'on_time')
        / count(*) filter (where delivery_status <> 'not_delivered') as on_time_rate
    from main_marts.fct_deliveries
    where purchase_date between '2017-01-01' and '2017-12-31' and customer_state in ('SP', 'AL')
    group by 1
)
select 100 * (max(on_time_rate) filter (where customer_state = 'SP')
    - max(on_time_rate) filter (where customer_state = 'AL')) as answer
from rates
