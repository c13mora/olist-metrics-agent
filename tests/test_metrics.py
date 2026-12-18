"""The metrics layer against known values (docs/metrics.md).

Three kinds of check, all through MetricFlow itself, so the YAML, joins and
filters are tested together:

1. Totals reproduce project 1's published figures.
2. Every metric, month by month over all the data, equals hand-written SQL
   on project 1's marts: an independent implementation of docs/metrics.md.
3. Governance: order-level metrics refuse product splits (rule 5).
"""

import datetime
from decimal import Decimal

import pytest
from metricflow.engine.metricflow_engine import MetricFlowQueryRequest

# Project 1's dashboard window.
WINDOW_START = datetime.datetime(2017, 1, 1)
WINDOW_END = datetime.datetime(2018, 8, 31)


def query(mf_config, metrics, group_by=(), start=None, end=None):
    request = MetricFlowQueryRequest.create(
        metric_names=list(metrics),
        group_by_names=list(group_by),
        time_constraint_start=start,
        time_constraint_end=end,
    )
    table = mf_config.mf.query(mf_request=request).result_df
    return [dict(zip(table.column_names, row, strict=True)) for row in table.rows]


def as_float(value):
    return float(value) if isinstance(value, Decimal) else value


# Expected values and tolerances match the precision written in
# docs/metrics.md ("Reconciliation with project 1").
PROJECT_1_FIGURES = [
    ("gmv", 13_541_712.78, 0.005),
    ("orders", 99_092, 0),
    ("aov", 137.68, 0.005),
    ("on_time_delivery_rate", 0.9321, 0.00005),
    ("cancellation_rate", 0.0119, 0.00005),
    ("freight_pct_of_gmv", 0.1657, 0.00005),
    ("average_review_score", 4.0886, 0.00005),
    ("repeat_customer_rate", 0.0223, 0.00005),
    ("customers", 95_764, 0),
]


@pytest.mark.parametrize(("metric", "expected", "tolerance"), PROJECT_1_FIGURES)
def test_reproduces_project_1_figures(mf_config, metric, expected, tolerance):
    [row] = query(mf_config, [metric], start=WINDOW_START, end=WINDOW_END)
    assert as_float(row[metric]) == pytest.approx(expected, abs=tolerance)


# Hand-written SQL for each metric by month of purchase, written from
# docs/metrics.md without looking at the semantic models.
MART = "olist.main_marts"
HAND_SQL_BY_MONTH = {
    "gmv": f"""
        select date_trunc('month', purchase_date) as month, sum(price) as value
        from {MART}.fct_order_items group by 1""",
    "orders": f"""
        select date_trunc('month', purchase_date) as month, count(*) as value
        from {MART}.fct_deliveries group by 1""",
    "aov": f"""
        select date_trunc('month', purchase_date) as month,
            sum(price) / count(distinct order_id) as value
        from {MART}.fct_order_items group by 1""",
    "freight_pct_of_gmv": f"""
        select date_trunc('month', purchase_date) as month,
            sum(freight_value) / sum(price) as value
        from {MART}.fct_order_items group by 1""",
    "on_time_delivery_rate": f"""
        select date_trunc('month', purchase_date) as month,
            count(*) filter (where delivery_status = 'on_time')
            / nullif(count(*) filter (where delivery_status <> 'not_delivered'), 0)
            as value
        from {MART}.fct_deliveries group by 1""",
    "cancellation_rate": f"""
        select date_trunc('month', purchase_date) as month,
            count(*) filter (where order_status in ('canceled', 'unavailable'))
            / count(*) as value
        from {MART}.fct_deliveries group by 1""",
    "average_review_score": f"""
        select date_trunc('month', purchase_date) as month,
            avg(review_score) as value
        from {MART}.fct_reviews group by 1""",
    "repeat_customer_rate": f"""
        with customers as (
            select min(purchase_date) as first_date, max(purchase_date) as last_date
            from {MART}.fct_deliveries group by customer_unique_id
        )
        select date_trunc('month', first_date) as month,
            avg(case when last_date > first_date then 1.0 else 0.0 end) as value
        from customers group by 1""",
    "orders_with_items": f"""
        select date_trunc('month', purchase_date) as month,
            count(distinct order_id) as value
        from {MART}.fct_order_items group by 1""",
    "customers": f"""
        with customers as (
            select min(purchase_date) as first_date
            from {MART}.fct_deliveries group by customer_unique_id
        )
        select date_trunc('month', first_date) as month, count(*) as value
        from customers group by 1""",
}


def month_key(value):
    return value.strftime("%Y-%m")


@pytest.mark.parametrize("metric", sorted(HAND_SQL_BY_MONTH))
def test_matches_hand_written_sql_every_month(mf_config, metric):
    rows = query(mf_config, [metric], group_by=["metric_time__month"])
    from_metricflow = {
        month_key(row["metric_time__month"]): as_float(row[metric]) for row in rows
    }

    table = mf_config.sql_client.query(HAND_SQL_BY_MONTH[metric])
    from_sql = {month_key(month): as_float(value) for month, value in table.rows}

    assert from_metricflow.keys() == from_sql.keys()
    for month, expected in from_sql.items():
        actual = from_metricflow[month]
        if expected is None:
            assert actual is None, month
        else:
            assert actual == pytest.approx(expected, rel=1e-9), month


def test_on_time_by_month_matches_project_1_dashboard(mf_config):
    # Figures quoted on project 1's deliveries page.
    rows = query(
        mf_config,
        ["on_time_delivery_rate"],
        group_by=["metric_time__month"],
        start=datetime.datetime(2017, 11, 1),
        end=datetime.datetime(2018, 3, 31),
    )
    by_month = {
        month_key(row["metric_time__month"]): row["on_time_delivery_rate"]
        for row in rows
    }
    assert by_month["2017-11"] == pytest.approx(0.876, abs=0.0005)
    assert by_month["2018-02"] == pytest.approx(0.859, abs=0.0005)
    assert by_month["2018-03"] == pytest.approx(0.810, abs=0.0005)


@pytest.mark.parametrize("metric", ["orders", "cancellation_rate"])
def test_order_level_metrics_refuse_product_category(mf_config, metric):
    with pytest.raises(Exception, match="No valid join paths"):
        query(mf_config, [metric], group_by=["product__category"])


def test_gmv_can_be_split_by_product_category(mf_config):
    rows = query(mf_config, ["gmv"], group_by=["product__category"])
    total = sum(as_float(row["gmv"]) for row in rows)
    [overall] = query(mf_config, ["gmv"])
    # Every item has a category, so the split adds back up to the total.
    assert total == pytest.approx(as_float(overall["gmv"]), rel=1e-9)
