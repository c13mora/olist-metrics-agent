# olist-metrics-agent

**Does an AI agent answer business questions better when it queries governed
metrics instead of writing SQL against tables?** This project builds both and
measures them. On 30 business questions about a Brazilian e-commerce
marketplace, asked three times each:

| Agent | Correct | 95% interval |
|---|---|---|
| **Metrics agent** (governed metrics through an MCP server) | **99%** (89/90) | 97–100% |
| Raw SQL with the metric definitions in its prompt | 97% (87/90) | 91–100% |
| Raw text-to-SQL (schema and column docs) | 54% (49/90) | 37–72% |

Same model (Claude Haiku 4.5), same prompt, same agent loop; only the tools
differ. The metrics agent beats raw SQL by **44 points** (95% interval +27 to
+62). **Most of the gain comes from the definitions themselves:** raw SQL given
them in writing gets close, but only the metrics agent applies them every time
(100% on the definition traps, against 90%).

It builds on the marts of [olist-analytics](https://github.com/c13mora/olist-analytics)
(project 1), the pipeline that turns the Olist dataset into a tested dbt
project.

## The problem

Ask an LLM "what was revenue in 2017?" against a data warehouse and it will
write a plausible query and return a confident number. Whether that number is
*the company's* number depends on definitions the tables don't carry: does
revenue include freight? Is a cancellation rate "canceled" or also
"unavailable"? Is a second order on the same day a returning customer? Those
answers live in people's heads and slide decks, so each query decides them
afresh.

A semantic layer writes them down once, as code. The thesis here: an agent
that can only ask for governed metrics can't get those choices wrong, and the
claim should be proven with evals, not assumed.

## How it works

```mermaid
flowchart LR
    subgraph p1["olist-analytics (project 1)"]
        csv["Olist CSVs<br/>(Kaggle)"] --> marts[("DuckDB marts<br/>facts and dimensions")]
    end
    marts -->|"attached read-only"| dbt["dbt + MetricFlow<br/>10 governed metrics"]
    dbt --> mcp["MCP server<br/>list / describe / query"]
    mcp --> desktop["Claude Desktop"]
    subgraph evals["Evals: 30 questions × 3 runs"]
        a["A: raw SQL"]
        b["B: metrics agent"]
        c["C: raw SQL + definitions"]
    end
    marts -.->|run_sql| a
    marts -.->|run_sql| c
    mcp -.-> b
    a & b & c --> grade["graded by code<br/>against hand-written SQL"]
```

1. **Metric definitions as a contract** ([docs/metrics.md](docs/metrics.md)):
   GMV, orders, AOV, on-time delivery, cancellation, repeat customers and the
   rest, with the rules for every ambiguous case, agreed before any code.
2. **Metrics layer** (`metrics/`): dbt views over project 1's marts and
   MetricFlow semantic models on dbt 1.12's current spec. Tests reconcile the
   metrics with project 1's published figures and, month by month, with
   hand-written SQL.
3. **MCP server** (`server/`): three tools and 10 metrics for the agent. Every metric,
   dimension and filter value is checked, and a wrong one gets an error that
   lists the valid options; order counts can't be split by product category
   the wrong way.
4. **Evals** (`evals/`): three agents on the same questions, graded by code
   against gold answers written in SQL and frozen before the first run.

## What the evals found

Full results: [evals/results.md](evals/results.md). How the eval was built and
checked: [decision record 004](docs/decisions/004-evals.md).

| Question type | Raw SQL | Raw SQL + definitions | Metrics agent |
|---|---|---|---|
| Simple lookups | 53% | 100% | 100% |
| Comparisons | 60% | 100% | 97% |
| Definition traps | 50% | 90% | **100%** |
| Right on every run (of 30 questions) | 16 | 28 | **29** |

- **One undefined term caused most raw-SQL errors.** 29 of its 41 misses
  computed GMV with freight (project 1 has a `total_item_value` column, price
  plus freight) or with payments. Asked "What was Olist's total GMV in 2017?",
  it ran `SUM(total_item_value)` and answered R$7.14M; the governed answer is
  R$6.16M. That one choice spread to every GMV, revenue, AOV, growth and share
  question. The other 12 misses are the classic traps: cancellations without
  "unavailable" (0.59% instead of 1.60%), same-day repeat orders, on-time rates
  over all orders instead of delivered ones.
- **Writing definitions down is most of the fix; enforcing them is the rest.**
  With the rules in its prompt, raw SQL matches the metrics agent wherever
  there is no trap, but it still counted same-day orders as repeat customers
  in 2 of 3 runs. The metrics agent can't break a rule that is built into the
  metric.
- **The metrics agent's only miss was arithmetic:** it fetched the right two
  figures and divided them in its head (274.1% instead of 274.3%).
- **The difference between the two best agents (+2 points, −2 to +8) is within
  noise** at 30 questions.
- **The whole run cost USD 2.50** (270 cases), measured from the API's usage
  figures.

In a Claude Desktop demo, the metrics agent answered 5 of 5 questions
correctly, and showed why a hidden metric should be exposed
([transcripts](docs/demo-transcripts.md)).

## One business insight

Queried through the metrics layer, January 2017 to August 2018: across the 12
states with at least 1,000 orders (93.5% of all orders), **on-time delivery
and review scores move together** (correlation 0.94). **Rio de Janeiro**, the
second-largest market with 12,792 orders, delivers 87.9% of orders on time and
averages 3.88 stars; São Paulo, 95.5% and 4.18. A correlation across states
isn't proof of cause, but it matches project 1's order-level finding that late
orders get worse reviews: fixing delivery in Rio is the likeliest lever on
satisfaction in Olist's second market.

## What it demonstrates

| Practice | Where |
|---|---|
| Governed metric definitions written before code, with the ambiguous cases decided | [docs/metrics.md](docs/metrics.md) |
| A semantic layer on dbt 1.12's current MetricFlow spec, reconciled with the source project | [decision 002](docs/decisions/002-metrics-layer.md) |
| A test that caught a silent error: filtered ratio inputs turned "0% canceled" into "no data" | [decision 002](docs/decisions/002-metrics-layer.md) |
| An agent interface that validates every request and explains its errors | [decision 003](docs/decisions/003-mcp-server.md) |
| Changing the design from evidence: a hidden metric exposed after the demo showed the agent rebuilding it | [decision 003](docs/decisions/003-mcp-server.md) |
| An eval built to be trusted: frozen questions, gold answers cross-checked, leak and lockdown tests, plumbing kept apart from wrong answers | [decision 004](docs/decisions/004-evals.md) |
| Reporting results honestly, including a grader fix and a difference too small to claim | [decision 004](docs/decisions/004-evals.md) |
| Reproducible setup and CI on real data, pinned versions | [decision 001](docs/decisions/001-setup.md) |

78 tests run in CI on marts rebuilt from the Kaggle data, with no LLM calls.

## Run it locally

Requires [uv](https://docs.astral.sh/uv/) and git.

### 1. Build project 1's marts

This project reads the marts of olist-analytics; it does not rebuild them.
Clone that repo at a pinned version and follow "Run it locally", steps 1–3,
in its README to install it, download the Olist data from Kaggle and build it:

```bash
git clone --branch v1.0.0 https://github.com/c13mora/olist-analytics.git
cd olist-analytics
uv sync
# download the CSVs into data/raw/ (see its README), then:
uv run python ingestion/replay.py --reset
uv run python ingestion/replay.py --days 700   # replay to the end of the data
cd dbt
uv run dbt deps --profiles-dir .
uv run dbt build --profiles-dir .
```

The marts land in the `main_marts` schema of `olist-analytics/data/olist.duckdb`.

### 2. Point this project at them

Set `OLIST_DUCKDB_PATH` to the full path of that file. PowerShell:

```powershell
setx OLIST_DUCKDB_PATH "C:\path\to\olist-analytics\data\olist.duckdb"
```

Git Bash / macOS / Linux: `export OLIST_DUCKDB_PATH=/path/to/olist-analytics/data/olist.duckdb`.

### 3. Install

```bash
uv sync
uv run pre-commit install
```

### 4. Build and query the metrics

MetricFlow's `mf` CLI needs two more environment variables: `DBT_PROFILES_DIR=.`
(the profile lives in `metrics/`) and, on Windows only, `PYTHONUTF8=1`.
PowerShell, for the current session:

```powershell
$env:DBT_PROFILES_DIR = "."; $env:PYTHONUTF8 = "1"
```

Then, from `metrics/`:

```bash
uv run dbt build --profiles-dir .
uv run mf validate-configs
uv run mf query --metrics orders --group-by metric_time__month
```

Then, from the repo root, run every test (metrics, server, eval harness; no
API calls):

```bash
uv run pytest
```

### 5. Ask questions from Claude Desktop

The MCP server exposes the metrics as three tools (`list_metrics`,
`describe_metric`, `query_metric`). In Claude Desktop, open **Settings →
Developer → Edit Config** and add an entry under `mcpServers`, keeping any
servers already there:

```json
"olist-metrics": {
  "command": "C:\\path\\to\\uv.exe",
  "args": ["run", "--directory", "C:\\path\\to\\olist-metrics-agent", "python", "-m", "server.app"],
  "env": {
    "OLIST_DUCKDB_PATH": "C:\\path\\to\\olist-analytics\\data\\olist.duckdb",
    "PYTHONUTF8": "1"
  }
}
```

- `command` is the full path to uv (`(Get-Command uv).Source` in PowerShell;
  `which uv` on macOS/Linux): Desktop doesn't use your shell's `PATH`.
- `env` is needed because the server doesn't inherit your environment
  variables.
- Restart Claude Desktop completely (quit it from the system tray).

**Quit Claude Desktop before `dbt build` or `pytest`.** While it runs, the
server holds the DuckDB files open, and DuckDB allows only one process to
write a file; the build fails with "being used by another process".

### 6. Rerun the evals (optional, paid)

Needs an Anthropic API key in `ANTHROPIC_API_KEY`. The full run is 270 cases on
Claude Haiku 4.5, about USD 2.50; `--budget-usd` stops it at a limit, and
rerunning the same command resumes where it stopped.

```bash
uv run python -m evals.run_evals --run full      # writes evals/results.md
```

## Next steps

- **Rerun on a stronger model** (Claude Sonnet 5): does governance matter less
  when the model is better at SQL?
- **More questions, especially traps,** to tell the two best agents apart; at
  30 questions their difference is within noise.
- **Clarify the answer format** for single labels, and give the metrics agent
  a way to compute ratios instead of dividing in its head. Both mean rerunning
  every variant.
- **Friendlier dimension names** (`customer_state` rather than
  `order__customer_state`), if a larger eval shows the current ones cause
  mistakes.

## Project docs

- [docs/ROADMAP.md](docs/ROADMAP.md): plan and status
- [docs/metrics.md](docs/metrics.md): metric definitions
- [docs/decisions/](docs/decisions/): one decision record per phase
- [evals/results.md](evals/results.md): the eval report

## Licence

Code: [MIT](LICENSE). Data: the
[Olist Brazilian E-Commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
by Olist, [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
No data is stored in this repository; the committed eval results hold only
answers and aggregate figures.
