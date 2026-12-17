"""MCP server exposing the governed Olist metrics as three tools.

Run over stdio (how Claude Desktop and Claude Code start it):

    uv run python -m server.app

The tool docstrings are what the agent reads to decide how to call them.
"""

from collections.abc import Callable
from typing import Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from server.metrics_service import MetricsError, MetricsService, load_metricflow

INSTRUCTIONS = """\
Governed business metrics for Olist, a Brazilian e-commerce marketplace
(orders from September 2016 to October 2018; money in Brazilian reais, R$).
Start with list_metrics, then describe_metric to see a metric's definition
and dimensions, then query_metric. Every time filter and grain uses the date
the order was placed. Answer from the numbers the tools return; if a question
can't be answered with these metrics, say so."""


def _answer[T](call: Callable[[], T]) -> T:
    # The SDK shows a ToolError's message to the model and hides any other
    # exception as a crash. A MetricsError is a request the agent can fix
    # (it lists the valid options), so it must get through.
    try:
        return call()
    except MetricsError as error:
        raise ToolError(str(error)) from error


def create_server(service: MetricsService) -> MCPServer:
    mcp = MCPServer("olist-metrics", instructions=INSTRUCTIONS)

    @mcp.tool()
    def list_metrics() -> list[dict[str, str]]:
        """List the available metrics: name, label and a one-line definition."""
        return _answer(service.list_metrics)

    @mcp.tool()
    def describe_metric(name: str) -> dict[str, Any]:
        """Describe one metric: its definition, the dimensions it can be split
        or filtered by, and the time grains it supports."""
        return _answer(lambda: service.describe_metric(name))

    @mcp.tool()
    def query_metric(
        metric: str,
        dimensions: list[str] | None = None,
        filters: dict[str, str | list[str]] | None = None,
        grain: Literal["day", "week", "month", "quarter", "year"] | None = None,
        start: str | None = None,
        end: str | None = None,
        order_by: list[str] | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        """Query one metric.

        - dimensions: split the result by these (names from describe_metric).
        - filters: keep only these values, e.g. {"order__customer_state": ["SP", "RJ"]}.
        - grain: group by order date at this grain; omit for a single total.
        - start, end: order dates to include, inclusive, as YYYY-MM-DD.
        - order_by: result columns to sort by; prefix "-" for descending,
          e.g. ["-gmv"]. Use with limit for top-N questions.
        - limit: maximum rows to return.

        Rates are fractions (0.93 = 93%). Money is in R$.
        """
        return _answer(
            lambda: service.query_metric(
                metric,
                dimensions=dimensions,
                filters=filters,
                grain=grain,
                start=start,
                end=end,
                order_by=order_by,
                limit=limit,
            )
        )

    return mcp


def main() -> None:
    create_server(MetricsService(load_metricflow())).run()


if __name__ == "__main__":
    main()
