"""The three agents under test. They share one prompt shell, one agent loop and
the `submit_answer` tool; only the data tools and their context differ.

- A, raw text-to-SQL: `run_sql` on project 1's marts, plus their schema and
  dbt column descriptions (evals/context/mart_schema.md).
- B, metrics agent: only the MCP server's tools, through the real server.
- C, raw SQL plus definitions: A, plus the rules of docs/metrics.md without
  its numbers (evals/context/metric_definitions.md).
"""

import datetime
import json
import os
import pathlib
from decimal import Decimal
from typing import Any

import duckdb
from mcp import Client

from server.app import INSTRUCTIONS, create_server
from server.metrics_service import MetricsService, load_metricflow

CONTEXT = pathlib.Path(__file__).resolve().parent / "context"
SQL_MAX_ROWS = 100

SHELL = """\
You are a data analyst answering a business question about Olist, a Brazilian
e-commerce marketplace (orders from September 2016 to October 2018; money in
Brazilian reais, R$).

Find the answer in the data with your tools; don't answer from memory. When you
have it, call submit_answer exactly once:
- for a single number, set value and unit (a percentage as percent: 12.5 for
  12.5%);
- for a list ("which three ..."), set ranking, in order;
- if the available data can't answer the question, set answerable to false
  and say why.
Don't ask clarifying questions. If the question is ambiguous, choose the most
reasonable interpretation and state it in the explanation.

{context}"""

SUBMIT_ANSWER = {
    "name": "submit_answer",
    "description": "Submit the final answer to the question. Call it exactly once, at the end.",
    "input_schema": {
        "type": "object",
        "properties": {
            "answerable": {
                "type": "boolean",
                "description": "False if the available data can't answer the question.",
            },
            "value": {
                "type": "number",
                "description": "The answer, for a single-number question.",
            },
            "unit": {
                "type": "string",
                "enum": [
                    "BRL",
                    "count",
                    "percent",
                    "fraction",
                    "percentage_points",
                    "score",
                    "other",
                ],
                "description": "Unit of value. Prefer percent (0-100) for percentages.",
            },
            "ranking": {
                "type": "array",
                "items": {"type": "string"},
                "description": "The answer, for a list question, in order.",
            },
            "explanation": {
                "type": "string",
                "description": "One or two sentences: how the answer was derived, and any interpretation chosen.",
            },
        },
        "required": ["answerable", "explanation"],
    },
}


def _json(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime.date | datetime.datetime):
        return value.isoformat()
    return value


class Variant:
    name: str
    system: str
    tools: list[dict[str, Any]]

    async def call(self, tool: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        """Run a data tool; returns (result text, is_error)."""
        raise NotImplementedError


class RawSQL(Variant):
    def __init__(self, name: str, with_definitions: bool) -> None:
        self.name = name
        context = "Query the data with run_sql (DuckDB SQL, read-only).\n\n" + (
            CONTEXT / "mart_schema.md"
        ).read_text(encoding="utf-8")
        if with_definitions:
            context += "\n\n" + (CONTEXT / "metric_definitions.md").read_text(
                encoding="utf-8"
            )
        self.system = SHELL.format(context=context)
        self.tools = [
            {
                "name": "run_sql",
                "description": (
                    "Run one read-only DuckDB SQL query on the Olist marts and get the rows "
                    f"back as JSON (at most {SQL_MAX_ROWS})."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "The SQL query."}
                    },
                    "required": ["query"],
                },
            },
            SUBMIT_ANSWER,
        ]
        # Read-only, and no file access: the agent must not be able to read
        # evals/gold/ (or anything else on disk) through SQL.
        self._con = duckdb.connect(
            os.environ["OLIST_DUCKDB_PATH"],
            read_only=True,
            config={"enable_external_access": False},
        )

    async def call(self, tool: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        if tool != "run_sql":
            return f"Unknown tool {tool!r}.", True
        try:
            cursor = self._con.execute(str(arguments.get("query", "")))
            columns = [c[0] for c in cursor.description or []]
            rows = cursor.fetchmany(SQL_MAX_ROWS + 1)
        except duckdb.Error as error:
            return f"{type(error).__name__}: {error}", True
        result: dict[str, Any] = {
            "columns": columns,
            "rows": [[_json(v) for v in row] for row in rows[:SQL_MAX_ROWS]],
        }
        if len(rows) > SQL_MAX_ROWS:
            result["note"] = (
                f"More than {SQL_MAX_ROWS} rows; only the first {SQL_MAX_ROWS} are shown."
            )
        return json.dumps(result), False


class MetricsAgent(Variant):
    """Calls the real MCP server in memory, through an MCP client, so the eval
    measures the server as built: same tools, schemas, validation and errors."""

    def __init__(self, service: MetricsService) -> None:
        self.name = "B"
        self.system = SHELL.format(
            context="Query the data only through the metrics tools.\n\n" + INSTRUCTIONS
        )
        self._server = create_server(service)
        self.tools = []

    async def start(self) -> None:
        async with Client(self._server) as client:
            listed = await client.list_tools()
        self.tools = [
            {
                "name": t.name,
                "description": t.description or "",
                "input_schema": t.input_schema,
            }
            for t in sorted(listed.tools, key=lambda t: t.name)
        ] + [SUBMIT_ANSWER]

    async def call(self, tool: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        async with Client(self._server) as client:
            result = await client.call_tool(tool, arguments)
        if result.structured_content is not None and not result.is_error:
            return json.dumps(result.structured_content), False
        text = "\n".join(getattr(block, "text", "") for block in result.content)
        return text, bool(result.is_error)


async def build_variants(names: list[str]) -> dict[str, Variant]:
    variants: dict[str, Variant] = {}
    for name in names:
        if name == "A":
            variants[name] = RawSQL("A", with_definitions=False)
        elif name == "C":
            variants[name] = RawSQL("C", with_definitions=True)
        elif name == "B":
            agent = MetricsAgent(MetricsService(load_metricflow()))
            await agent.start()
            variants[name] = agent
        else:
            raise ValueError(f"Unknown variant {name!r}; use A, B or C.")
    return variants
