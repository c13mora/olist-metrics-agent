with

source as (

    select * from {{ source('olist_analytics', 'fct_order_items') }}

),

final as (

    select
        order_item_key,
        order_id,
        product_id,
        seller_id,
        order_status,
        purchase_date,
        price,
        freight_value
    from source

)

select * from final
