"""Redis-backed governor tests.

Skipped when no Redis is reachable. The two-instance test proves that quota is
shared through Redis, not held only in one process's memory.
"""

import os
import uuid

import pytest

from server.services.llm_governor import LLMGovernor, LLMQuotaExceeded, QuotaLimits


def _redis():
    # CI exposes the disposable Redis as REDIS_TEST_URL (host port 6380); keep
    # the dedicated override for local runs and fall back to the default port.
    url = os.getenv("GAOBAO_GOVERNOR_TEST_REDIS_URL") or os.getenv("REDIS_TEST_URL") or "redis://127.0.0.1:6379/0"
    try:
        import redis

        client = redis.Redis.from_url(url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1)
        client.ping()
        return client
    except Exception:
        return None


redis_client = _redis()
pytestmark = pytest.mark.skipif(redis_client is None, reason="Redis is not reachable for governor tests")


def _cleanup(provider: str) -> None:
    keys = list(redis_client.scan_iter(f"gaobao:llm:v1:{provider}:*"))
    if keys:
        redis_client.delete(*keys)


def test_two_instances_share_rpm_quota():
    provider = "testshared-" + uuid.uuid4().hex[:8]
    limits = QuotaLimits(rpm=3, tpm=1_000_000, max_concurrency=10, reserved_output_tokens=0)
    g1 = LLMGovernor(limits=limits, redis_client=redis_client)
    g2 = LLMGovernor(limits=limits, redis_client=redis_client)
    assert g1.backend_name == g2.backend_name == "redis"
    leases = [g1.acquire(provider) for _ in range(2)]
    leases.append(g2.acquire(provider))
    with pytest.raises(LLMQuotaExceeded) as exc:
        g2.acquire(provider)
    assert exc.value.reason == "rpm"
    for lease in leases:
        g1.settle(lease)
    _cleanup(provider)


def test_two_instances_share_concurrency():
    provider = "testconc-" + uuid.uuid4().hex[:8]
    limits = QuotaLimits(rpm=100, tpm=1_000_000, max_concurrency=2, reserved_output_tokens=0)
    g1 = LLMGovernor(limits=limits, redis_client=redis_client)
    g2 = LLMGovernor(limits=limits, redis_client=redis_client)
    a = g1.acquire(provider)
    b = g2.acquire(provider)
    with pytest.raises(LLMQuotaExceeded) as exc:
        g1.acquire(provider)
    assert exc.value.reason == "concurrency"
    g1.settle(a)
    c = g2.acquire(provider)
    for lease in (b, c):
        g2.settle(lease)
    _cleanup(provider)


def test_unreachable_redis_falls_back_to_local():
    provider = "testdown-" + uuid.uuid4().hex[:8]
    import redis

    bad = redis.Redis.from_url("redis://127.0.0.1:6399/0", socket_connect_timeout=0.2, socket_timeout=0.2)
    limits = QuotaLimits(rpm=100, tpm=1_000_000, max_concurrency=10, reserved_output_tokens=0)
    governor = LLMGovernor(limits=limits, redis_client=bad, force_backend=None)
    # The constructor's ping fails, so it must have chosen the local backend.
    assert governor.backend_name == "local"
    lease = governor.acquire(provider)
    governor.settle(lease)
