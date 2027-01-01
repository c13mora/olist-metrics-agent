"""Run the eval: questions × variants × reps, graded by code.

    uv run python -m evals.run_evals --run pilot --questions s01,c02,t02 --reps 1
    uv run python -m evals.run_evals --run full

Each (question, variant, rep) is written as soon as it finishes, to
evals/runs/<run>/<variant>/results.jsonl, with its full transcript in
traces/<question>_rep<k>.json. Rerunning the same command skips what is done,
so a crash costs nothing. Attempts that fail outside the model's answer (API
error after retries, timeout, wrong model served) go to errors.jsonl instead,
never scored as a wrong answer.
"""

import argparse
import asyncio
import json
import os
import pathlib
from typing import Any

import anthropic
import duckdb
import yaml

from evals.agent import HarnessError, run_case
from evals.grading import grade
from evals.pricing import call_cost
from evals.report import write as write_report
from evals.variants import build_variants

EVALS = pathlib.Path(__file__).resolve().parent
MODEL = "claude-haiku-4-5"
CASE_TIMEOUT_S = 300


def load_questions() -> list[dict[str, Any]]:
    return yaml.safe_load((EVALS / "questions.yaml").read_text(encoding="utf-8"))[
        "questions"
    ]


def compute_gold(questions: list[dict[str, Any]]) -> dict[str, Any]:
    """Gold answers from the hand-written SQL, on project 1's marts."""
    con = duckdb.connect(os.environ["OLIST_DUCKDB_PATH"], read_only=True)
    gold: dict[str, Any] = {}
    for q in questions:
        if q["answer_type"] == "unanswerable":
            gold[q["id"]] = None
            continue
        rows = con.sql(
            (EVALS / "gold" / f"{q['id']}.sql").read_text(encoding="utf-8")
        ).fetchall()
        gold[q["id"]] = (
            float(rows[0][0]) if q["answer_type"] == "number" else [r[0] for r in rows]
        )
    con.close()
    return gold


def done_keys(path: pathlib.Path) -> set[tuple[str, int]]:
    if not path.exists():
        return set()
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    ]
    return {(r["question_id"], r["rep"]) for r in rows}


def append(path: pathlib.Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--run", default="full", help="run name: the folder under evals/runs/"
    )
    parser.add_argument("--variants", default="A,B,C")
    parser.add_argument(
        "--questions", default="", help="comma-separated ids; default all"
    )
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument(
        "--budget-usd",
        type=float,
        default=6.0,
        help="stop starting new cases once this much has been spent in this run",
    )
    args = parser.parse_args()

    questions = load_questions()
    if args.questions:
        wanted = args.questions.split(",")
        unknown = set(wanted) - {q["id"] for q in questions}
        if unknown:
            raise SystemExit(f"Unknown question ids: {sorted(unknown)}")
        questions = [q for q in questions if q["id"] in wanted]
    gold = compute_gold(questions)
    variants = await build_variants(args.variants.split(","))
    # Our own backoff in agent.py counts retries; the SDK's would hide them.
    client = anthropic.AsyncAnthropic(max_retries=0)
    semaphore = asyncio.Semaphore(args.concurrency)

    jobs = []
    for name, variant in variants.items():
        out = EVALS / "runs" / args.run / name
        (out / "traces").mkdir(parents=True, exist_ok=True)
        done = done_keys(out / "results.jsonl")
        for q in questions:
            for rep in range(args.reps):
                if (q["id"], rep) not in done:
                    jobs.append((variant, q, rep, out))

    spent = {"usd": 0.0, "skipped": 0}

    async def run_one(variant, q, rep, out) -> None:
        async with semaphore:
            key = {"question_id": q["id"], "rep": rep, "variant": variant.name}
            if spent["usd"] >= args.budget_usd:
                # Not written anywhere, so rerunning the command resumes here.
                spent["skipped"] += 1
                return
            try:
                case = await asyncio.wait_for(
                    run_case(client, variant, q["question"], args.model), CASE_TIMEOUT_S
                )
            except TimeoutError:
                append(out / "errors.jsonl", key | {"kind": "timeout"})
                return
            except HarnessError as error:
                spent["usd"] += sum(call_cost(c) for c in error.calls)
                append(
                    out / "errors.jsonl",
                    key
                    | {"kind": error.kind, "message": str(error), "calls": error.calls},
                )
                return
            graded = (
                grade(q, gold[q["id"]], case["answer"])
                if case["status"] == "ok"
                else {"correct": False, "reason": case["status"]}
            )
            spent["usd"] += sum(call_cost(c) for c in case["calls"])
            trace = case.pop("trace")
            (out / "traces" / f"{q['id']}_rep{rep}.json").write_text(
                json.dumps(trace, indent=2), encoding="utf-8"
            )
            append(
                out / "results.jsonl",
                key
                | {"category": q["category"], "gold": gold[q["id"]]}
                | case
                | graded,
            )
            mark = "ok " if graded["correct"] else "MISS"
            print(
                f"{mark} {variant.name} {q['id']} rep{rep}: {graded['reason']}",
                flush=True,
            )

    print(f"{len(jobs)} cases to run on {args.model}")
    await asyncio.gather(*(run_one(*job) for job in jobs))
    print(f"spent ${spent['usd']:.2f} this run", flush=True)
    if spent["skipped"]:
        print(
            f"budget of ${args.budget_usd:.2f} reached: {spent['skipped']} cases not run;"
            " rerun the same command to continue"
        )
    print(f"wrote {write_report(args.run)}")


if __name__ == "__main__":
    asyncio.run(main())
