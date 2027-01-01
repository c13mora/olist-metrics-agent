"""Write the context files the raw-SQL variants get, in evals/context/.

- mart_schema.md (variants A and C): what an analyst would have on day one,
  every mart's description and its columns (name, type, description), from
  project 1's dbt YAML at the pinned tag, with types read from the DuckDB file.
- metric_definitions.md (variant C only): the rules of docs/metrics.md without
  its numbers. The "size of the effect" column and the reconciliation figures
  are data, and one of them is a question's answer.

Both are committed, so the prompts are frozen and reviewable like the questions.

    uv run python -m evals.build_context [path/to/olist-analytics]
"""

import os
import pathlib
import re
import sys

import duckdb
import yaml

CONTEXT = pathlib.Path(__file__).parent / "context"
OUT = CONTEXT / "mart_schema.md"
METRICS_DOC = pathlib.Path(__file__).parent.parent / "docs" / "metrics.md"
# Facts first, in the order an analyst meets them; dim_date is a spine that
# no question needs, so it is left out to keep the prompt short.
TABLES = [
    "fct_order_items",
    "fct_deliveries",
    "fct_payments",
    "fct_reviews",
    "dim_customers",
    "dim_products",
    "dim_sellers",
]


def project_1_root(duckdb_path: pathlib.Path) -> pathlib.Path:
    # olist-analytics/data/olist.duckdb -> olist-analytics/
    return duckdb_path.resolve().parent.parent


def load_doc_blocks(root: pathlib.Path) -> dict[str, str]:
    # Column descriptions reuse shared text with {{ doc('name') }}; the text
    # lives in {% docs name %} ... {% enddocs %} blocks in the models' .md files.
    blocks = {}
    for path in root.glob("dbt/models/**/*.md"):
        text = path.read_text(encoding="utf-8")
        for name, body in re.findall(
            r"{%\s*docs\s+(\w+)\s*%}(.*?){%\s*enddocs\s*%}", text, re.DOTALL
        ):
            blocks[name] = " ".join(body.split())
    return blocks


def resolve(description: str, blocks: dict[str, str]) -> str:
    def lookup(match: re.Match) -> str:
        return blocks[match.group(1)]

    return " ".join(re.sub(r"{{\s*doc\('(\w+)'\)\s*}}", lookup, description).split())


def definitions_only(markdown: str) -> str:
    """docs/metrics.md from its rules up to, not including, the reconciliation,
    with the last column (the size of each effect) dropped from the table of
    ambiguous cases."""
    body = markdown[markdown.index("## Rules") : markdown.index("## Reconciliation")]
    lines = []
    in_cases = False
    for line in body.splitlines():
        if line.startswith("## "):
            in_cases = line.startswith("## Ambiguous cases")
        if in_cases and line.startswith("|") and set(line.strip()) <= set("|-: "):
            line = "|---|---|---|"
        elif in_cases and line.startswith("|"):
            cells = line.strip().strip("|").split(" | ")
            line = "| " + " | ".join(cell.strip() for cell in cells[:3]) + " |"
        lines.append(line)
    return "# Official metric definitions\n\n" + "\n".join(lines).strip() + "\n"


def main() -> None:
    duckdb_path = pathlib.Path(os.environ["OLIST_DUCKDB_PATH"])
    root = (
        pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else project_1_root(duckdb_path)
    )

    docs = {}
    for path in sorted(root.glob("dbt/models/marts/*/_*__models.yml")):
        for model in yaml.safe_load(path.read_text(encoding="utf-8"))["models"]:
            docs[model["name"]] = model

    blocks = load_doc_blocks(root)
    con = duckdb.connect(str(duckdb_path), read_only=True)
    lines = [
        "# Olist marts: schema",
        "",
        "DuckDB database, schema `main_marts`. Reference tables as",
        "`main_marts.<table>`. Money is in Brazilian reais (R$).",
        "",
    ]
    for table in TABLES:
        model = docs[table]
        types = dict(
            con.execute(
                "select column_name, data_type from information_schema.columns"
                " where table_schema = 'main_marts' and table_name = ?"
                " order by ordinal_position",
                [table],
            ).fetchall()
        )
        lines += [
            f"## main_marts.{table}",
            "",
            resolve(model["description"], blocks),
            "",
        ]
        lines += ["| column | type | description |", "|---|---|---|"]
        for column in model["columns"]:
            description = resolve(column.get("description") or "", blocks)
            lines.append(
                f"| {column['name']} | {types[column['name']]} | {description} |"
            )
        missing = set(types) - {c["name"] for c in model["columns"]}
        assert not missing, f"{table}: undocumented columns {missing}"
        lines.append("")

    CONTEXT.mkdir(exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} ({len(TABLES)} tables)")
    definitions = CONTEXT / "metric_definitions.md"
    text = definitions_only(METRICS_DOC.read_text(encoding="utf-8"))
    definitions.write_text(text, encoding="utf-8")
    print(f"wrote {definitions}")


if __name__ == "__main__":
    main()
