"""Shared LLM resource governor (RPM / TPM / concurrency).

Provider calls are admitted by a single Redis Lua script so every API replica
shares one quota. When Redis is not configured the same limits are enforced
in-process (``LocalBackend``); when Redis is configured but unreachable the
failure policy is explicit:

* ``local_fallback`` (default for dev/standard): degrade to the in-process
  limiter so a single instance stays bounded. Shared quota cannot be enforced
  across instances while Redis is down; this is recorded as a metric.
* ``fail_closed`` (forced by the industrial profile): reject the call. Callers
  already degrade safely (chat falls back to a deterministic template, judge is
  unscored, optional summarisation is skipped).

The governor is admission control, not billing. It never invents provider
accounting; token settlement uses the provider's own usage object when present.
"""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

_WINDOW_SECONDS = 60
_TPM_WINDOW_SECONDS = 60

_ACQUIRE_LUA = """
local now = tonumber(ARGV[1])
local rpm_limit = tonumber(ARGV[2])
local tpm_limit = tonumber(ARGV[3])
local reserve = tonumber(ARGV[4])
local conc_limit = tonumber(ARGV[5])
local lease_id = ARGV[6]
local lease_ttl_ms = tonumber(ARGV[7])
local window_ttl = tonumber(ARGV[8])
redis.call('ZREMRANGEBYSCORE', KEYS[3], '-inf', now)
local rpm = tonumber(redis.call('GET', KEYS[1]) or '0')
local tpm = tonumber(redis.call('GET', KEYS[2]) or '0')
local conc = redis.call('ZCARD', KEYS[3])
if rpm + 1 > rpm_limit then
  return {0, 'rpm', 0, rpm, tpm, conc}
end
if reserve > 0 and tpm + reserve > tpm_limit then
  return {0, 'tpm', 0, rpm, tpm, conc}
end
if conc + 1 > conc_limit then
  return {0, 'concurrency', 0, rpm, tpm, conc}
end
rpm = redis.call('INCR', KEYS[1])
if rpm == 1 then redis.call('EXPIRE', KEYS[1], window_ttl) end
if reserve > 0 then
  redis.call('INCRBY', KEYS[2], reserve)
  redis.call('EXPIRE', KEYS[2], window_ttl)
end
redis.call('ZADD', KEYS[3], now + lease_ttl_ms, lease_id)
redis.call('PEXPIRE', KEYS[3], lease_ttl_ms)
return {1, 'ok', 0, rpm, tpm, conc}
"""

_SETTLE_LUA = """
redis.call('ZREM', KEYS[2], ARGV[1])
local delta = tonumber(ARGV[2])
if delta ~= 0 then
  redis.call('INCRBY', KEYS[1], delta)
  redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3]))
end
return 1
"""


class LLMQuotaExceeded(RuntimeError):
    """Raised when admission is refused; ``reason`` is a bounded label."""

    def __init__(self, reason: str, *, retry_after: float | None = None, provider: str = ""):
        super().__init__(f"llm quota exceeded: {reason}")
        self.reason = reason
        self.retry_after = retry_after
        self.provider = provider


@dataclass(frozen=True)
class QuotaLimits:
    rpm: int = 60
    tpm: int = 200_000
    max_concurrency: int = 8
    reserved_output_tokens: int = 1024
    lease_seconds: int = 300


@dataclass
class Lease:
    provider: str
    model: str
    operation: str
    lease_id: str
    reserved_tokens: int
    backend: str
    settled: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


def _env_int(name: str, default: int, *, minimum: int = 1) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default
    return max(minimum, value)


def load_limits() -> QuotaLimits:
    """Operator-supplied local engineering quota, not a provider contract."""
    return QuotaLimits(
        rpm=_env_int("GAOBAO_LLM_GOVERNOR_RPM", 60),
        tpm=_env_int("GAOBAO_LLM_GOVERNOR_TPM", 200_000),
        max_concurrency=_env_int("GAOBAO_LLM_GOVERNOR_MAX_CONCURRENCY", 8),
        reserved_output_tokens=_env_int("GAOBAO_LLM_GOVERNOR_RESERVED_OUTPUT_TOKENS", 1024, minimum=0),
        lease_seconds=_env_int("GAOBAO_LLM_GOVERNOR_LEASE_SECONDS", 300),
    )


def _provider_key(provider: str) -> str:
    safe = "".join(c if c.isalnum() or c in "-_." else "-" for c in (provider or "unknown"))
    return safe[:64] or "unknown"


class LocalBackend:
    """Thread-safe in-process fallback with the same numeric limits."""

    name = "local"

    def __init__(self, limits: QuotaLimits):
        self._limits = limits
        self._lock = threading.Lock()
        self._rpm: deque[float] = deque()
        self._tpm: deque[tuple[float, int]] = deque()
        self._leases: dict[str, float] = {}

    def _prune(self, now: float) -> None:
        while self._rpm and now - self._rpm[0] >= _WINDOW_SECONDS:
            self._rpm.popleft()
        while self._tpm and now - self._tpm[0][0] >= _TPM_WINDOW_SECONDS:
            self._tpm.popleft()
        for lease_id, expiry in list(self._leases.items()):
            if expiry <= now:
                del self._leases[lease_id]

    def _tpm_total(self) -> int:
        return sum(tokens for _, tokens in self._tpm)

    def acquire(self, provider: str, reserve: int, lease_ttl: float) -> tuple[bool, str, float]:
        now = time.monotonic()
        lease_id = provider + ":" + uuid.uuid4().hex
        with self._lock:
            self._prune(now)
            if len(self._leases) + 1 > self._limits.max_concurrency:
                return False, "concurrency", 0.5
            if len(self._rpm) + 1 > self._limits.rpm:
                return False, "rpm", max(0.05, _WINDOW_SECONDS - (now - self._rpm[0]))
            if reserve > 0 and self._tpm_total() + reserve > self._limits.tpm:
                return False, "tpm", max(0.05, _TPM_WINDOW_SECONDS - (now - self._tpm[0][0]))
            self._rpm.append(now)
            if reserve > 0:
                self._tpm.append((now, reserve))
            self._leases[lease_id] = now + lease_ttl
            return True, lease_id, 0.0

    def settle(self, lease_id: str, delta: int) -> None:
        now = time.monotonic()
        with self._lock:
            self._leases.pop(lease_id, None)
            if delta:
                self._tpm.append((now, delta))

    def concurrency(self, provider: str) -> int:
        with self._lock:
            self._prune(time.monotonic())
            return len(self._leases)


class RedisBackend:
    """Redis-backed shared quota. One Lua call atomically admits a request."""

    name = "redis"

    def __init__(self, redis_client, limits: QuotaLimits):
        self._redis = redis_client
        self._limits = limits

    @staticmethod
    def _window(now: float) -> int:
        return int(now // _WINDOW_SECONDS)

    def acquire(self, provider: str, reserve: int, lease_ttl: float) -> tuple[bool, str, float]:
        now = time.time()
        window = self._window(now)
        safe = _provider_key(provider)
        lease_id = uuid.uuid4().hex
        keys = [
            f"gaobao:llm:v1:{safe}:rpm:{window}",
            f"gaobao:llm:v1:{safe}:tpm:{window}",
            f"gaobao:llm:v1:{safe}:conc",
        ]
        result = self._redis.eval(
            _ACQUIRE_LUA,
            3,
            *keys,
            int(now * 1000),
            self._limits.rpm,
            self._limits.tpm,
            reserve,
            self._limits.max_concurrency,
            lease_id,
            int(lease_ttl * 1000),
            _WINDOW_SECONDS + 1,
        )
        granted = result[0] if isinstance(result, (list, tuple)) else result
        reason = result[1] if isinstance(result, (list, tuple)) and len(result) > 1 else "unknown"
        if int(granted) == 1:
            return True, lease_id, 0.0
        if reason in ("rpm", "tpm"):
            retry_after = max(0.05, _WINDOW_SECONDS - (now - window * _WINDOW_SECONDS))
        else:
            retry_after = 0.5
        return False, str(reason), retry_after

    def settle(self, lease_id: str, delta: int, *, provider: str = "") -> None:
        now = time.time()
        window = self._window(now)
        safe = _provider_key(provider)
        self._redis.eval(
            _SETTLE_LUA,
            2,
            f"gaobao:llm:v1:{safe}:tpm:{window}",
            f"gaobao:llm:v1:{safe}:conc",
            lease_id,
            int(delta),
            _WINDOW_SECONDS + 1,
        )

    def concurrency(self, provider: str) -> int:
        safe = _provider_key(provider)
        self._redis.zremrangebyscore(f"gaobao:llm:v1:{safe}:conc", "-inf", int(time.time() * 1000))
        return int(self._redis.zcard(f"gaobao:llm:v1:{safe}:conc"))


def _connect_redis() -> Any | None:
    url = os.getenv("REDIS_URL", "").strip()
    backend = os.getenv("GAOBAO_LLM_GOVERNOR_BACKEND", "auto").strip().lower()
    if backend == "local":
        return None
    if not url.startswith(("redis://", "rediss://")):
        return None
    try:
        import redis

        client = redis.Redis.from_url(url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1)
        client.ping()
        return client
    except Exception:
        logger.warning("LLM governor Redis unavailable; check failure policy", exc_info=True)
        return None


class LLMGovernor:
    def __init__(self, limits: QuotaLimits | None = None, redis_client=None, *, force_backend: str | None = None):
        self.limits = limits or load_limits()
        self._enabled = os.getenv("GAOBAO_LLM_GOVERNOR_ENABLED", "true").strip().lower() not in {
            "0",
            "false",
            "no",
            "off",
        }
        self._failure_mode = os.getenv("GAOBAO_LLM_GOVERNOR_FAILURE_MODE", "local_fallback").strip().lower()
        self._local = LocalBackend(self.limits)
        self._backend = None
        self._redis_client = redis_client
        if force_backend != "local":
            client = redis_client if redis_client is not None else _connect_redis()
            if client is not None:
                try:
                    client.ping()
                except Exception:
                    logger.warning("Configured governor Redis client is unreachable", exc_info=True)
                    client = None
            if client is not None:
                self._backend = RedisBackend(client, self.limits)
        if self._backend is None:
            self._backend = self._local

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def backend_name(self) -> str:
        return self._backend.name

    def _record(self, provider: str, decision: str, reason: str = "") -> None:
        try:
            from server.metrics import record_governor_decision

            record_governor_decision(provider, decision, reason)
        except Exception:
            logger.debug("governor metric failed", exc_info=True)

    def acquire(
        self,
        provider: str,
        *,
        model: str = "",
        operation: str = "chat",
        estimated_input_tokens: int = 0,
        reserved_output_tokens: int | None = None,
    ) -> Lease:
        if not self._enabled:
            return Lease(provider, model, operation, "disabled", 0, "disabled")
        reserve = max(0, int(estimated_input_tokens)) + max(
            0,
            self.limits.reserved_output_tokens if reserved_output_tokens is None else int(reserved_output_tokens),
        )
        lease_ttl = float(self.limits.lease_seconds)
        backend = self._backend
        try:
            granted, info, retry_after = backend.acquire(provider, reserve, lease_ttl)
        except Exception:
            logger.warning("LLM governor acquire failed (%s)", backend.name, exc_info=True)
            self._record(provider, "backend_error", backend.name)
            if backend is self._local or self._failure_mode == "fail_closed":
                raise LLMQuotaExceeded("redis_unavailable", provider=provider) from None
            self._record(provider, "fallback", "local")
            backend = self._local
            granted, info, retry_after = backend.acquire(provider, reserve, lease_ttl)
        if not granted:
            self._record(provider, "rejected", str(info))
            raise LLMQuotaExceeded(str(info), retry_after=retry_after, provider=provider)
        self._record(provider, "admitted", backend.name)
        lease_id = info if backend is self._local else info
        return Lease(
            provider=provider,
            model=model,
            operation=operation,
            lease_id=lease_id,
            reserved_tokens=reserve,
            backend=backend.name,
        )

    def settle(self, lease: Lease, *, input_tokens: int | None = None, output_tokens: int | None = None) -> None:
        if lease.settled or lease.backend in ("disabled",):
            return
        lease.settled = True
        actual = max(0, int(input_tokens or 0)) + max(0, int(output_tokens or 0))
        delta = actual - lease.reserved_tokens
        self._apply_settle(lease, delta)

    def _apply_settle(self, lease: Lease, delta: int) -> None:
        try:
            if isinstance(self._backend, RedisBackend):
                self._backend.settle(lease.lease_id, delta, provider=lease.provider)
            else:
                self._local.settle(lease.lease_id, delta)
        except Exception:
            logger.warning("LLM governor settle failed", exc_info=True)
            try:
                self._local.settle(lease.lease_id, 0)
            except Exception:
                pass

    def release(self, lease: Lease) -> None:
        if lease.settled or lease.backend in ("disabled",):
            return
        lease.settled = True
        self._apply_settle(lease, -lease.reserved_tokens)


_governor: LLMGovernor | None = None
_governor_lock = threading.Lock()


def get_governor() -> LLMGovernor:
    global _governor
    if _governor is None:
        with _governor_lock:
            if _governor is None:
                _governor = LLMGovernor()
    return _governor


def reset_governor() -> None:
    global _governor
    with _governor_lock:
        _governor = None
