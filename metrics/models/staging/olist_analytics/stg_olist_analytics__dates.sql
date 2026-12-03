with

source as (

    select * from {{ source('olist_analytics', 'dim_date') }}

),

final as (

    select date_day
    from source

)

select * from final
