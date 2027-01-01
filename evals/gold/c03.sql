with quarters as (
    select
        sum(price) filter (where purchase_date between '2017-01-01' and '2017-03-31') as q1_2017,
        sum(price) filter (where purchase_date between '2018-01-01' and '2018-03-31') as q1_2018
    from main_marts.fct_order_items
)
select 100 * (q1_2018 / q1_2017 - 1) as answer
from quarters
