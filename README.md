# olist-metrics-agent

> Work in progress. Plan and status: [docs/ROADMAP.md](docs/ROADMAP.md).

A business Q&A agent on top of a governed metrics layer, **proven with
evals**. Thesis: an LLM agent that queries governed metrics answers business
questions more accurately and consistently than an LLM writing raw SQL
against tables. This project measures that on 25–30 business questions.

It builds on the marts from
[olist-analytics](https://github.com/c13mora/olist-analytics) (project 1).

## Setup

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

Then, from the repo root, test every metric against known values and
hand-written SQL:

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

## Licence

Code: [MIT](LICENSE). Data: the
[Olist Brazilian E-Commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
by Olist, [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
No data is stored in this repository.
