"""Cost-per-scene tracking scaffolding.

Real mode: feed each API response's ``usage`` object (input/output tokens,
cache tokens when present) into :class:`UsageTotals`; ``estimate_usd`` prices
it with per-million-token rates supplied by the caller (env vars
``SCENE_DIRECTOR_INPUT_USD_PER_MTOK`` / ``SCENE_DIRECTOR_OUTPUT_USD_PER_MTOK``)
so no stale price is hard-coded. Mock mode never calls the API and reports
zero tokens / cost not applicable.

Implemented Dec 29, 2026; real-mode numbers pending the first live run.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class UsageTotals:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    api_calls: int = 0
    _seen: bool = field(default=False, repr=False)

    def add(self, usage) -> None:
        """Accept an SDK usage object or a plain dict; missing fields = 0."""
        if usage is None:
            return
        get = (lambda k: usage.get(k, 0) or 0) if isinstance(usage, dict) \
            else (lambda k: getattr(usage, k, 0) or 0)
        self.input_tokens += int(get("input_tokens"))
        self.output_tokens += int(get("output_tokens"))
        self.cache_creation_input_tokens += int(get("cache_creation_input_tokens"))
        self.cache_read_input_tokens += int(get("cache_read_input_tokens"))
        self.api_calls += 1
        self._seen = True

    def estimate_usd(self, input_per_mtok=None, output_per_mtok=None):
        """USD estimate, or None when no usage recorded / no rates given."""
        if not self._seen:
            return None
        if input_per_mtok is None:
            input_per_mtok = _env_rate("SCENE_DIRECTOR_INPUT_USD_PER_MTOK")
        if output_per_mtok is None:
            output_per_mtok = _env_rate("SCENE_DIRECTOR_OUTPUT_USD_PER_MTOK")
        if input_per_mtok is None or output_per_mtok is None:
            return None
        billable_in = self.input_tokens + self.cache_creation_input_tokens
        return (billable_in * input_per_mtok
                + self.output_tokens * output_per_mtok) / 1_000_000

    def as_dict(self) -> dict:
        return {
            "api_calls": self.api_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_creation_input_tokens": self.cache_creation_input_tokens,
            "cache_read_input_tokens": self.cache_read_input_tokens,
            "estimated_usd": self.estimate_usd(),
        }


def _env_rate(name: str):
    raw = os.environ.get(name)
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def mock_usage() -> dict:
    """Usage record for mock mode: no API calls, cost not applicable."""
    record = UsageTotals().as_dict()
    record["note"] = "mock mode: no API calls, cost not applicable"
    return record
