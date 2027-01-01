select count(*) as answer
from main_marts.fct_deliveries
where purchase_date between '2018-01-01' and '2018-12-31'
