"""Shared, reserved-before-call budgets. Retries and upgrades draw from one pool.

The old pipeline had no per-case ceiling at all. Here every AI call reserves its
input estimate plus the maximum output it may produce BEFORE it is sent, then
reconciles against actual usage. Unknown usage is marked estimated, never passed
off as measured.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field, asdict


@dataclass
class BudgetConfig:
    max_ai_calls: int = 2
    max_input_tokens: int = 6000
    max_output_tokens: int = 2000
    max_wall_time_s: float = 30.0
    max_retries: int = 1
    max_requests: int = 40
    per_call_timeout_s: float = 20.0
    # Starting values from the handoff. Experimental, not a performance promise.
    version: str = "budget-2"


@dataclass
class Reservation:
    input_tokens: int
    max_output_tokens: int
    ok: bool
    reason: str = ""


class Budget:
    def __init__(self, config: BudgetConfig | None = None):
        self.cfg = config or BudgetConfig()
        self.calls = 0
        self.retries = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.reserved_input = 0
        self.reserved_output = 0
        self.wall_s = 0.0
        self.requests = 0
        self.estimated_usage_calls = 0
        self.exhausted_reasons: list[str] = []
        self._t0 = time.monotonic()
        self._pending: list[Reservation] = []

    def elapsed(self) -> float:
        return time.monotonic() - self._t0

    def reserve(self, input_tokens: int, max_output_tokens: int) -> Reservation:
        if self.calls + len(self._pending) >= self.cfg.max_ai_calls:
            return self._deny("max_ai_calls reached")
        if self.elapsed() >= self.cfg.max_wall_time_s:
            return self._deny("max_wall_time reached")
        if self.input_tokens + self.reserved_input + input_tokens > self.cfg.max_input_tokens:
            return self._deny("max_input_tokens would be exceeded")
        if self.output_tokens + self.reserved_output + max_output_tokens > self.cfg.max_output_tokens:
            return self._deny("max_output_tokens would be exceeded")
        r = Reservation(input_tokens, max_output_tokens, True)
        self.reserved_input += input_tokens
        self.reserved_output += max_output_tokens
        self._pending.append(r)
        return r

    def _deny(self, why: str) -> Reservation:
        self.exhausted_reasons.append(why)
        return Reservation(0, 0, False, why)

    def reconcile(self, res: Reservation, *, input_tokens: int, output_tokens: int,
                  usage_known: bool, latency_ms: int, retry: bool = False) -> None:
        self.cancel(res)
        self.calls += 1
        if retry:
            self.retries += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.wall_s += latency_ms / 1000.0
        if not usage_known:
            self.estimated_usage_calls += 1

    def cancel(self, res: Reservation) -> None:
        if res in self._pending:
            self._pending.remove(res)
            self.reserved_input -= res.input_tokens
            self.reserved_output -= res.max_output_tokens

    def note_request(self) -> bool:
        if self.requests >= self.cfg.max_requests:
            self.exhausted_reasons.append("max_requests reached")
            return False
        self.requests += 1
        return True

    def remaining_time(self) -> float:
        return max(0.0, self.cfg.max_wall_time_s - self.elapsed())

    def call_timeout(self) -> float:
        return min(self.cfg.per_call_timeout_s, self.remaining_time())

    def to_dict(self) -> dict:
        d = asdict(self.cfg)
        return {"config": d, "calls": self.calls, "retries": self.retries,
                "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "reserved_input_outstanding": self.reserved_input,
                "reserved_output_outstanding": self.reserved_output,
                "model_wall_s": round(self.wall_s, 3),
                "requests": self.requests,
                "scope": "AI requests only; retrieval scheduling remains P3",
                "input_token_limit_basis": "estimated before call; provider usage reconciled afterwards",
                "estimated_usage_calls": self.estimated_usage_calls,
                "exhausted_reasons": list(self.exhausted_reasons)}
