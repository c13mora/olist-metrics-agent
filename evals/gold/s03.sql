select avg(review_score) as answer
from main_marts.fct_reviews
where purchase_date between '2017-01-01' and '2017-12-31'
