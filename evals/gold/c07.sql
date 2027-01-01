with aov as (
    select
        sum(price) filter (where purchase_date between '2017-01-01' and '2017-12-31')
        / count(distinct order_id) filter (where purchase_date between '2017-01-01' and '2017-12-31') as aov_2017,
        sum(price) filter (where purchase_date between '2018-01-01' and '2018-12-31')
        / count(distinct order_id) filter (where purchase_date between '2018-01-01' and '2018-12-31') as aov_2018
    from main_marts.fct_order_items
)
select aov_2018 - aov_2017 as answer
from aov
