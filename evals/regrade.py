"""Re-grade a run's stored answers with the current grader, without new API calls.

    uv run python -m evals.regrade --run full

Grading is deterministic, so a grader fix can be applied to answers already
collected, the same way for every variant. Each row whose grade changes keeps
its first grade under `graded_before`, and the report lists those changes, so
a fix can't quietly move the headline.
"""

import argparse
import json

from evals.grading import grade
from evals.report import EVALS, VARIANTS
from evals.report import write as write_report
from evals.run_evals import load_questions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", default="full")
    run = parser.parse_args().run
    questions = {q["id"]: q for q in load_questions()}

    for variant in VARIANTS:
        path = EVALS / "runs" / run / variant / "results.jsonl"
        if not path.exists():
            continue
        rows = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line
        ]
        for row in rows:
            if row["status"] != "ok":
                continue  # no answer to grade; the status is the outcome
            new = grade(questions[row["question_id"]], row["gold"], row["answer"])
            if (new["correct"], new["reason"]) != (row["correct"], row["reason"]):
                row.setdefault(
                    "graded_before",
                    {"correct": row["correct"], "reason": row["reason"]},
                )
                row |= new
                print(
                    f"{variant} {row['question_id']} rep{row['rep']}: {row['graded_before']} -> {new}"
                )
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(f"wrote {write_report(run)}")


if __name__ == "__main__":
    main()
