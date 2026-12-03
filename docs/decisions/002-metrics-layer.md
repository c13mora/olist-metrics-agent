# 002 — Metrics layer: MetricFlow on dbt 1.12, tested through MetricFlow

- **Status:** Accepted
- **Date:** 2026-12-02
- **Code:** [metrics/](../../metrics/),
  [docs/metrics.md](../metrics.md),
  [tests/test_metrics.py](../../tests/test_metrics.py),
  [.github/workflows/ci.yml](../../.github/workflows/ci.yml)

## Context

Phase 1 had to turn project 1's marts (read as described in
[001](001-setup.md)) into 8 governed metrics that an agent can query by
date, customer state, product category and seller. It had a hard 6-hour
timebox, with a fallback (a YAML registry plus a small YAML → SQL compiler)
if MetricFlow blocked. It didn't.

The metric definitions themselves, including the four rules for ambiguous
cases (one time axis, no hidden period filter, gross GMV, repeat = an order
on a later day), are the contract in [docs/metrics.md](../metrics.md) and are
not repeated here.

## 1. MetricFlow on dbt Core 1.12, with the new YAML spec

`dbt-metricflow` 0.16.0 (MetricFlow 0.214.0) on `dbt-core` 1.12.7 and
`dbt-duckdb` 1.11.1. MetricFlow has been Apache-2.0 since 0.209, so it fits
"free and local". Metrics use the spec introduced in dbt 1.12: the semantic
model sits on the model's own YAML, entities and dimensions on its columns,
and simple metrics replace the deprecated measures.

DuckDB is pinned to 1.5.5, the version that built project 1's file;
DuckDB 2.0 came out on 21 Oct 2026 and is what uv picks unpinned.

| Alternative | Why not |
|---|---|
| The legacy spec (top-level `semantic_models:` with measures) | More examples online, but it is the one being phased out; measures are deprecated. |
| The YAML fallback compiler | Only meant for a MetricFlow failure. Hand-written SQL generation is what a semantic layer exists to avoid. |

## 2. Marts as sources, behind thin staging views

Project 1's file is attached read-only as the `olist` database, and the marts
this project needs are dbt sources. The new spec requires a semantic model to
sit on a model *in this project*, so each mart gets a pass-through view named
by the shared convention (`stg_olist_analytics__order_items`). Semantic model
names can't contain `__`, so each is named explicitly; those short names are
what the agent sees.

| Semantic model | Built on | Grain | Rows |
|---|---|---|---|
| `orders` | `stg_olist_analytics__deliveries` | order, every order | 99,441 |
| `order_items` | `stg_olist_analytics__order_items` | order item | 112,650 |
| `reviews` | `stg_olist_analytics__reviews` | review of an order | 99,224 |
| `products` | `stg_olist_analytics__products` | product | 32,951 |
| `customers` | `int_orders__aggregated_to_customers` | customer (`customer_unique_id`) | 96,096 |

`customers` is the one new model: the repeat-customer rate needs one row per
customer (first order date and state, and whether they ordered again on a
later day). It is a view, not ephemeral, because a semantic model needs a
real relation.

| Alternative | Why not |
|---|---|
| Views named after the marts (`fct_order_items`) | Reads nicely, but a "mart" that only selects from a source breaks the staging → marts layering. |
| Computing the repeat rate inside a metric | MetricFlow metrics aggregate rows; "ordered again on a later day" is a per-customer fact that needs its own grain. |

## 3. Order-level metrics can't be split by product or seller

An order can hold several items (9,803 orders) and sellers (1,278), so
"orders in category X" has no single answer (docs/metrics.md, rule 5).
MetricFlow only joins many-to-one, so it never offers product or seller
dimensions to order-level metrics, and refuses the query if asked. The
governance comes from the model's structure, not from a rule someone has to
remember.

## 4. Rates are built from 0/1 flags, not filtered counts

The first version built the cancellation and on-time rates from the `orders`
metric with filters (`order_status in (...)`). The monthly tests caught two
silent errors:

- **December 2016** (1 order, not canceled) returned *no value* for the
  cancellation rate instead of 0%: a filtered count produces no row for a
  period with zero matches.
- **September and October 2018** (no orders delivered yet) disappeared from
  the on-time series instead of showing as undefined.

An agent would have answered "no data" where the truth was "0%". The rates
now divide simple metrics that sum a 0/1 flag (`canceled_orders`,
`delivered_orders`, `on_time_orders`): every period keeps a row, a true zero
stays 0, and only a real 0 ÷ 0 is null. Totals were unchanged; only sparse
periods were wrong.

## 5. Tests run through MetricFlow, with pytest

The tests call MetricFlow's Python engine (the route the MCP server will use
in Phase 2), so YAML, joins and filters are tested together:

- **Reconciliation:** totals reproduce project 1's published figures for its
  dashboard window, to the precision in docs/metrics.md.
- **Hand-written SQL:** every metric, month by month over all the data,
  equals SQL written from docs/metrics.md without looking at the YAML: an
  independent second implementation.
- **Governance:** order-level metrics refuse a product split; GMV split by
  category adds back up to the total.

Plus 24 dbt tests on the views: keys, relationships, accepted values.

| Alternative | Why not |
|---|---|
| dbt tests only | They test the views, not the metrics. The filter bug in section 4 would have passed. |

## 6. CI rebuilds project 1's marts on every run

A second CI job checks out `olist-analytics` at `v1.0.0`, downloads the
Kaggle CSVs (cached; secret `KAGGLE_API_TOKEN`), replays and builds the
marts, then runs `dbt build`, `mf validate-configs` and `pytest` here.

| Alternative | Why not |
|---|---|
| Cache the built DuckDB file (~200 MB) | Saves about 2 minutes a run, but adds a cache key to keep right and lets a stale file hide a break. A rebuild proves the README's setup on every run. |

## Consequences

- **The agent will see 14 metrics:** the 8, `customers` (new customers), and
  5 building blocks of the ratios (`freight`, `orders_with_items`,
  `canceled_orders`, `delivered_orders`, `on_time_orders`). Phase 2 decides
  which the MCP server exposes.
- **Dimension names follow entities,** not semantic models:
  `order__customer_state`, `product__category`, `seller`,
  `customer__first_order_state`.
- **Running `mf`:** it needs `DBT_PROFILES_DIR=.`, and on Windows
  `PYTHONUTF8=1` (its spinner crashes printing emoji otherwise). The
  profile's database path is relative to the working directory, so dbt, `mf`
  and the tests all work from `metrics/`; the test fixture changes into it.
- **The tests need data:** `dbt build` must run first, with project 1's
  marts available. They fail loudly, not skip, when either is missing.
- **Out of scope by design:** questions by review date or delivery date
  (rule 1), and order counts by category or seller (rule 5).

## Verification

- `dbt build`: 30/30 (6 views, 24 tests). `mf validate-configs`: 0 errors,
  0 warnings, including the checks against the data.
- `pytest`: 22/22. Through MetricFlow, for 1 Jan 2017 – 31 Aug 2018: GMV
  R$13,541,712.78, 99,092 orders, AOV R$137.68, on-time 93.21%, cancellation
  1.19%, freight 16.57% of GMV, review score 4.0886, repeat rate 2.23%
  (95,764 customers), all equal to project 1's figures recomputed from its
  marts. On-time by month matches project 1's dashboard (87.6% Nov 2017,
  85.9% Feb 2018, 81.0% Mar 2018).
- **Negative tests:**
  - GMV changed to include freight: 6 tests failed (GMV, AOV, freight %).
  - A metric pointing at a missing column: `mf validate-configs` reported 2
    errors and exited 1, which fails CI.
  - SQLFluff failed an uppercase keyword (CP01).
  - Each was restored and passed again.
- **CI on PR #2:** both jobs passed.
  - The first run downloaded the CSVs from Kaggle (cache miss) and saved
    them to the cache.
  - Project 1's marts built in 128 s, with 160 passed and 1 warning: its
    known warn-level test `assert_order_payments_match_item_totals` (249
    orders), the same result as project 1's own deploy run.
  - Here: `dbt build` 30/30, `mf validate-configs` 0 errors, `pytest` 22/22.
  - The local marts came from a day-by-day replay and CI's from a single
    full replay. They give the same metric values, so the replay's result
    doesn't depend on how it was run.
