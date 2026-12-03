with

source as (

    select * from {{ source('olist_analytics', 'dim_products') }}

),

final as (

    select
        product_id,
        product_category_name_english
    from source

)

select * from final
