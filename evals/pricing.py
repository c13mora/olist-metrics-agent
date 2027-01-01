"""Cost of a model call, from the token counts the API reported.

First-party list prices in USD per million tokens. Cache writes cost 1.25x
the input price and cache reads 0.1x. Only the models the eval runs on.
"""

from typing import Any

PRICES = {"claude-haiku-4-5": {"input": 1.00, "output": 5.00}}


def call_cost(call: dict[str, Any]) -> float:
    # The response names a dated snapshot (claude-haiku-4-5-20251001); price
    # it by the model it belongs to.
    price = next(p for name, p in PRICES.items() if call["model"].startswith(name))
    return (
        call["input_tokens"] * price["input"]
        + call["cache_creation_input_tokens"] * price["input"] * 1.25
        + call["cache_read_input_tokens"] * price["input"] * 0.1
        + call["output_tokens"] * price["output"]
    ) / 1_000_000
