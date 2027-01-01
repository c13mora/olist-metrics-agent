-- Cohort by the customer's first order ever; a repeat is an order on a
-- later day, at any time in the data. Same-day second orders don't count.
with customers as (
    select customer_unique_id, min(purchase_date) as first_date, max(purchase_date) as last_date
    from main_marts.fct_deliveries
    group by 1
)
select 100 * avg(case when last_date > first_date then 1.0 else 0.0 end) as answer
from customers
where first_date between '2017-01-01' and '2017-12-31'
