select avg(reviews.review_score) as answer
from main_marts.fct_reviews as reviews
inner join main_marts.fct_deliveries as orders on reviews.order_id = orders.order_id
where orders.customer_state = 'SP'
    and reviews.purchase_date between '2018-01-01' and '2018-12-31'
