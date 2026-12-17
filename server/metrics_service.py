"""Governed access to the metrics layer: the logic behind the MCP tools.

Kept apart from the MCP wiring (app.py) so it is plain Python, testable
without a client. The agent only ever sees what this module exposes:

- metrics tagged `meta: {agent: true}` in the dbt YAML, not the building blocks;
- one time axis, the order's purchase date, chosen by `grain` (docs/metrics.md,
  rule 1), so the other time dimensions are hidden;
- categorical dimensions, plus `seller` where a metric can be split by it.

Every name the agent sends is checked here, and a wrong one gets an error that
lists the valid options, so the agent can correct itself.
"""

import datetime
import difflib
import os
import pathlib
from decimal import Decimal
from typing import Any

from dbt_metricflow.cli.cli_configuration import CLIConfiguration
from metricflow.engine.metricflow_engine import MetricFlowQueryRequest

METRICS_DIR = pathlib.Path(__file__).resolve().parent.parent / "metrics"

GRAINS = ("day", "week", "month", "quarter", "year")
# Entities the agent may group by. `order`, `order_item` and `product` would
# return one row per id, which answers no business question.
ENTITY_GROUP_BYS = ("seller",)
MAX_ROWS = 500
# Above this many valid values, an error shows examples instead of all of them.
MAX_LISTED_VALUES = 30


class MetricsError(ValueError):
    """A request the metrics layer can't answer; the message says why."""


def load_metricflow(metrics_dir: pathlib.Path = METRICS_DIR) -> CLIConfiguration:
    """MetricFlow set up on the dbt project, as `mf` would be.

    Changes the working directory to metrics/: the profile's database path is
    relative to it, as for dbt and mf (decision 002).
    """
    if "OLIST_DUCKDB_PATH" not in os.environ:
        raise RuntimeError(
            "OLIST_DUCKDB_PATH is not set: build project 1 first (README)."
        )
    if not (metrics_dir / "target" / "semantic_manifest.json").exists():
        raise RuntimeError("No semantic manifest: run `dbt build` in metrics/ first.")
    os.chdir(metrics_dir)
    config = CLIConfiguration()
    config.setup(dbt_profiles_path=metrics_dir, dbt_project_path=metrics_dir)
    return config


def _json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    return value


def _parse_date(name: str, value: str | None) -> datetime.datetime | None:
    if value is None:
        return None
    try:
        return datetime.datetime.fromisoformat(value)
    except ValueError:
        raise MetricsError(
            f"{name} must be a date like 2017-01-31, got {value!r}."
        ) from None


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


class MetricsService:
    def __init__(self, config: CLIConfiguration) -> None:
        self._mf = config.mf
        self._metrics = {
            metric.name: metric
            for metric in self._mf.list_metrics()
            if (metric.config and metric.config.meta or {}).get("agent")
        }
        self._values: dict[tuple[str, str], list[str]] = {}

    # --- what the agent can ask for -----------------------------------------

    def list_metrics(self) -> list[dict[str, str]]:
        return [
            {
                "name": name,
                "label": metric.label or name,
                "description": metric.description or "",
            }
            for name, metric in sorted(self._metrics.items())
        ]

    def describe_metric(self, name: str) -> dict[str, Any]:
        metric = self._get_metric(name)
        return {
            "name": name,
            "label": metric.label or name,
            "description": metric.description or "",
            "dimensions": self._dimensions(name),
            "grains": list(GRAINS),
            "time_axis": "The date the order was placed (for customers: their first order).",
        }

    def query_metric(
        self,
        metric: str,
        dimensions: list[str] | None = None,
        filters: dict[str, str | list[str]] | None = None,
        grain: str | None = None,
        start: str | None = None,
        end: str | None = None,
        order_by: list[str] | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        self._get_metric(metric)
        dimensions = list(dimensions or [])
        filters = dict(filters or {})
        allowed = {d["name"] for d in self._dimensions(metric)}

        for name in [*dimensions, *filters]:
            if name not in allowed:
                raise MetricsError(
                    f"Unknown dimension {name!r} for {metric!r}. "
                    f"Available: {', '.join(sorted(allowed))}."
                )
        if grain is not None and grain not in GRAINS:
            raise MetricsError(
                f"Unknown grain {grain!r}. Use one of: {', '.join(GRAINS)}."
            )

        start_at = _parse_date("start", start)
        end_at = _parse_date("end", end)
        if start_at and end_at and start_at > end_at:
            raise MetricsError(f"start ({start}) is after end ({end}).")
        if limit is not None and limit < 1:
            raise MetricsError(f"limit must be 1 or more, got {limit}.")

        group_by = list(dimensions)
        if grain is not None:
            group_by.insert(0, f"metric_time__{grain}")

        columns = [*group_by, metric]
        if order_by is None and grain is not None:
            # A time series reads in date order unless asked otherwise.
            order_by = [f"metric_time__{grain}"]
        for name in order_by or []:
            if name.removeprefix("-") not in columns:
                raise MetricsError(
                    f"Can't order by {name!r}: not in the result. "
                    f"Use one of: {', '.join(columns)} (prefix '-' for descending)."
                )

        where = [
            self._where_clause(name, self._resolve_values(metric, name, value))
            for name, value in filters.items()
        ]
        request = MetricFlowQueryRequest.create(
            metric_names=[metric],
            group_by_names=group_by,
            where_constraints=where or None,
            time_constraint_start=start_at,
            time_constraint_end=end_at,
            order_by_names=list(order_by or []) or None,
            limit=limit,
        )
        table = self._mf.query(mf_request=request).result_df
        if table.row_count > MAX_ROWS:
            raise MetricsError(
                f"The result has {table.row_count} rows, more than {MAX_ROWS}. "
                "Add filters, a coarser grain, or order_by with a limit."
            )
        rows = [
            {
                column: _json_value(value)
                for column, value in zip(table.column_names, row, strict=True)
            }
            for row in table.rows
        ]
        return {"metric": metric, "columns": list(table.column_names), "rows": rows}

    # --- helpers --------------------------------------------------------------

    def _get_metric(self, name: str) -> Any:
        if name not in self._metrics:
            raise MetricsError(
                f"Unknown metric {name!r}. Available: {', '.join(sorted(self._metrics))}."
            )
        return self._metrics[name]

    def _dimensions(self, metric: str) -> list[dict[str, str]]:
        dimensions = [
            {"name": d.granularity_free_dunder_name, "description": d.description or ""}
            for d in self._mf.simple_dimensions_for_metrics([metric])
            if d.type.value == "categorical"
        ]
        entities = {e.name for e in self._mf.entities_for_metrics([metric])}
        dimensions += [
            {"name": name, "description": f"The {name}'s id."}
            for name in ENTITY_GROUP_BYS
            if name in entities
        ]
        return sorted(dimensions, key=lambda d: d["name"])

    def _allowed_values(self, metric: str, name: str) -> list[str]:
        key = (metric, name)
        if key not in self._values:
            if name in ENTITY_GROUP_BYS:
                # MetricFlow won't list an entity's values directly; grouping
                # the metric by it gives every id that has data.
                request = MetricFlowQueryRequest.create(
                    metric_names=[metric], group_by_names=[name]
                )
                table = self._mf.query(mf_request=request).result_df
                values = [str(row[0]) for row in table.rows]
            else:
                values = self._mf.get_dimension_values([metric], name)
            self._values[key] = sorted(values)
        return self._values[key]

    def _resolve_values(
        self, metric: str, name: str, value: str | list[str]
    ) -> list[str]:
        """The filter's values as stored in the data.

        A value that differs only in case ("sp", "true") is corrected. Any other
        unknown value is an error: filtering on it would silently match nothing.
        """
        values = [value] if isinstance(value, str) else list(value)
        if not values:
            raise MetricsError(f"Filter on {name!r} has no values.")
        allowed = self._allowed_values(metric, name)
        by_lower = {v.lower(): v for v in allowed}
        resolved, unknown = [], []
        for v in map(str, values):
            match = v if v in allowed else by_lower.get(v.lower())
            (resolved if match else unknown).append(match or v)
        if unknown:
            message = f"Unknown value(s) {unknown} for {name!r}."
            close = difflib.get_close_matches(unknown[0], allowed, n=3, cutoff=0.6)
            if close:
                message += f" Did you mean: {', '.join(close)}?"
            if len(allowed) <= MAX_LISTED_VALUES:
                message += f" Valid values: {', '.join(allowed)}."
            else:
                examples = ", ".join(allowed[:10])
                message += f" {len(allowed)} valid values, e.g. {examples}."
            raise MetricsError(message)
        return resolved

    @staticmethod
    def _where_clause(name: str, values: list[str]) -> str:
        # Entities are referenced with Entity(), dimensions with Dimension().
        kind = "Entity" if name in ENTITY_GROUP_BYS else "Dimension"
        literals = ", ".join(_sql_literal(v) for v in values)
        return f"{{{{ {kind}('{name}') }}}} in ({literals})"
