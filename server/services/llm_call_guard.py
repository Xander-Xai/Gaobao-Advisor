"""Single admission seam for real provider calls.

Wrap the actual ``.create(...)`` / ``_generate(...)`` call so every attempt is a
fresh governor admission and a fresh task-budget reservation. Retry loops stay
where they are: each retry re-enters this guard, so a retry cannot bypass quota.

Usage::

    with model_call(provider, model, operation="chat", estimated_input_tokens=800) as call:
        response = client.chat.completions.create(...)
        call.settle(response.usage)

    async with amodel_call(...) as call:
        response = await client.chat.completions.create(...)
        call.settle(response.usage)

If ``settle`` is not called, the reserved tokens are released and only the call
is counted (no token usage is invented).
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, contextmanager
from typing import Any

from server.agent.task_budget import BudgetExhausted, Reservation, TaskBudget, current_task_budget
from server.services.llm_governor import Lease, LLMQuotaExceeded, get_governor

logger = logging.getLogger(__name__)


def _usage_tokens(usage: Any) -> tuple[int | None, int | None]:
    if usage is None:
        return None, None
    try:
        from server.llm_usage import extract_usage

        parsed = extract_usage(usage)
        if parsed is None:
            return None, None
        return parsed.input_tokens, parsed.output_tokens
    except Exception:
        return None, None


class GovernedCall:
    def __init__(self, lease: Lease, budget: TaskBudget | None, reservation: Reservation | None):
        self.lease = lease
        self._budget = budget
        self._reservation = reservation
        self._settled = False

    def settle(self, usage: Any = None) -> None:
        if self._settled:
            return
        self._settled = True
        input_tokens, output_tokens = _usage_tokens(usage)
        get_governor().settle(self.lease, input_tokens=input_tokens, output_tokens=output_tokens)
        if self._budget is not None and self._reservation is not None:
            self._budget.settle(
                self._reservation,
                input_tokens=int(input_tokens or 0),
                output_tokens=int(output_tokens or 0),
            )

    def fail(self) -> None:
        if self._settled:
            return
        self._settled = True
        get_governor().release(self.lease)
        if self._budget is not None and self._reservation is not None:
            self._budget.fail(self._reservation)


def _reserve(
    provider: str,
    model: str,
    operation: str,
    estimated_input_tokens: int,
    reserved_output_tokens: int | None,
    budget: TaskBudget | None,
) -> tuple[Lease, Reservation | None]:
    budget = budget if budget is not None else current_task_budget()
    reservation = None
    if budget is not None:
        reservation = budget.reserve_call(max(0, estimated_input_tokens))
    try:
        lease = get_governor().acquire(
            provider,
            model=model,
            operation=operation,
            estimated_input_tokens=estimated_input_tokens,
            reserved_output_tokens=reserved_output_tokens,
        )
    except Exception:
        if budget is not None and reservation is not None:
            budget.fail(reservation)
        raise
    return lease, reservation


def _budget_for(budget: TaskBudget | None) -> TaskBudget | None:
    return budget if budget is not None else current_task_budget()


@contextmanager
def model_call(
    provider: str,
    model: str = "",
    *,
    operation: str = "chat",
    estimated_input_tokens: int = 0,
    reserved_output_tokens: int | None = None,
    task_budget: TaskBudget | None = None,
):
    budget = _budget_for(task_budget)
    lease, reservation = _reserve(
        provider, model, operation, estimated_input_tokens, reserved_output_tokens, budget
    )
    call = GovernedCall(lease, budget, reservation)
    try:
        yield call
    except Exception:
        call.fail()
        raise
    else:
        # The caller may not know usage (e.g. streaming). Settle as a call with
        # the reserved tokens released rather than inventing a token count.
        call.settle(None)
    finally:
        if not call._settled:  # defensive: never leak a lease
            call.fail()


@asynccontextmanager
async def amodel_call(
    provider: str,
    model: str = "",
    *,
    operation: str = "chat",
    estimated_input_tokens: int = 0,
    reserved_output_tokens: int | None = None,
    task_budget: TaskBudget | None = None,
):
    budget = _budget_for(task_budget)
    lease, reservation = await asyncio.to_thread(
        _reserve, provider, model, operation, estimated_input_tokens, reserved_output_tokens, budget
    )
    call = GovernedCall(lease, budget, reservation)
    try:
        yield call
    except Exception:
        await asyncio.to_thread(call.fail)
        raise
    else:
        await asyncio.to_thread(call.settle, None)
    finally:
        if not call._settled:
            await asyncio.to_thread(call.fail)


__all__ = [
    "BudgetExhausted",
    "GovernedCall",
    "LLMQuotaExceeded",
    "amodel_call",
    "model_call",
]
