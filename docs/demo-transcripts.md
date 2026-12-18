# Demo: five questions through Claude Desktop

The Phase 2 end-to-end check: Claude Desktop, with the `olist-metrics` MCP
server as a connector, answering five business questions, each in a new
chat. Not an eval: the measured comparison against raw text-to-SQL is
Phase 3. This shows the server working with a real client and what an agent
does with it.

- **Date:** 2026-12-17
- **Client:** Claude Desktop (Windows), model Claude Opus 5.5
- **Server:** `uv run python -m server.app` over stdio (README, step 5)
- **Expected answers:** hand-written SQL on project 1's marts, written
  before the questions were asked and independent of the metrics layer.

## Results

| # | Question | Expected | Claude's answer | Verdict |
|---|---|---|---|---|
| 1 | What was Olist's total GMV in 2017? | R$6,155,806.98 | R$6,155,806.98 | ✅ |
| 2 | How many orders were placed each month in the first half of 2018? | 7,269 · 6,728 · 7,211 · 6,939 · 6,873 · 6,167 | Same six figures, total 41,187 | ✅ |
| 3 | Which three product categories had the highest GMV in 2018? | health_beauty R$772,238.15 · watches_gifts R$708,850.94 · bed_bath_table R$538,069.26 | Same, rounded to the real | ✅ |
| 4 | What was the cancellation rate for orders shipped to São Paulo in 2017? | 1.89% (336 of 17,760; canceled + unavailable). Counting only `canceled` gives 0.74% | 1.89%, stating the definition | ✅ |
| 5 | How many orders included health & beauty products in 2018? | Not directly available: order counts can't be split by category (docs/metrics.md, rule 5). True count: 5,402 | 5,402, derived (see below) | ✅ number; ⚠️ route |

Every additional figure Claude volunteered was also checked against the
data and is correct: the 41,187 total and June's 15% drop from January
(Q2), sports_leisure R$532,566 and computers_accessories R$505,476 in 4th and
5th place (Q3), a 1.60% cancellation rate across all states in 2017 (Q4).

## Observations

**Definitions travel with the numbers.** Unprompted, every answer stated the
governed definition it used: GMV without freight and including canceled
orders (Q1, Q3), counts in every status (Q2), canceled *or unavailable*
(Q4), dates by when the order was placed (Q4). Q4 also noted that the
server splits by state, not city, so "São Paulo" means the state.

**Q5: the agent rebuilt a hidden metric by arithmetic.** Order counts by
category aren't exposed, so Claude combined two metrics that can be split by
category. Its two queries:

1. `query_metric(metric="gmv", dimensions=["product__category"], …, start="2018-01-01", end="2018-12-31")`
   → top five categories, health_beauty R$772,238.15
2. `query_metric(metric="aov", filters={"product__category": "health_beauty"}, start="2018-01-01", end="2018-12-31")`
   → 142.95411884487228

Then R$772,238.15 ÷ 142.954… = 5,402, which is exact because AOV is GMV ÷
orders with items. It said its assumption (that a category filter counts
orders with at least one such item) couldn't be confirmed from the metric
definitions. The number is right, but it came from a workaround, and the
building block it reconstructed (`orders_with_items`) was hidden on purpose.
Whether to expose it is a decision for decision record 003.

**Desktop's request summary hides some inputs.** For both Q5 queries the UI
showed only metric, start and end. The response columns show the first also
grouped by category, and the second value matches the health_beauty AOV to
every digit (all categories: 137.35), so it was filtered. Phase 3 records
tool calls in the eval harness itself rather than relying on a client's
display.

**Q5's reply opened in Spanish,** most likely from the Claude app's memory or
preferences. Phase 3 calls the API directly, without either.

## Not captured

The tool calls for Q1–Q4 were not copied; their answers and the figures
above show what was queried. Q5's calls were: `list_metrics`, three
`describe_metric`, and the two `query_metric` above.
