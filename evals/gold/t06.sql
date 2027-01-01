-- People (customer_unique_id) whose first order ever was in 2017.
with customers as (
    select customer_unique_id, min(purchase_date) as first_date
    from main_marts.fct_deliveries
    group by 1
)
select count(*) as answer
from customers
where first_date between '2017-01-01' and '2017-12-31'
