# CLAUDE.md

Project-specific guidance for Claude Code. The shared workflow and standards
are in `../../CLAUDE.md`; this file only adds what is specific to this
project, and wins where the two disagree.

## Project overview

A business Q&A agent over the Olist e-commerce marts built in project 1
([olist-analytics](https://github.com/c13mora/olist-analytics)). A metrics
layer defines 8 governed metrics; an MCP server exposes them as tools; an
eval harness measures whether an agent using those tools answers business
questions more accurately than an LLM writing raw SQL. It shows how to put AI
over company data responsibly: semantics first, evals always. Plan and scope:
`docs/ROADMAP.md`.

Goals, in priority order:
1. Prove the thesis with a number: metrics-agent accuracy vs. raw
   text-to-SQL on 25–30 business questions, with a failure analysis.
2. Show production-grade practice: governed metric definitions, tests, CI,
   decision records.
3. Stay reproducible: anyone can clone and run it locally, for free (except
   the eval's LLM calls, under ~USD 10).

Audience: interviewers and hiring managers for Data Manager / Analytics
Engineering roles.

## Stack

| Layer | Tool |
|---|---|
| Python env | uv |
| Source data | Project 1's marts, read from its DuckDB file (`OLIST_DUCKDB_PATH`, schema `main_marts`); see decision 001 |
| Metrics layer | dbt Semantic Layer (MetricFlow) on DuckDB; fallback: YAML registry + Python compiler |
| Agent interface | MCP server, official Python SDK (`mcp`, `MCPServer`), stdio |
| Client | Claude Desktop / Claude Code |
| Evals | Python script, Anthropic API, Claude Haiku |
| CI/CD | GitHub Actions |

## Repository map

```
metrics/     semantic layer definitions
server/      MCP server: metrics_service.py (logic), app.py (MCP tools)
evals/       questions, gold SQL, context, harness, results (results.md)
data/        DuckDB files and raw data (gitignored, never commit)
docs/        ROADMAP.md, metrics.md and decision records (docs/decisions/)
```

## Common commands

```bash
uv sync                      # install Python dependencies
uv run pre-commit install    # once per clone
uv run pre-commit run --all-files   # lint, exactly as CI does

# From metrics/. mf needs DBT_PROFILES_DIR=. and, on Windows, PYTHONUTF8=1
# (its spinner crashes printing emoji otherwise).
uv run dbt build --profiles-dir .                        # views + tests
uv run mf validate-configs                               # semantic checks, incl. against the data
uv run mf list dimensions --metrics orders
uv run mf query --metrics orders --group-by metric_time__month

# From the repo root, after `dbt build`: metric and server tests
uv run pytest

# The MCP server over stdio (what Claude Desktop/Code start)
uv run python -m server.app

# Evals (paid API calls; needs ANTHROPIC_API_KEY). Writes evals/results.md;
# rerunning resumes and only runs what's missing. --budget-usd caps spend.
uv run python -m evals.run_evals --run full
uv run python -m evals.regrade --run full    # after a grader fix, no API calls
uv run python -m evals.build_context         # regenerate what variants A and C see
```

Claude Desktop runs the server in the background and it holds the DuckDB files
open: quit Desktop before `dbt build` or `pytest`, or they fail with "being
used by another process".

MetricFlow names a dimension after its *entity*, not its semantic model:
`order__customer_state`, `product__category`, `customer__first_order_state`;
a foreign entity is itself a group-by (`seller`). Order-level metrics can't
be split by product or seller (docs/metrics.md, rule 5); MetricFlow refuses.

## Data and domain notes

- Source: [Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
  on Kaggle, CC BY-NC-SA 4.0 (attribute it; non-commercial). Data reaches
  this project only through project 1's marts.
- Rules inherited from project 1 that every metric must respect:
  - A person is `customer_unique_id`; Olist issues a new `customer_id` per
    order.
  - "Returning" means an order on a *later day*; same-day second orders are
    split baskets, not repeats.
  - Delivery status comes from the delivery date, not the order status.
  - Timestamp anomalies are flagged in `fct_deliveries`, not removed.
- `docs/metrics.md` (Phase 1) is the contract for metric definitions. The
  metrics layer, the gold SQL and the README must all agree with it.

## Project-specific conventions

- **Eval integrity:** questions and gold answers are frozen and committed
  before either variant runs. Never change them after seeing results; if one
  is wrong, fix it in a separate commit with the reason, and rerun both
  variants.
- **Evals cost money, so they run manually, never in CI.** CI runs lint, the
  metric tests and the server's unit tests, with no LLM calls.
- `ANTHROPIC_API_KEY` comes from an environment variable only.
- Respect the "Out" list in `docs/ROADMAP.md`; check it before adding
  anything.
