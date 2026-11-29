with

source as (

    select * from {{ source('olist_analytics', 'fct_reviews') }}

),

final as (

    select
        review_key,
        order_id,
        purchase_date,
        review_score
    from source

)

select * from final
