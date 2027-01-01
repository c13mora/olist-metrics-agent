select count(*) as answer
from main_marts.fct_deliveries
where purchase_date between '2017-01-01' and '2017-12-31'
group by date_trunc('month', purchase_date)
order by answer desc
limit 1
