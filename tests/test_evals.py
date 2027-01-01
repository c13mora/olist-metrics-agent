"""The eval harness, checked before any paid run (no API calls).

- The grader passes the gold answers (oracle) and fails a constant answer
  (null baseline), so it measures answers, not plumbing.
- No gold answer appears in any variant's prompt.
- Variant A can't read files, so the gold SQL is out of the agent's reach.
- The agent loop turns API errors and a wrong served model into harness
  errors, never into wrong answers.
"""

import re
from types import SimpleNamespace

import anthropic
import httpx2 as httpx
import pytest

from evals.agent import HarnessError, run_case
from evals.grading import grade, normalize_label
from evals.run_evals import compute_gold, load_questions
from evals.variants import MetricsAgent, RawSQL

QUESTIONS = load_questions()
BY_ID = {q["id"]: q for q in QUESTIONS}


@pytest.fixture(scope="module")
def gold():
    return compute_gold(QUESTIONS)


def oracle_answer(question, gold_value):
    if question["answer_type"] == "unanswerable":
        return {"answerable": False, "explanation": "no such data"}
    if question["answer_type"] == "ranking":
        return {"answerable": True, "ranking": gold_value, "explanation": "gold"}
    return {
        "answerable": True,
        "value": gold_value,
        "unit": question["unit"],
        "explanation": "gold",
    }


def test_question_set_shape():
    assert len(QUESTIONS) == 30
    assert len({q["id"] for q in QUESTIONS}) == 30
    counts = {
        c: sum(q["category"] == c for q in QUESTIONS)
        for c in ("simple", "comparison", "trap")
    }
    assert counts == {"simple": 10, "comparison": 10, "trap": 10}


def test_oracle_scores_100_percent(gold):
    graded = [
        grade(q, gold[q["id"]], oracle_answer(q, gold[q["id"]])) for q in QUESTIONS
    ]
    assert all(g["correct"] for g in graded), [g for g in graded if not g["correct"]]


def test_null_baseline_scores_near_zero(gold):
    constant = {
        "answerable": True,
        "value": 0,
        "unit": "count",
        "ranking": ["SP"],
        "explanation": "x",
    }
    correct = sum(grade(q, gold[q["id"]], constant)["correct"] for q in QUESTIONS)
    assert correct == 0


def test_always_declining_only_passes_the_unanswerable(gold):
    decline = {"answerable": False, "explanation": "can't say"}
    passed = {q["id"] for q in QUESTIONS if grade(q, gold[q["id"]], decline)["correct"]}
    assert passed == {"t08", "t09", "t10"}


def test_fraction_is_accepted_for_a_percentage(gold):
    q = BY_ID["t02"]
    answer = {
        "answerable": True,
        "value": gold["t02"] / 100,
        "unit": "fraction",
        "explanation": "x",
    }
    assert grade(q, gold["t02"], answer)["correct"]


def test_trap_value_fails(gold):
    # Canceled only (0.59%) instead of canceled + unavailable (1.60%).
    answer = {"answerable": True, "value": 0.59, "unit": "percent", "explanation": "x"}
    assert not grade(BY_ID["t02"], gold["t02"], answer)["correct"]


def test_tolerance_edges(gold):
    q, g = BY_ID["s01"], gold["s01"]  # 0.5% relative
    inside = {"answerable": True, "value": g * 1.004, "unit": "BRL", "explanation": "x"}
    outside = {
        "answerable": True,
        "value": g * 1.006,
        "unit": "BRL",
        "explanation": "x",
    }
    assert grade(q, g, inside)["correct"] and not grade(q, g, outside)["correct"]


@pytest.mark.parametrize(
    ("label", "normal"),
    [
        ("São Paulo", "sp"),
        ("SP", "sp"),
        ("SP (São Paulo)", "sp"),
        ("Health & Beauty", "healthbeauty"),
        ("health_beauty", "healthbeauty"),
        ("Bed, Bath & Table", "bedbathtable"),
        ("arts_and_craftmanship", "artscraftmanship"),
        ("Arts and Craftmanship", "artscraftmanship"),
    ],
)
def test_label_normalization(label, normal):
    assert normalize_label(label) == normal


def test_single_label_in_value_is_accepted(gold):
    # c06 asks for one seller ID; a label in `value` counts like a one-item ranking.
    q = BY_ID["c06"]
    right = {
        "answerable": True,
        "value": gold["c06"][0],
        "unit": "other",
        "explanation": "x",
    }
    wrong = {
        "answerable": True,
        "value": "not-the-seller",
        "unit": "other",
        "explanation": "x",
    }
    assert grade(q, gold["c06"], right)["correct"]
    assert not grade(q, gold["c06"], wrong)["correct"]
    # A multi-item ranking can't be answered with a single label.
    three = {"answerable": True, "value": "SP", "unit": "other", "explanation": "x"}
    assert not grade(BY_ID["c01"], gold["c01"], three)["correct"]


def test_ranking_order_matters(gold):
    q = BY_ID["c01"]
    swapped = {"answerable": True, "ranking": ["RJ", "SP", "MG"], "explanation": "x"}
    result = grade(q, gold["c01"], swapped)
    assert not result["correct"] and "wrong order" in result["reason"]


def _numbers(text):
    return set(re.findall(r"\d[\d,]*\.?\d*", text))


def test_no_gold_answer_in_any_prompt(gold, service):
    prompts = {
        "A": RawSQL("A", with_definitions=False).system,
        "B": MetricsAgent(service).system,
        "C": RawSQL("C", with_definitions=True).system,
    }
    for qid, value in gold.items():
        if BY_ID[qid]["answer_type"] != "number":
            continue
        forms = {f"{round(value, d):,.{d}f}" for d in (0, 1, 2)} | {
            f"{round(value, d):.{d}f}" for d in (0, 1, 2)
        }
        forms = {f for f in forms if len(re.sub(r"\D", "", f)) >= 3}
        for name, prompt in prompts.items():
            assert not (forms & _numbers(prompt)), (
                f"{qid}'s answer appears in {name}'s prompt"
            )


@pytest.mark.anyio
async def test_raw_sql_cannot_read_files_or_write():
    variant = RawSQL("A", with_definitions=False)
    text, is_error = await variant.call(
        "run_sql", {"query": "select * from read_text('evals/gold/t07.sql')"}
    )
    assert is_error and "Permission" in text
    text, is_error = await variant.call(
        "run_sql", {"query": "create table x as select 1"}
    )
    assert is_error


@pytest.mark.anyio
async def test_raw_sql_caps_rows():
    variant = RawSQL("A", with_definitions=False)
    text, is_error = await variant.call(
        "run_sql", {"query": "select order_id from main_marts.fct_deliveries"}
    )
    assert not is_error and "only the first 100" in text


@pytest.mark.anyio
async def test_metrics_agent_exposes_the_server_tools(service):
    agent = MetricsAgent(service)
    await agent.start()
    assert [t["name"] for t in agent.tools] == [
        "describe_metric",
        "list_metrics",
        "query_metric",
        "submit_answer",
    ]
    text, is_error = await agent.call("query_metric", {"metric": "revenue"})
    assert is_error and "Unknown metric 'revenue'" in text


# --- the agent loop, with a scripted fake client -----------------------------


def _response(content, stop_reason="tool_use", model="claude-haiku-4-5"):
    usage = SimpleNamespace(
        input_tokens=10,
        output_tokens=5,
        cache_creation_input_tokens=0,
        cache_read_input_tokens=0,
    )
    return SimpleNamespace(
        content=content, stop_reason=stop_reason, model=model, usage=usage
    )


def _tool_use(name, tool_input, use_id="tu_1"):
    return SimpleNamespace(type="tool_use", id=use_id, name=name, input=tool_input)


class FakeClient:
    def __init__(self, script):
        self._script = list(script)
        self.messages = SimpleNamespace(create=self._create)

    async def _create(self, **request):
        step = self._script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


class EchoVariant:
    def __init__(self):
        self.name = "fake"
        self.system = "system"
        self.tools = []

    async def call(self, tool, arguments):
        return '{"rows": [[1]]}', False


@pytest.mark.anyio
async def test_loop_runs_tools_then_records_the_answer():
    client = FakeClient(
        [
            _response([_tool_use("run_sql", {"query": "select 1"})]),
            _response(
                [_tool_use("submit_answer", {"answerable": True, "value": 1}, "tu_2")]
            ),
        ]
    )
    case = await run_case(client, EchoVariant(), "q?", "claude-haiku-4-5")
    assert case["status"] == "ok"
    assert case["answer"]["value"] == 1
    assert case["tool_calls"] == 1 and case["model_calls"] == 2


@pytest.mark.anyio
async def test_loop_without_submission_is_not_an_answer():
    text = SimpleNamespace(type="text", text="It's about 6 million.")
    client = FakeClient([_response([text], stop_reason="end_turn")])
    case = await run_case(client, EchoVariant(), "q?", "claude-haiku-4-5")
    assert case["status"] == "no_submission" and case["answer"] is None


@pytest.mark.anyio
async def test_api_error_is_a_harness_error():
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    error = anthropic.BadRequestError(
        "bad", response=httpx.Response(400, request=request), body=None
    )
    with pytest.raises(HarnessError) as raised:
        await run_case(FakeClient([error]), EchoVariant(), "q?", "claude-haiku-4-5")
    assert raised.value.kind == "api_error"


@pytest.mark.anyio
async def test_wrong_served_model_is_a_harness_error():
    client = FakeClient([_response([], model="claude-sonnet-5")])
    with pytest.raises(HarnessError) as raised:
        await run_case(client, EchoVariant(), "q?", "claude-haiku-4-5")
    assert raised.value.kind == "model_mismatch"
