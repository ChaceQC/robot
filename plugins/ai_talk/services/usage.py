from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


def value_of(value: Any, name: str, default: Any = None) -> Any:
    return value.get(name, default) if isinstance(value, dict) else getattr(value, name, default)


def _count(*values: Any) -> int | None:
    return next((value for value in values if type(value) is int and value >= 0), None)


@dataclass(frozen=True, slots=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_input_tokens: int | None = None
    cache_write_tokens: int | None = None

    @classmethod
    def from_upstream(cls, usage: Any) -> TokenUsage:
        details = value_of(usage, "input_tokens_details") or value_of(usage, "prompt_tokens_details")
        inputs = _count(value_of(usage, "input_tokens"), value_of(usage, "prompt_tokens"))
        outputs = _count(value_of(usage, "output_tokens"), value_of(usage, "completion_tokens"))
        cached = _count(
            value_of(details, "cached_tokens"), value_of(usage, "cache_read_input_tokens"),
            value_of(usage, "prompt_cache_hit_tokens"),
        )
        written = _count(value_of(details, "cache_write_tokens"), value_of(usage, "cache_creation_input_tokens"))
        if inputs is not None:
            cached = cached if cached is None or cached <= inputs else None
            written = written if written is None or written <= inputs else None
        return cls(inputs, outputs, cached, written)

    def record(self) -> dict[str, int | None]:
        return asdict(self)


def summarize_usage(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """总量仅在每次均有返回时给出；部分总量、覆盖率和样本量另外报告。"""
    result: dict[str, Any] = {"model_calls": len(calls), "calls": calls}
    for field in TokenUsage.__dataclass_fields__:
        provided = [call[field] for call in calls if call.get(field) is not None]
        result[field] = sum(provided) if calls and len(provided) == len(calls) else None
        result[f"known_{field}"] = sum(provided) if provided else None
        result[f"{field}_provided_calls"] = len(provided)
    covered = [call for call in calls if call.get("input_tokens") is not None and call.get("cached_input_tokens") is not None]
    covered_inputs = sum(call["input_tokens"] for call in covered)
    result.update({
        "cache_covered_calls": len(covered),
        "cache_covered_input_tokens": covered_inputs if covered else None,
        "cache_coverage": len(covered) / len(calls) if calls else None,
        "cache_hit_ratio": sum(call["cached_input_tokens"] for call in covered) / covered_inputs if covered_inputs else None,
        "model_total_seconds": sum(call.get("total_seconds", 0.0) for call in calls),
    })
    return result
