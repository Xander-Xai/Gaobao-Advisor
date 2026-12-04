"""Per-task LLM budget (call count + token ceiling + deadline).

This is complementary to the shared :mod:`server.services.llm_governor`:
the governor bounds *provider-wide* rate/concurrency across processes, while a
``TaskBudget`` bounds *one task* (one chat turn or one research run) so a single
request cannot loop the model indefinitely.

The budget is intentionally small compared with the archived experiment. It has
no persistence and no cost card; it enforces the two limits that matter for
runaway spend: model-call count and total tokens.
"""

from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field


class BudgetExhausted(RuntimeError):
    def __init__(self, limit_name: str, limit: int, observed: int):
        super().__init__(f"task budget exhausted: {limit_name} {observed}/{limit}")
        self.limit_name = limit_name
        self.limit = limit
        self.observed = observed


@dataclass(frozen=True)
class TaskBudgetLimits:
    max_model_calls: int = 8
    max_total_tokens: int = 120_000
    deadline_seconds: float = 180.0


_PROFILES = {
    # A consultation turn may call the candidate model, a bounded rewrite and
    # several judge dimensions; keep head-room so the budget bounds runaway
    # loops without truncating legitimate grading.
    "consultation": TaskBudgetLimits(max_model_calls=12, max_total_tokens=120_000, deadline_seconds=180.0),
    "research": TaskBudgetLimits(max_model_calls=24, max_total_tokens=300_000, deadline_seconds=600.0),
    "taskrun": TaskBudgetLimits(max_model_calls=32, max_total_tokens=400_000, deadline_seconds=900.0),
}


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


def resolve_limits(profile: str = "consultation") -> TaskBudgetLimits:
    base = _PROFILES.get(profile, _PROFILES["consultation"])
    return TaskBudgetLimits(
        max_model_calls=_env_int("GAOBAO_TASK_BUDGET_MAX_MODEL_CALLS", base.max_model_calls),
        max_total_tokens=_env_int("GAOBAO_TASK_BUDGET_MAX_TOTAL_TOKENS", base.max_total_tokens),
        deadline_seconds=float(_env_int("GAOBAO_TASK_BUDGET_DEADLINE_SECONDS", int(base.deadline_seconds))),
    )


@dataclass
class Reservation:
    estimated_tokens: int
    settled: bool = False


@dataclass
class _State:
    calls: int = 0
    tokens: int = 0
    started: float = field(default_factory=time.monotonic)


class TaskBudget:
    def __init__(self, limits: TaskBudgetLimits | None = None, *, profile: str = "consultation"):
        self.limits = limits or resolve_limits(profile)
        self.profile = profile
        self._state = _State()
        self._lock = threading.Lock()
        self._cancelled = False

    def _check_deadline(self) -> None:
        if time.monotonic() - self._state.started > self.limits.deadline_seconds:
            raise BudgetExhausted(
                "deadline_seconds", int(self.limits.deadline_seconds), int(time.monotonic() - self._state.started)
            )

    def reserve_call(self, estimated_tokens: int = 0) -> Reservation:
        with self._lock:
            if self._cancelled:
                raise BudgetExhausted("cancelled", 0, 0)
            self._check_deadline()
            next_calls = self._state.calls + 1
            if next_calls > self.limits.max_model_calls:
                raise BudgetExhausted("max_model_calls", self.limits.max_model_calls, self._state.calls)
            next_tokens = self._state.tokens + max(0, estimated_tokens)
            if next_tokens > self.limits.max_total_tokens:
                raise BudgetExhausted("max_total_tokens", self.limits.max_total_tokens, self._state.tokens)
            self._state.calls = next_calls
            self._state.tokens = next_tokens
            return Reservation(estimated_tokens=max(0, estimated_tokens))

    def settle(self, reservation: Reservation, *, input_tokens: int = 0, output_tokens: int = 0) -> None:
        with self._lock:
            if reservation.settled:
                return
            reservation.settled = True
            actual = max(0, int(input_tokens)) + max(0, int(output_tokens))
            self._state.tokens += actual - reservation.estimated_tokens

    def fail(self, reservation: Reservation) -> None:
        with self._lock:
            if reservation.settled:
                return
            reservation.settled = True
            self._state.tokens -= reservation.estimated_tokens

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "profile": self.profile,
                "model_calls": self._state.calls,
                "max_model_calls": self.limits.max_model_calls,
                "tokens": self._state.tokens,
                "max_total_tokens": self.limits.max_total_tokens,
                "elapsed_seconds": round(time.monotonic() - self._state.started, 3),
                "deadline_seconds": self.limits.deadline_seconds,
            }


_CURRENT: ContextVar[TaskBudget | None] = ContextVar("gaobao_task_budget", default=None)


def current_task_budget() -> TaskBudget | None:
    return _CURRENT.get()


@contextmanager
def use_task_budget(budget: TaskBudget):
    token = _CURRENT.set(budget)
    try:
        yield budget
    finally:
        _CURRENT.reset(token)
