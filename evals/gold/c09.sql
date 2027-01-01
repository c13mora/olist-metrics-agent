with months as (
    select
        count(*) filter (where purchase_date between '2018-01-01' and '2018-01-31') as january,
        count(*) filter (where purchase_date between '2018-08-01' and '2018-08-31') as august
    from main_marts.fct_deliveries
)
select 100 * (august / january - 1) as answer
from months
