"""The MCP server, through a real MCP client connected in memory.

Calls go through the protocol layer (tool listing, argument validation,
results and errors) exactly as they would from Claude, with no subprocess and
no LLM. Expected values come from docs/metrics.md or hand-written SQL.
"""

import pytest
from mcp import Client

pytestmark = pytest.mark.anyio

AGENT_METRICS = [
    "aov",
    "average_review_score",
    "cancellation_rate",
    "customers",
    "freight_pct_of_gmv",
    "gmv",
    "on_time_delivery_rate",
    "orders",
    "orders_with_items",
    "repeat_customer_rate",
]


async def call(server, tool, **arguments):
    async with Client(server) as client:
        return await client.call_tool(tool, arguments)


async def test_exposes_three_tools(server):
    async with Client(server) as client:
        tools = await client.list_tools()
    assert sorted(t.name for t in tools.tools) == [
        "describe_metric",
        "list_metrics",
        "query_metric",
    ]


async def test_lists_only_the_agent_metrics(server):
    # The 10 tagged `meta: {agent: true}`; building blocks such as
    # canceled_orders stay hidden (decision 003).
    result = await call(server, "list_metrics")
    assert not result.is_error
    names = [m["name"] for m in result.structured_content["result"]]
    assert names == AGENT_METRICS


async def test_describes_dimensions_per_metric(server):
    gmv = (await call(server, "describe_metric", name="gmv")).structured_content
    orders = (await call(server, "describe_metric", name="orders")).structured_content
    gmv_dims = {d["name"] for d in gmv["dimensions"]}
    orders_dims = {d["name"] for d in orders["dimensions"]}

    assert {"product__category", "seller", "order__customer_state"} <= gmv_dims
    # Order-level metrics can't be split by product or seller (rule 5).
    assert orders_dims == {
        "order__customer_state",
        "order__delivery_status",
        "order__order_status",
    }
    assert gmv["grains"] == ["day", "week", "month", "quarter", "year"]


async def test_total_matches_project_1(server):
    result = await call(
        server, "query_metric", metric="gmv", start="2017-01-01", end="2018-08-31"
    )
    [row] = result.structured_content["rows"]
    assert row["gmv"] == pytest.approx(13_541_712.78, abs=0.005)


async def test_grain_returns_a_time_series_in_date_order(server):
    result = await call(server, "query_metric", metric="orders", grain="year")
    rows = result.structured_content["rows"]
    assert [r["metric_time__year"] for r in rows] == [
        "2016-01-01",
        "2017-01-01",
        "2018-01-01",
    ]
    assert sum(r["orders"] for r in rows) == 99_441


async def test_filters_match_hand_written_sql(server, service, mf_config):
    result = await call(
        server,
        "query_metric",
        metric="orders",
        filters={"order__customer_state": ["SP", "RJ"]},
    )
    [row] = result.structured_content["rows"]
    [(expected,)] = mf_config.sql_client.query(
        "select count(*) from olist.main_marts.fct_deliveries"
        " where customer_state in ('SP', 'RJ')"
    ).rows
    assert row["orders"] == expected


async def test_top_n_with_order_by_and_limit(server):
    result = await call(
        server,
        "query_metric",
        metric="gmv",
        dimensions=["seller"],
        order_by=["-gmv"],
        limit=2,
        start="2017-01-01",
        end="2018-08-31",
    )
    rows = result.structured_content["rows"]
    # Same top two as hand-written SQL in Phase 1.
    assert [r["seller"] for r in rows] == [
        "4869f7a5dfa277a7dca6462dcf3b52b2",
        "53243585a1d6dc2643021fd1853d8905",
    ]
    assert rows[0]["gmv"] > rows[1]["gmv"]


async def test_error_message_reaches_the_agent(server):
    # The SDK hides unexpected exceptions; ours must arrive with the options.
    result = await call(server, "query_metric", metric="revenue")
    assert result.is_error
    text = result.content[0].text
    assert "Unknown metric 'revenue'" in text
    assert "gmv" in text


async def test_orders_containing_a_category(server, mf_config):
    # The demo's Q5, answered directly instead of by GMV / AOV.
    result = await call(
        server,
        "query_metric",
        metric="orders_with_items",
        filters={"product__category": "health_beauty"},
        start="2018-01-01",
        end="2018-12-31",
    )
    [row] = result.structured_content["rows"]
    [(expected,)] = mf_config.sql_client.query(
        "select count(distinct i.order_id)"
        " from olist.main_marts.fct_order_items as i"
        " inner join olist.main_marts.dim_products as p using (product_id)"
        " where p.product_category_name_english = 'health_beauty'"
        " and i.purchase_date between '2018-01-01' and '2018-12-31'"
    ).rows
    assert row["orders_with_items"] == expected == 5_402


async def test_orders_containing_overlap_across_categories(server):
    # Why the description says never to sum them (docs/metrics.md, rule 5).
    by_category = await call(
        server,
        "query_metric",
        metric="orders_with_items",
        dimensions=["product__category"],
    )
    total = await call(server, "query_metric", metric="orders_with_items")
    summed = sum(r["orders_with_items"] for r in by_category.structured_content["rows"])
    [overall] = total.structured_content["rows"]
    assert summed == 99_470
    assert overall["orders_with_items"] == 98_666
