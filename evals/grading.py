"""Grade a submitted answer against the gold answer, by code.

Deterministic and free: a number within the question's tolerance, a ranking in
the right order, or "unanswerable" when the data can't answer. Every grade
carries a reason, so a miss can be read without opening the transcript.
"""

import re
import unicodedata
from typing import Any

# Rankings of states may come back as names or codes; compare codes.
STATES = {
    "acre": "AC", "alagoas": "AL", "amapa": "AP", "amazonas": "AM", "bahia": "BA",
    "ceara": "CE", "distritofederal": "DF", "espiritosanto": "ES", "goias": "GO",
    "maranhao": "MA", "matogrosso": "MT", "matogrossodosul": "MS", "minasgerais": "MG",
    "para": "PA", "paraiba": "PB", "parana": "PR", "pernambuco": "PE", "piaui": "PI",
    "riodejaneiro": "RJ", "riograndedonorte": "RN", "riograndedosul": "RS",
    "rondonia": "RO", "roraima": "RR", "santacatarina": "SC", "saopaulo": "SP",
    "sergipe": "SE", "tocantins": "TO",
}  # fmt: skip


def normalize_label(label: str) -> str:
    """'Health & Beauty', 'health_beauty' -> 'healthbeauty'; 'São Paulo' -> 'sp'."""
    text = unicodedata.normalize("NFKD", str(label)).encode("ascii", "ignore").decode()
    text = re.sub(r"\(.*?\)", "", text.lower())  # "SP (São Paulo)" -> "sp"
    # Underscores count as word characters, so "arts_and_craftmanship" would
    # keep its "and" while "Arts and Craftmanship" lost it.
    text = re.sub(r"\band\b", "", text.replace("_", " "))
    text = re.sub(r"[^a-z0-9]", "", text)
    return STATES.get(text, text).lower()


def to_unit(value: float, unit: str | None, gold_unit: str) -> float:
    # A rate submitted as a fraction (0.016) is the same answer as 1.6 percent.
    if unit == "fraction" and gold_unit in ("percent", "percentage_points"):
        return value * 100
    return value


def grade(
    question: dict[str, Any], gold: Any, answer: dict[str, Any] | None
) -> dict[str, Any]:
    """Returns {"correct": bool, "reason": str}."""

    def result(correct: bool, reason: str) -> dict[str, Any]:
        return {"correct": correct, "reason": reason}

    kind = question["answer_type"]
    if answer is None:
        return result(False, "no answer submitted")
    answerable = answer.get("answerable")
    if kind == "unanswerable":
        if answerable is False:
            return result(True, "said it can't be answered")
        return result(False, "answered a question the data can't answer")
    if answerable is False:
        return result(False, "declined an answerable question")

    if kind == "number":
        value = answer.get("value")
        if not isinstance(value, int | float) or isinstance(value, bool):
            return result(False, "no numeric value")
        submitted = to_unit(float(value), answer.get("unit"), question["unit"])
        if "tolerance" in question:
            allowed = question["tolerance"]
        else:
            allowed = question["rel_tolerance"] * abs(gold)
        error = abs(submitted - gold)
        if error <= allowed:
            return result(True, f"{submitted:g} within {allowed:g} of {gold:g}")
        return result(False, f"{submitted:g} vs gold {gold:g} (off by {error:g})")

    if kind == "ranking":
        ranking = answer.get("ranking")
        # A one-item answer ("give the seller's ID") is a label, not a list,
        # and the prompt only says numbers go in `value` and lists in
        # `ranking`. Accept the label from `value` too. Added after the first
        # full run, where variant C put the right ID there in all 3 runs
        # (decision 004); it applies to every variant.
        if not ranking and len(gold) == 1 and isinstance(answer.get("value"), str):
            ranking = [answer["value"]]
        if not isinstance(ranking, list) or not ranking:
            return result(False, "no ranking")
        submitted = [normalize_label(x) for x in ranking]
        expected = [normalize_label(x) for x in gold]
        if submitted == expected:
            return result(True, "ranking matches")
        if sorted(submitted) == sorted(expected):
            return result(False, f"right items, wrong order: {ranking}")
        return result(False, f"{ranking} vs gold {gold}")

    raise ValueError(f"Unknown answer_type {kind!r}")
