# 001 — Setup: read project 1's marts, lint with ruff

- **Status:** Accepted
- **Date:** 2026-11-29
- **Code:** [README.md](../../README.md),
  [pyproject.toml](../../pyproject.toml),
  [.pre-commit-config.yaml](../../.pre-commit-config.yaml),
  [.github/workflows/ci.yml](../../.github/workflows/ci.yml)

## Context

This project is a metrics layer, an MCP server and an eval harness on top of
the marts of [olist-analytics](https://github.com/c13mora/olist-analytics)
(project 1). Those marts are 8 tables (4 facts, 4 dimensions) in the
`main_marts` schema of project 1's DuckDB file; `fct_order_items` holds
112,650 rows after a full replay. Phase 0 had to decide how this repo gets
them, and set up the guard rails: Python env, lint, pre-commit and CI.

## 1. Read project 1's DuckDB file; don't rebuild the marts

Project 1 is built as it is (full replay, then `dbt build`), and this
project reads its DuckDB file, located by the `OLIST_DUCKDB_PATH`
environment variable. The README pins project 1 to a tag (`v1.0.0`), so a
later change there cannot silently change the numbers here.

This is how a metrics layer usually sits in a company: it consumes marts
that another team owns, instead of copying their logic.

| Alternative | Why not |
|---|---|
| Install olist-analytics as a dbt package from git | The metrics could `ref()` its models directly, but the raw tables still have to be filled by project 1's dlt loader, which is not part of the package. More coupling for little gain. |
| Copy the mart data into this repo | Data files are never committed (size, and the dataset's CC BY-NC-SA licence). |
| Rebuild the marts here | Duplicates project 1's models and tests; two copies drift. |

## 2. Python 3.13 and uv pinned everywhere

Python 3.13, as in project 1, pinned in `.python-version`. CI pins uv to
`0.12.10`, the version used locally, and the GitHub Actions to exact tags,
so other people's releases cannot break the build (a lesson from project 1).

## 3. Lint with ruff, run through pre-commit in CI

- **Python:** ruff for linting and formatting, with the default rules plus
  import order (`I`), bugbear (`B`) and pyupgrade (`UP`).
- **Hooks:** the standard pre-commit-hooks (whitespace, end of file, YAML,
  large files, private keys) plus ruff as a *local* hook that runs
  `uv run ruff`. Its version then comes from `uv.lock` only.
- **CI** runs `pre-commit run --all-files`, so a local commit and CI apply
  the same definition of "lint".
- **SQL:** SQLFluff comes in Phase 1, with the first SQL.

| Alternative | Why not |
|---|---|
| The `ruff-pre-commit` mirror repo | A second version pin to keep in sync with `uv.lock`. |
| flake8 + black + isort | Three tools for what ruff does alone. |
| SQLFluff now | There is no SQL yet; it would check nothing. |

## Consequences

- To run this project, someone must first build project 1. That takes a
  Kaggle download and a full replay, described in the README.
- DuckDB allows either one process that reads and writes a file, or several
  that only read it. Don't rebuild project 1 while this project has the file
  open.
- From Phase 1, CI must check out project 1 at its tag and build it, using
  the same `KAGGLE_API_TOKEN` secret as project 1.

## Verification

- `uv sync --locked` and `pre-commit run --all-files`: every hook passed.
  The ruff hooks were skipped, since there are no Python files yet.
- **Negative test:** a temporary file with an unused import, unformatted
  code and trailing whitespace failed `trailing-whitespace`, `ruff check`
  (F401, I001) and `ruff format`. The file was then removed.
- `git check-ignore` confirmed that `data/`, `*.duckdb`, `.env`, `.env.*`
  and key files are ignored, and that `.env.example` is not.
- Read project 1's DuckDB file read-only through `OLIST_DUCKDB_PATH`:
  8 tables in `main_marts`, 112,650 rows in `fct_order_items`. Project 1's
  `v1.0.0` tag points to its current `main` (`65d8df0`).
- CI on GitHub: the Lint job passed on the Phase 0 pull request (#1).
