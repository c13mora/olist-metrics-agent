with

source as (

    select * from {{ source('olist_analytics', 'fct_deliveries') }}

),

final as (

    select
        order_id,
        customer_unique_id,
        customer_state,
        order_status,
        purchase_date,
        purchased_at,
        delivery_date,
        estimated_delivery_date,
        delivery_status,
        has_timestamp_anomaly
    from source

)

select * from final
