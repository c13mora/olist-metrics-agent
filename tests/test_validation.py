"""Every way a request can be wrong, and the error the agent gets back.

A good error names the problem and lists the valid options, so the agent can
correct itself in one more call. The last tests check that errors arrive
through MCP intact, including those the SDK raises for the tool schema.
"""

import pytest
from mcp import Client

from server.metrics_service import MetricsError

INVALID_REQUESTS = [
    pytest.param(
        {"metric": "revenue"},
        ["Unknown metric 'revenue'", "gmv"],
        id="unknown-metric",
    ),
    pytest.param(
        {"metric": "orders", "dimensions": ["state"]},
        ["Unknown dimension 'state'", "order__customer_state"],
        id="unknown-dimension",
    ),
    pytest.param(
        # Rule 5: an order can span several categories.
        {"metric": "orders", "dimensions": ["product__category"]},
        ["Unknown dimension 'product__category' for 'orders'"],
        id="order-metric-by-category",
    ),
    pytest.param(
        {"metric": "orders", "filters": {"state": "SP"}},
        ["Unknown dimension 'state'"],
        id="filter-on-unknown-dimension",
    ),
    pytest.param(
        {"metric": "orders", "grain": "fortnight"},
        ["Unknown grain 'fortnight'", "month"],
        id="unknown-grain",
    ),
    pytest.param(
        {"metric": "orders", "start": "31/01/2017"},
        ["start must be a date like 2017-01-31"],
        id="bad-date",
    ),
    pytest.param(
        {"metric": "orders", "start": "2018-02-01", "end": "2018-01-01"},
        ["start (2018-02-01) is after end (2018-01-01)"],
        id="start-after-end",
    ),
    pytest.param(
        {"metric": "gmv", "order_by": ["-revenue"]},
        ["Can't order by '-revenue'", "gmv"],
        id="order-by-not-in-result",
    ),
    pytest.param(
        {"metric": "gmv", "limit": 0},
        ["limit must be 1 or more"],
        id="limit-zero",
    ),
    pytest.param(
        {"metric": "orders", "filters": {"order__customer_state": []}},
        ["has no values"],
        id="empty-filter",
    ),
    pytest.param(
        # Without this check the filter would silently match nothing.
        {"metric": "orders", "filters": {"order__customer_state": "Sao Paulo"}},
        ["Unknown value(s) ['Sao Paulo']", "Valid values: AC, AL", "SP"],
        id="unknown-value-lists-all",
    ),
    pytest.param(
        {"metric": "orders", "filters": {"order__order_status": "cancelled"}},
        ["Did you mean: canceled?"],
        id="typo-suggests-value",
    ),
    pytest.param(
        {"metric": "gmv", "filters": {"product__category": "helth_beauty"}},
        ["Did you mean: health_beauty?", "74 valid values, e.g."],
        id="many-values-shows-examples",
    ),
    pytest.param(
        {"metric": "gmv", "filters": {"seller": "not-a-seller"}},
        ["Unknown value(s) ['not-a-seller'] for 'seller'", "3095 valid values"],
        id="unknown-seller",
    ),
    pytest.param(
        # A quote must not reach SQL unescaped; it is just an unknown value.
        {"metric": "orders", "filters": {"order__customer_state": "SP' or 1=1 --"}},
        ["Unknown value(s)"],
        id="quote-in-value",
    ),
    pytest.param(
        {"metric": "gmv", "dimensions": ["seller"]},
        ["3095 rows, more than 500", "limit"],
        id="too-many-rows",
    ),
]


@pytest.mark.parametrize(("request_args", "expected"), INVALID_REQUESTS)
def test_invalid_request_explains_itself(service, request_args, expected):
    with pytest.raises(MetricsError) as error:
        service.query_metric(**request_args)
    for fragment in expected:
        assert fragment in str(error.value)


def test_describe_unknown_metric(service):
    with pytest.raises(MetricsError, match="Unknown metric 'sales'"):
        service.describe_metric("sales")


def test_value_differing_only_in_case_is_corrected(service):
    lower = service.query_metric("orders", filters={"order__customer_state": "sp"})
    upper = service.query_metric("orders", filters={"order__customer_state": "SP"})
    assert lower["rows"] == upper["rows"]
    assert lower["rows"][0]["orders"] > 0


@pytest.mark.anyio
async def test_value_error_reaches_the_agent_over_mcp(server):
    async with Client(server) as client:
        result = await client.call_tool(
            "query_metric",
            {"metric": "orders", "filters": {"order__order_status": "cancelled"}},
        )
    assert result.is_error
    assert "Did you mean: canceled?" in result.content[0].text


@pytest.mark.anyio
async def test_schema_errors_reach_the_agent_over_mcp(server):
    # `grain` is an enum in the tool schema, so the SDK rejects it before our
    # code runs; its message must still name the problem.
    async with Client(server) as client:
        result = await client.call_tool(
            "query_metric", {"metric": "orders", "grain": "fortnight"}
        )
    assert result.is_error
    text = result.content[0].text
    assert "grain" in text
    assert "month" in text
