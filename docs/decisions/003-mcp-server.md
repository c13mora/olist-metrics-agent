# 003 — MCP server: a governed interface for the agent

- **Status:** Accepted
- **Date:** 2026-12-18
- **Code:** [server/metrics_service.py](../../server/metrics_service.py),
  [server/app.py](../../server/app.py),
  [tests/test_server.py](../../tests/test_server.py),
  [tests/test_validation.py](../../tests/test_validation.py),
  [docs/demo-transcripts.md](../demo-transcripts.md)

## Context

Phase 2 had to put the metrics layer ([002](002-metrics-layer.md)) in front
of an LLM agent as MCP tools (Model Context Protocol: the standard way to
give a model tools), and prove it end to end with Claude Desktop. The
interface matters as much as the metrics: it is all the agent sees, and
Phase 3 compares this agent against one writing raw SQL.

## 1. The official MCP Python SDK

`mcp` 2.3.0 (MIT), maintained by the protocol's authors. Its `MCPServer`
class is the FastMCP API the roadmap named, now inside the SDK. It can
connect a client to a server object in memory, so tests go through the real
protocol layer without a subprocess, and its async tests run on anyio's
pytest plugin, which comes with it.

| Alternative | Why not |
|---|---|
| Standalone `fastmcp` 4.x | More features (auth, proxying, composition) that three tools don't need, and a faster release cycle to track (4.x alphas while 3.x is maintained in parallel). |

## 2. Logic apart from the MCP wiring

`metrics_service.py` holds the logic as plain Python; `app.py` only declares
the three tools and their docstrings, which are what the agent reads.

Errors are the one place the two meet. The SDK shows the model the message
of a `ToolError` and hides any other exception as a crash ("Error executing
tool query_metric"). The first version lost every helpful message that way.
Requests the agent can fix raise `MetricsError`, which the MCP layer turns
into a `ToolError`, so the message (with the valid options) arrives; real
crashes stay hidden, so internals don't leak.

## 3. What the agent sees

- **10 metrics,** those tagged `meta: {agent: true}` in the dbt YAML: the 8
  business metrics, `customers`, and `orders_with_items` (section 4). The
  building blocks of the ratios stay hidden, so "how many orders?" has one
  candidate, not three. The tag sits next to each definition.
- **One time axis.** The agent picks a `grain` (day to year) on the order's
  purchase date (docs/metrics.md, rule 1). The other time dimensions are
  hidden; they would only offer the same axis under another name.
- **Categorical dimensions, plus `seller`** where a metric can be split by
  it. The `order`, `order_item` and `product` ids are not offered: grouping
  by them answers no business question.
- **MetricFlow's own names** (`order__customer_state`, `product__category`),
  listed by `describe_metric`, with no second naming layer to keep in sync.

| Alternative | Why not |
|---|---|
| Expose all 14 metrics | Building blocks invite the ambiguity the thesis says governance removes. |
| Friendly aliases (`customer_state`) | Easier for the agent, but a second set of names to maintain. The evals will show whether the real names cause mistakes. |

## 4. `orders_with_items` exposed after the demo

It started hidden, on the reasoning that "orders in category X" has no
single answer. In the demo ([transcripts](../demo-transcripts.md)), asked
"How many orders included health & beauty products in 2018?", Claude
rebuilt it: GMV for the category ÷ AOV for the category = 5,402, exact,
while flagging an assumption it couldn't confirm. Hiding the metric hadn't
stopped the answer, only made it indirect.

The question does have a single answer: orders *containing* the category.
What is wrong is summing those counts across categories (99,470, against
98,666 orders with items). So the metric is exposed as "Orders containing
items", with that warning in its description, and rule 5 of docs/metrics.md
was reworded. Order-level metrics (orders, rates) still can't be split by
category or seller.

| Alternative | Why not |
|---|---|
| Keep it hidden | Leaves the GMV ÷ AOV workaround as the only route: an extra step and an unconfirmed assumption for a legitimate question. |

## 5. A structured query interface

`query_metric(metric, dimensions, filters, grain, start, end, order_by,
limit)`:

- **Filters are a dictionary** (`{"order__customer_state": ["SP", "RJ"]}`);
  the server builds MetricFlow's `where` clause.
- **`order_by` and `limit` were added** to the roadmap's signature. Without
  them, "top 5 sellers by GMV" returns 3,095 rows, which the 500-row cap
  refuses: the agent would fail top-N questions for a reason unrelated to
  governance.
- **Time series come back in date order** unless the agent asks otherwise.
- **Results are capped at 500 rows,** with an error suggesting filters, a
  coarser grain or a limit.

| Alternative | Why not |
|---|---|
| Free-text `where` in MetricFlow's syntax | More flexible (ranges, `<>`), but easy to get wrong, hard to explain in an error, and it bypasses value validation. |

## 6. Every name and value is checked

Each metric, dimension, grain, sort column and date is checked, and a wrong
one gets an error listing the valid options. Filter values matter most: a
filter on a value that doesn't exist (`"Sao Paulo"` instead of `"SP"`) used
to match nothing, and the agent would have reported zero with confidence.
Now:

- a value differing only in case is corrected (`sp` → `SP`);
- any other unknown value is an error, with a suggestion when one is close
  ("Did you mean: canceled?") and the valid values, or examples when there
  are more than 30;
- `seller` ids are checked too; MetricFlow won't list an entity's values,
  so they come from grouping a metric by seller (cached).

Because values are matched against the data before any SQL is built, a
quote in a value can't reach the query.

## 7. Running it from Claude Desktop

The server runs over stdio, started by the client with
`uv run --directory <repo> python -m server.app`. The config needs the full
path to uv (Desktop doesn't use the shell's `PATH`) and an `env` block,
since the server doesn't inherit environment variables (README, step 5).

## Consequences

- **Quit Claude Desktop before `dbt build` or `pytest`.** It keeps the server
  running, which holds the DuckDB files open; DuckDB allows one writer per
  file, so the build fails ("being used by another process"). Seen in
  testing and again during the demo.
- **Startup takes about 19 seconds** (uv checking the environment, MetricFlow
  loading the project), once per Desktop session, not per question.
- **Tool calls must be recorded by the eval harness itself.** Desktop's
  request summary hid inputs: both demo queries showed only metric, start and
  end, though one grouped by category and the other filtered by it.

## Verification

- `pytest`: 53/53. 30 of them test the server, through the SDK's in-memory
  client or the service directly:
  - **10 in `test_server.py`:**
    - the tools and metrics exposed, and the dimensions per metric;
    - totals and filters against hand-written SQL, and top-N;
    - orders containing health_beauty in 2018 = 5,402 (hand-written SQL);
    - the overlap: 99,470 summed against 98,666 orders.
  - **20 in `test_validation.py`:**
    - 16 invalid requests, each checked for its message and valid options;
    - an unknown metric in `describe_metric`;
    - case correction;
    - two errors arriving intact over MCP, one raised by the SDK's schema
      check.
- **Negative tests:**
  - Without the `MetricsError` → `ToolError` translation, the
    error-message test failed (the agent saw only "Error executing tool").
  - With filter-value checking switched off, 8 validation tests failed.
  - Each was restored and passed again.
- `mf validate-configs`: 0 errors, 0 warnings. `dbt build`: 30/30.
- **Real stdio:** the server launched exactly as Desktop launches it (from
  `C:\`, with only the two `env` variables) listed its tools and answered.
- **Demo:** Claude Desktop answered 5 of 5 questions correctly against
  hand-written SQL, including the 1.89% cancellation rate (canceled +
  unavailable) for São Paulo in 2017 ([transcripts](../demo-transcripts.md)).
- **CI on PR #3:** both jobs passed; `pytest` 53/53 on marts rebuilt from
  the Kaggle data, `dbt build` 30/30, `mf validate-configs` 0 errors.
