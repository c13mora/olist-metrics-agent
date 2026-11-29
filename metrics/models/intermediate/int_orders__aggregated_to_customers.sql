with

orders as (

    select * from {{ ref('stg_olist_analytics__deliveries') }}

),

ranked as (

    -- The first order decides the customer's cohort date and state. Ties on
    -- the same timestamp are broken by order_id so the result is stable.
    select
        customer_unique_id,
        purchase_date,
        customer_state,
        row_number() over (
            partition by customer_unique_id
            order by purchased_at, order_id
        ) as order_rank
    from orders

),

final as (

    select
        customer_unique_id,
        min(purchase_date) as first_purchase_date,
        any_value(customer_state) filter (where order_rank = 1) as first_order_state,
        count(*) as order_count,
        -- A repeat is an order on a later day; a second order on the same day
        -- is a split basket (docs/metrics.md).
        max(purchase_date) > min(purchase_date) as has_ordered_again
    from ranked
    group by customer_unique_id

)

select * from final
