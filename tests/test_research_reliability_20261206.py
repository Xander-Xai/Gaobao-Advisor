"""Deterministic reliability tests for the Phase 1.4 governance round.

No network, no real model, no Docker. Each test uses a fake provider/transport
or the local journal so the *behaviour* under failure is asserted directly:

* transient 429/5xx/transport errors are retried within a hard cap;
* a wall-clock retry budget is respected (a timeout cannot loop forever);
* a non-retryable error propagates and never becomes a local/mock fallback;
* the provider model path (GovernedChatOpenAI) retries instead of giving up;
* a failed research execution ends FAILED with the lease released;
* cancellation fences further provider calls;
* the governor fails closed when Redis is unavailable under ``fail_closed``.
"""

from __future__ import annotations

import pytest

from server.agent.llm_reliability import (
    HARD_MAX_RETRIES,
    RETRYABLE_STATUS_CODES,
    is_retryable_error,
    retry_api_call,
    retry_call,
)
from server.services.llm_governor import LLMGovernor, LLMQuotaExceeded, QuotaLimits


class _ProviderError(Exception):
    def __init__(self, status_code: int, headers: dict[str, str] | None = None):
        self.status_code = status_code
        self.headers = headers or {}
        super().__init__(f"HTTP {status_code}")


class APITimeoutError(Exception):
    """Mimics ``openai.APITimeoutError`` without importing the SDK."""


class APIConnectionError(Exception):
    """Mimics ``openai.APIConnectionError`` without importing the SDK."""


# ── Retry layer ─────────────────────────────────────────────────────


def test_504_is_a_retryable_status(monkeypatch):
    assert 504 in RETRYABLE_STATUS_CODES
    assert is_retryable_error(_ProviderError(429))
    assert is_retryable_error(_ProviderError(503))
    assert is_retryable_error(_ProviderError(504))
    assert is_retryable_error(TimeoutError())
    assert is_retryable_error(ConnectionError())
    assert is_retryable_error(APITimeoutError())
    assert is_retryable_error(APIConnectionError())
    assert not is_retryable_error(ValueError("bad request"))


@pytest.mark.asyncio
async def test_transient_429_and_5xx_retried_with_backoff_then_success(monkeypatch):
    delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr("server.agent.llm_reliability.asyncio.sleep", fake_sleep)
    calls = {"count": 0}

    async def factory():
        calls["count"] += 1
        if calls["count"] == 1:
            raise _ProviderError(503)
        if calls["count"] == 2:
            raise _ProviderError(429)
        return "ok"

    assert await retry_api_call(factory, max_retries=3, base_delay=1.0) == "ok"
    assert calls["count"] == 3
    # 1 * 2**0 then 1 * 2**1, no Retry-After hint.
    assert delays == [1.0, 2.0]


@pytest.mark.asyncio
async def test_retry_count_is_hard_capped_even_when_caller_asks_for_more(monkeypatch):
    async def fake_sleep(delay: float) -> None:
        return None

    monkeypatch.setattr("server.agent.llm_reliability.asyncio.sleep", fake_sleep)
    calls = {"count": 0}

    async def factory():
        calls["count"] += 1
        raise _ProviderError(500)

    with pytest.raises(_ProviderError):
        await retry_api_call(factory, max_retries=999, base_delay=0.01)
    assert calls["count"] == HARD_MAX_RETRIES + 1


@pytest.mark.asyncio
async def test_retry_elapsed_budget_is_respected_for_timeouts(monkeypatch):
    async def fake_sleep(delay: float) -> None:
        pytest.fail("a zero-budget retry must not sleep")

    monkeypatch.setattr("server.agent.llm_reliability.asyncio.sleep", fake_sleep)
    calls = {"count": 0}

    async def factory():
        calls["count"] += 1
        raise TimeoutError("provider read timeout")

    with pytest.raises(TimeoutError):
        await retry_api_call(factory, max_retries=3, base_delay=1.0, max_elapsed_seconds=0.0)
    assert calls["count"] == 1


@pytest.mark.asyncio
async def test_default_budget_does_not_retry_a_120s_timeout(monkeypatch):
    """A timeout at the configured research ceiling is not retried past budget."""
    clock = {"now": 0.0}
    monkeypatch.setattr("server.agent.llm_reliability.time.monotonic", lambda: clock["now"])
    monkeypatch.setattr("server.agent.llm_reliability.asyncio.sleep", lambda d: pytest.fail("must not retry"))
    calls = {"count": 0}

    async def factory():
        calls["count"] += 1
        clock["now"] += 120.0  # as if the 120 s provider read timed out
        raise TimeoutError("provider read timeout")

    with pytest.raises(TimeoutError):
        await retry_api_call(factory, max_retries=3, base_delay=1.0)
    assert calls["count"] == 1


def test_sync_retry_retries_timeout_then_succeeds(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr("server.agent.llm_reliability.time.sleep", lambda d: sleeps.append(d))
    calls = {"count": 0}

    def factory():
        calls["count"] += 1
        if calls["count"] == 1:
            raise APITimeoutError("timeout")
        return "ok"

    assert retry_call(factory, max_retries=2, base_delay=0.5) == "ok"
    assert calls["count"] == 2
    assert sleeps == [0.5]


def test_sync_retry_never_falls_back_on_non_retryable_error(monkeypatch):
    monkeypatch.setattr("server.agent.llm_reliability.time.sleep", lambda d: pytest.fail("no retry"))
    calls = {"count": 0}

    def factory():
        calls["count"] += 1
        raise _ProviderError(400)

    with pytest.raises(_ProviderError):
        retry_call(factory, max_retries=4)
    assert calls["count"] == 1


def test_governed_model_retries_transient_provider_errors(monkeypatch):
    """The real provider model path retries instead of failing on first 503."""
    pytest.importorskip("langchain_openai")
    from langchain_core.messages import AIMessage, HumanMessage
    from langchain_core.outputs import ChatGeneration, ChatResult

    from server.agent.governed_chat_model import GovernedChatOpenAI

    class _Call:
        def settle(self, usage=None) -> None:
            return None

    import contextlib

    @contextlib.contextmanager
    def fake_model_call(*args, **kwargs):
        yield _Call()

    monkeypatch.setattr("server.agent.governed_chat_model.model_call", fake_model_call)
    sleeps: list[float] = []
    monkeypatch.setattr("server.agent.llm_reliability.time.sleep", lambda d: sleeps.append(d))

    calls = {"count": 0}

    def flaky_generate(self, messages, stop=None, run_manager=None, **kwargs):
        calls["count"] += 1
        if calls["count"] < 3:
            raise _ProviderError(503)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="done"))])

    monkeypatch.setattr("langchain_openai.ChatOpenAI._generate", flaky_generate)

    model = GovernedChatOpenAI(
        model="reliability-test-model",
        api_key="fictional-key",
        base_url="https://example.invalid/v1",
        max_retries=0,
    )
    result = model._generate([HumanMessage(content="research")])
    assert calls["count"] == 3
    assert sleeps == [1.0, 2.0]
    assert result.generations[0].message.content == "done"


# ── Governor fail-closed ────────────────────────────────────────────


class _DownRedis:
    def ping(self):
        raise ConnectionError("redis down")


class _FlakyRedis:
    def __init__(self) -> None:
        self.down = False

    def ping(self):
        if self.down:
            raise ConnectionError("redis down")
        return True

    def eval(self, *args, **kwargs):
        if self.down:
            raise ConnectionError("redis down")
        return [1, "lease", 0, 0, 0, 0]

    def zremrangebyscore(self, *args, **kwargs):
        return 0

    def zcard(self, *args, **kwargs):
        return 0


def _limits() -> QuotaLimits:
    return QuotaLimits(rpm=100, tpm=100_000, max_concurrency=10, reserved_output_tokens=0)


def test_governor_rejects_when_redis_unavailable_under_fail_closed(monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6399/0")
    monkeypatch.setenv("GAOBAO_LLM_GOVERNOR_BACKEND", "redis")
    monkeypatch.setenv("GAOBAO_LLM_GOVERNOR_FAILURE_MODE", "fail_closed")
    g = LLMGovernor(limits=_limits(), redis_client=_DownRedis())
    assert g.backend_name == "fail_closed"
    assert g.required_redis is True
    with pytest.raises(LLMQuotaExceeded) as exc:
        g.acquire("phase14")
    assert exc.value.reason == "redis_unavailable"


def test_governor_runtime_outage_never_switches_to_local(monkeypatch):
    monkeypatch.setenv("GAOBAO_LLM_GOVERNOR_FAILURE_MODE", "fail_closed")
    client = _FlakyRedis()
    g = LLMGovernor(limits=_limits(), redis_client=client, force_backend="redis")
    assert g.backend_name == "redis"
    lease = g.acquire("phase14-runtime")
    g.settle(lease)
    client.down = True
    with pytest.raises(LLMQuotaExceeded) as exc:
        g.acquire("phase14-runtime")
    assert exc.value.reason == "redis_unavailable"
    assert g.backend_name == "redis"


# ── Journal failure / cancellation consistency ──────────────────────


@pytest.fixture
def journal(tmp_path):
    from server.agent.admissions_research_taskrun import ResearchJournal

    tmp_path.chmod(0o700)
    return ResearchJournal(tmp_path / "research.sqlite")


@pytest.fixture(autouse=True)
def research_model_config(monkeypatch):
    monkeypatch.setenv("RESEARCH_LLM_PROVIDER", "openai")
    monkeypatch.setenv("RESEARCH_LLM_API_KEY", "fictional-test-key")
    monkeypatch.setenv("RESEARCH_LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("RESEARCH_LLM_MODEL", "approved-model")


@pytest.fixture
def approved_run(journal):
    spec = {
        "scope": {
            "school_ids": [101, 102],
            "major_id": 42,
            "province": "广东",
            "subject_type": "物理",
            "batch": "本科",
            "year_from": 2022,
            "year_to": 2024,
        },
        "model_id": "openai:approved-model",
        "dataset_ref": "approved-catalog-v1",
        "image_id": "sha256:" + "a" * 64,
        "approval_ref": "review-2026-001",
    }
    item = journal.create("operator", "phase14-request-001", spec)
    journal.approve(item["run_id"], "admin", item["spec_sha256"])
    return journal, item["run_id"], spec


def _raw_state(journal, run_id):
    with journal.tx() as db:
        row = db.execute(
            "SELECT state, lease, deadline, result, failure FROM authorized_research_runs WHERE id=?",
            (run_id,),
        ).fetchone()
        return tuple(row)


def test_provider_failure_marks_failed_and_releases_lease(approved_run):
    from server.agent.admissions_research_taskrun import execute_approved

    journal, run_id, spec = approved_run

    def failing_runner(scope, session_factory, model_id, **kwargs):
        kwargs["lease_guard"]()
        raise APITimeoutError("provider timed out before a verified result")

    result = execute_approved(journal, run_id, spec["dataset_ref"], None, runner=failing_runner)
    assert result["status"] == "FAILED"
    assert result["failure_code"] == "research_execution_failed"
    assert result["result"] is None
    assert _raw_state(journal, run_id)[:3] == ("FAILED", None, None)


def test_process_interrupt_releases_lease_instead_of_staying_running(approved_run):
    from server.agent.admissions_research_taskrun import execute_approved

    journal, run_id, spec = approved_run

    def interrupted_runner(scope, session_factory, model_id, **kwargs):
        kwargs["lease_guard"]()
        raise KeyboardInterrupt("worker interrupted")

    with pytest.raises(KeyboardInterrupt):
        execute_approved(journal, run_id, spec["dataset_ref"], None, runner=interrupted_runner)
    assert _raw_state(journal, run_id)[:3] == ("FAILED", None, None)


def test_cancellation_fences_further_provider_calls(approved_run):
    from server.agent.admissions_research_taskrun import ResearchConflict, execute_approved

    journal, run_id, spec = approved_run
    provider_calls: list[str] = []

    def runner(scope, session_factory, model_id, **kwargs):
        guard = kwargs["lease_guard"]
        # First "provider call" is allowed.
        provider_calls.append("call-1")
        guard()
        # Operator cancels while the first call is in flight.
        journal.cancel(run_id, "operator")
        # The next provider call must be fenced before it is issued.
        guard()
        provider_calls.append("call-2")

    with pytest.raises(ResearchConflict):
        execute_approved(journal, run_id, spec["dataset_ref"], None, runner=runner)

    assert provider_calls == ["call-1"]
    assert journal.get(run_id, "operator")["status"] == "CANCELLED"
    state, lease, deadline, _, _ = _raw_state(journal, run_id)
    assert (state, lease, deadline) == ("CANCELLED", None, None)
