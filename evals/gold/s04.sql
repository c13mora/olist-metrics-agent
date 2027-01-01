select count(*) as answer
from main_marts.fct_deliveries
where customer_state = 'RJ'
    and purchase_date between '2017-01-01' and '2017-12-31'
