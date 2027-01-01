"""One agent loop for every variant: ask, run the tools it calls, repeat until
it calls submit_answer.

Written by hand rather than with the SDK's beta tool runner, so every step is
visible and recorded: each model call's usage and stop reason, each tool call
and result. A case that ends without a usable answer gets a status saying why
(truncated, refusal, no submission, too many turns), so it is never mistaken
for a wrong answer.
"""

import asyncio
import json
import random
import time
from typing import Any

import anthropic

from evals.variants import Variant

MAX_TURNS = 12  # model calls per case: up to 11 tool rounds, then submit
MAX_TOKENS = 4096
MAX_ATTEMPTS = 6
RETRYABLE = (
    anthropic.RateLimitError,
    anthropic.InternalServerError,
    anthropic.APIConnectionError,
    anthropic.APITimeoutError,
)


class HarnessError(Exception):
    """The attempt failed for a reason outside the model's answer."""

    def __init__(self, kind: str, message: str, calls: list[dict[str, Any]]) -> None:
        super().__init__(message)
        self.kind = kind
        self.calls = calls


async def create_with_retry(
    client: anthropic.AsyncAnthropic, **request: Any
) -> tuple[Any, int]:
    """messages.create with jittered exponential backoff on transient errors.
    Returns (response, retries) so retries show up in the results."""
    for attempt in range(MAX_ATTEMPTS):
        try:
            return await client.messages.create(**request), attempt
        except RETRYABLE:
            if attempt == MAX_ATTEMPTS - 1:
                raise
            await asyncio.sleep(min(2**attempt, 30) * (0.5 + random.random()))
    raise AssertionError("unreachable")


def _usage(usage: Any) -> dict[str, int]:
    return {
        "input_tokens": usage.input_tokens or 0,
        "output_tokens": usage.output_tokens or 0,
        "cache_creation_input_tokens": usage.cache_creation_input_tokens or 0,
        "cache_read_input_tokens": usage.cache_read_input_tokens or 0,
    }


async def run_case(
    client: anthropic.AsyncAnthropic, variant: Variant, question: str, model: str
) -> dict[str, Any]:
    messages: list[dict[str, Any]] = [{"role": "user", "content": question}]
    trace: list[dict[str, Any]] = [
        {"role": "system", "content": variant.system},
        {"role": "user", "content": question},
    ]
    calls: list[dict[str, Any]] = []
    answer = None
    status = "max_turns"
    tool_calls = 0
    started = time.perf_counter()

    for _ in range(MAX_TURNS):
        try:
            response, retries = await create_with_retry(
                client,
                model=model,
                max_tokens=MAX_TOKENS,
                system=variant.system,
                tools=variant.tools,
                messages=messages,
                # The system prompt and tools are the same on every call of a
                # variant, so cache them (and the growing history).
                cache_control={"type": "ephemeral"},
            )
        except anthropic.APIError as error:
            raise HarnessError(
                "api_error", f"{type(error).__name__}: {error}", calls
            ) from error

        calls.append(
            {
                "model": response.model,
                "stop_reason": response.stop_reason,
                "retries": retries,
            }
            | _usage(response.usage)
        )
        # A score from a model other than the one requested measures nothing.
        if not response.model.startswith(model):
            raise HarnessError(
                "model_mismatch", f"asked for {model}, got {response.model}", calls
            )

        messages.append({"role": "assistant", "content": response.content})
        uses = []
        for block in response.content:
            if block.type == "text" and block.text.strip():
                trace.append({"role": "assistant", "content": block.text})
            elif block.type == "tool_use":
                uses.append(block)
                trace.append(
                    {
                        "role": "tool_call",
                        "name": block.name,
                        "content": json.dumps(block.input, indent=2),
                    }
                )

        if response.stop_reason == "max_tokens":
            status = "truncated"
            break
        if response.stop_reason == "refusal":
            status = "refusal"
            break
        if not uses:
            status = "no_submission"
            break

        results = []
        for use in uses:
            if use.name == "submit_answer":
                answer = dict(use.input)
                text, is_error = "Answer recorded.", False
            else:
                tool_calls += 1
                text, is_error = await variant.call(use.name, dict(use.input))
            trace.append({"role": "tool_result", "content": text})
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": use.id,
                    "content": text,
                    "is_error": is_error,
                }
            )
        messages.append({"role": "user", "content": results})
        if answer is not None:
            status = "ok"
            break

    return {
        "status": status,
        "answer": answer,
        "tool_calls": tool_calls,
        "model_calls": len(calls),
        "calls": calls,
        "latency_s": round(time.perf_counter() - started, 2),
        "trace": trace,
    }
