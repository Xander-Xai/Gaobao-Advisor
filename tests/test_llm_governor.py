"""Deterministic tests for the shared LLM governor (local backend) and task budget."""

import pytest

from server.agent.task_budget import BudgetExhausted, Reservation, TaskBudget, TaskBudgetLimits
from server.services.llm_call_guard import model_call
from server.services.llm_governor import LLMGovernor, LLMQuotaExceeded, QuotaLimits


def _local(limits: QuotaLimits) -> LLMGovernor:
    return LLMGovernor(limits=limits, force_backend="local")


def test_rpm_is_enforced():
    g = _local(QuotaLimits(rpm=2, tpm=100_000, max_concurrency=10, reserved_output_tokens=0))
    a = g.acquire("p1")
    b = g.acquire("p1")
    with pytest.raises(LLMQuotaExceeded) as exc:
        g.acquire("p1")
    assert exc.value.reason == "rpm"
    g.settle(a)
    g.settle(b)


def test_concurrency_is_enforced_and_released():
    g = _local(QuotaLimits(rpm=100, tpm=100_000, max_concurrency=2, reserved_output_tokens=0))
    a = g.acquire("p2")
    b = g.acquire("p2")
    with pytest.raises(LLMQuotaExceeded) as exc:
        g.acquire("p2")
    assert exc.value.reason == "concurrency"
    g.settle(a)
    # One slot freed, so the next admission succeeds.
    c = g.acquire("p2")
    g.settle(b)
    g.settle(c)


def test_tpm_reservation_and_settlement():
    g = _local(QuotaLimits(rpm=100, tpm=1000, max_concurrency=10, reserved_output_tokens=0))
    a = g.acquire("p3", estimated_input_tokens=600)
    with pytest.raises(LLMQuotaExceeded) as exc:
        g.acquire("p3", estimated_input_tokens=600)
    assert exc.value.reason == "tpm"
    # Settling with a smaller actual usage frees reserved tokens.
    g.settle(a, input_tokens=100, output_tokens=0)
    b = g.acquire("p3", estimated_input_tokens=600)
    g.settle(b)


def test_disabled_governor_admits(monkeypatch):
    monkeypatch.setenv("GAOBAO_LLM_GOVERNOR_ENABLED", "false")
    g = LLMGovernor(
        limits=QuotaLimits(rpm=1, tpm=1, max_concurrency=1, reserved_output_tokens=0), force_backend="local"
    )
    lease = g.acquire("p4", estimated_input_tokens=1_000_000)
    assert lease.backend == "disabled"
    g.settle(lease)


def test_task_budget_call_ceiling():
    budget = TaskBudget(TaskBudgetLimits(max_model_calls=2, max_total_tokens=1000, deadline_seconds=60))
    budget.reserve_call(10)
    budget.reserve_call(10)
    with pytest.raises(BudgetExhausted) as exc:
        budget.reserve_call(10)
    assert exc.value.limit_name == "max_model_calls"


def test_task_budget_token_ceiling_and_settlement():
    budget = TaskBudget(TaskBudgetLimits(max_model_calls=10, max_total_tokens=20, deadline_seconds=60))
    reservation = budget.reserve_call(15)
    with pytest.raises(BudgetExhausted) as exc:
        budget.reserve_call(10)
    assert exc.value.limit_name == "max_total_tokens"
    budget.settle(reservation, input_tokens=5, output_tokens=5)
    assert budget.snapshot()["tokens"] == 10


def test_task_budget_fail_releases_reservation():
    budget = TaskBudget(TaskBudgetLimits(max_model_calls=10, max_total_tokens=100, deadline_seconds=60))
    r: Reservation = budget.reserve_call(40)
    budget.fail(r)
    assert budget.snapshot()["tokens"] == 0


def test_guard_counts_call_and_enforces_admission(monkeypatch):
    g = _local(QuotaLimits(rpm=1, tpm=100_000, max_concurrency=10, reserved_output_tokens=0))
    monkeypatch.setattr("server.services.llm_call_guard.get_governor", lambda: g)
    with model_call("p5") as call:
        call.settle(None)
    with pytest.raises(LLMQuotaExceeded):
        with model_call("p5"):
            pass
