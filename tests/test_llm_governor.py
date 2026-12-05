"""Deterministic tests for the shared LLM governor and task budget."""

import builtins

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


class _UnavailableRedis:
    """A client that fails startup ping; no network is used."""

    def ping(self):
        raise ConnectionError("redis unavailable")


class _FlakyRedis:
    """A healthy client that goes down mid-run (runtime outage)."""

    def __init__(self):
        self.down = False

    def ping(self):
        if self.down:
            raise ConnectionError("redis unavailable")
        return True

    def eval(self, *args, **kwargs):
        if self.down:
            raise ConnectionError("redis unavailable")
        return [1, "lease", 0, 0, 0, 0]

    def zremrangebyscore(self, *args, **kwargs):
        return 0

    def zcard(self, *args, **kwargs):
        return 0


def _limits() -> QuotaLimits:
    return QuotaLimits(rpm=100, tpm=100_000, max_concurrency=10, reserved_output_tokens=0)


def test_required_redis_backend_never_falls_back_to_local():
    g = LLMGovernor(limits=_limits(), redis_client=_UnavailableRedis(), force_backend="redis")
    assert g.backend_name == "fail_closed"
    assert g.required_redis is True
    assert g.degradation_reason == "redis_unreachable"
    with pytest.raises(LLMQuotaExceeded) as exc:
        g.acquire("failclosed1")
    assert exc.value.reason == "redis_unavailable"


def test_fail_closed_mode_rejects_startup_outage(monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6399/0")
    monkeypatch.setenv("GAOBAO_LLM_GOVERNOR_BACKEND", "auto")
    monkeypatch.setenv("GAOBAO_LLM_GOVERNOR_FAILURE_MODE", "fail_closed")
    g = LLMGovernor(limits=_limits(), redis_client=_UnavailableRedis())
    assert g.backend_name == "fail_closed"
    with pytest.raises(LLMQuotaExceeded) as exc:
        g.acquire("failclosed2")
    assert exc.value.reason == "redis_unavailable"


def test_missing_redis_client_is_not_a_silent_local_switch(monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    monkeypatch.setenv("GAOBAO_LLM_GOVERNOR_FAILURE_MODE", "fail_closed")
    real_import = builtins.__import__

    def _no_redis(name, *args, **kwargs):
        if name == "redis":
            raise ImportError("simulated missing redis client")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _no_redis)
    g = LLMGovernor(limits=_limits())
    assert g.backend_name == "fail_closed"
    assert g.degradation_reason == "redis_client_missing"
    with pytest.raises(LLMQuotaExceeded) as exc:
        g.acquire("failclosed3")
    assert exc.value.reason == "redis_unavailable"


def test_runtime_redis_outage_does_not_bypass_shared_quota():
    client = _FlakyRedis()
    g = LLMGovernor(limits=_limits(), redis_client=client, force_backend="redis")
    assert g.backend_name == "redis"
    lease = g.acquire("flaky")
    g.settle(lease)
    client.down = True
    with pytest.raises(LLMQuotaExceeded) as exc:
        g.acquire("flaky")
    assert exc.value.reason == "redis_unavailable"


def test_dev_local_fallback_remains_explicit_and_observable(monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6399/0")
    monkeypatch.setenv("GAOBAO_LLM_GOVERNOR_BACKEND", "auto")
    monkeypatch.setenv("GAOBAO_LLM_GOVERNOR_FAILURE_MODE", "local_fallback")
    g = LLMGovernor(limits=_limits(), redis_client=_UnavailableRedis())
    assert g.backend_name == "local"
    assert g.required_redis is False
    assert g.degradation_reason == "redis_unreachable"
    lease = g.acquire("devfallback")
    g.settle(lease)


class _RecordingRedis(_FlakyRedis):
    def __init__(self):
        super().__init__()
        self.eval_calls: list[tuple] = []

    def eval(self, *args, **kwargs):
        self.eval_calls.append(args)
        return super().eval(*args, **kwargs)


def test_redis_settlement_reuses_acquire_window():
    client = _RecordingRedis()
    g = LLMGovernor(limits=_limits(), redis_client=client, force_backend="redis")
    lease = g.acquire("windowed", estimated_input_tokens=100)
    window = lease.extra["window"]
    g.settle(lease, input_tokens=120, output_tokens=10)
    acquire_tpm_key = client.eval_calls[0][3]
    settle_tpm_key = client.eval_calls[1][2]
    assert f":tpm:{window}" in acquire_tpm_key
    assert f":tpm:{window}" in settle_tpm_key
