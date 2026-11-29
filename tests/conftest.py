"""Shared fixtures: one MetricFlow engine for the whole test session."""

import os
import pathlib
from collections.abc import Iterator

import pytest
from dbt_metricflow.cli.cli_configuration import CLIConfiguration

METRICS_DIR = pathlib.Path(__file__).resolve().parent.parent / "metrics"


@pytest.fixture(scope="session")
def mf_config() -> Iterator[CLIConfiguration]:
    """MetricFlow set up on the dbt project in metrics/.

    Needs project 1's marts (OLIST_DUCKDB_PATH) and a prior `dbt build`, since
    queries run on the views that build creates.
    """
    if "OLIST_DUCKDB_PATH" not in os.environ:
        pytest.fail("OLIST_DUCKDB_PATH is not set: build project 1 first (README).")
    if not (METRICS_DIR / "target" / "semantic_manifest.json").exists():
        pytest.fail("No semantic manifest: run `dbt build` in metrics/ first.")

    # The profile's database path is relative to the working directory, as for
    # dbt and mf, which always run from metrics/.
    previous_cwd = pathlib.Path.cwd()
    os.chdir(METRICS_DIR)
    try:
        config = CLIConfiguration()
        config.setup(dbt_profiles_path=METRICS_DIR, dbt_project_path=METRICS_DIR)
        yield config
    finally:
        os.chdir(previous_cwd)
