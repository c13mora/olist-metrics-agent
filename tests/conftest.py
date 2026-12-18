"""Shared fixtures: one MetricFlow engine for the whole test session."""

import os
import pathlib
from collections.abc import Iterator

import pytest
from dbt_metricflow.cli.cli_configuration import CLIConfiguration

from server.app import create_server
from server.metrics_service import MetricsService, load_metricflow


@pytest.fixture(scope="session")
def mf_config() -> Iterator[CLIConfiguration]:
    """MetricFlow set up on the dbt project in metrics/, exactly as the server
    does it. Needs project 1's marts (OLIST_DUCKDB_PATH) and a prior
    `dbt build`, since queries run on the views that build creates."""
    previous_cwd = pathlib.Path.cwd()
    try:
        yield load_metricflow()
    finally:
        os.chdir(previous_cwd)


@pytest.fixture(scope="session")
def service(mf_config: CLIConfiguration) -> MetricsService:
    return MetricsService(mf_config)


@pytest.fixture(scope="session")
def server(service: MetricsService):
    return create_server(service)


@pytest.fixture
def anyio_backend() -> str:
    # The MCP client is async; anyio's pytest plugin (installed with mcp) runs
    # the tests marked @pytest.mark.anyio on asyncio.
    return "asyncio"
