"""Session HMAC token authentication — lightweight session ownership proof.

No full auth system needed: the client receives a signed token on first
contact and must present it on subsequent requests. Prevents session_id
enumeration attacks.

Production requirement: SESSION_SECRET must be set explicitly.
When running with multiple workers (gunicorn/uvicorn workers > 1),
each worker must share the same SESSION_SECRET or session tokens
will fail verification across workers.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import time

logger = logging.getLogger(__name__)

_SECRET: str | None = None

# Explicit session-token lifetime. Tokens are now ``v1.<exp>.<hmac>``.
# The legacy deterministic token (plain HMAC of the session id, no expiry) is
# denied by default. A bounded migration window is open only when explicitly
# enabled *and* a valid future cutoff epoch is configured; no cutoff, an
# invalid cutoff or an expired cutoff all fail closed.
_DEFAULT_TOKEN_TTL_SECONDS = 7 * 24 * 60 * 60
_MAX_TOKEN_TTL_SECONDS = 30 * 24 * 60 * 60
_LEGACY_TRUE = {"1", "true", "yes", "on"}


def _token_ttl_seconds() -> int:
    raw = os.getenv("GAOBAO_SESSION_TOKEN_TTL_SECONDS", str(_DEFAULT_TOKEN_TTL_SECONDS)).strip()
    try:
        ttl = int(raw)
    except (TypeError, ValueError):
        ttl = _DEFAULT_TOKEN_TTL_SECONDS
    return max(60, min(ttl, _MAX_TOKEN_TTL_SECONDS))


def _legacy_tokens_allowed() -> bool:
    """Return True only inside an explicit, bounded legacy migration window.

    Migration is opt-in: ``GAOBAO_SESSION_TOKEN_ALLOW_LEGACY`` must be truthy and
    ``GAOBAO_SESSION_TOKEN_LEGACY_CUTOFF`` must be a valid future Unix epoch.
    A missing, invalid or already-expired cutoff denies legacy tokens, so the
    historical unexpiring token cannot be used by default.
    """
    enabled = os.getenv("GAOBAO_SESSION_TOKEN_ALLOW_LEGACY", "").strip().lower()
    if enabled not in _LEGACY_TRUE:
        return False
    cutoff = os.getenv("GAOBAO_SESSION_TOKEN_LEGACY_CUTOFF", "").strip()
    if not cutoff:
        return False
    try:
        cutoff_epoch = int(cutoff)
    except (TypeError, ValueError):
        return False
    return int(time.time()) <= cutoff_epoch


def _get_secret() -> bytes:
    """Return the HMAC signing secret."""
    global _SECRET
    if _SECRET is None:
        _SECRET = os.getenv("SESSION_SECRET", "")
        if not _SECRET:
            _SECRET = _load_or_generate_secret()
    return _SECRET.encode()


def _load_or_generate_secret() -> str:
    """Load secret from file or generate a new one.

    In production (APP_ENV=production), missing SESSION_SECRET is fatal and is
    checked *before* the development file fallback, so a leftover
    ``data/.session_secret`` can never quietly stand in for an explicit
    production secret. In development, the generated secret is persisted to
    ``data/.session_secret`` so restarts and multiple local workers share it.
    """
    env = os.getenv("APP_ENV", "development")
    secret_file = os.path.join("data", ".session_secret")

    # Production: require an explicit SESSION_SECRET, regardless of any file.
    if env == "production":
        raise RuntimeError(
            "SESSION_SECRET must be set in production. Set it via environment variable before starting the server."
        )

    # Try to load existing secret from file
    if os.path.exists(secret_file):
        with open(secret_file, encoding="utf-8") as f:
            secret = f.read().strip()
        if secret:
            logger.info("Loaded session secret from %s", secret_file)
            return secret

    # Development: generate and persist
    secret = secrets.token_hex(32)
    try:
        os.makedirs(os.path.dirname(secret_file), exist_ok=True)
        with open(secret_file, "w", encoding="utf-8") as f:
            f.write(secret)
        os.chmod(secret_file, 0o600)
        logger.warning(
            "SESSION_SECRET not set — generated ephemeral secret at %s. Set SESSION_SECRET in .env for production.",
            secret_file,
        )
    except OSError as e:
        logger.warning("Could not persist session secret: %s", e)
    return secret


def ensure_secret_ready() -> None:
    """Resolve the session secret at startup so a misconfiguration fails fast.

    In production a missing ``SESSION_SECRET`` raises here (during app
    lifespan) instead of surfacing later as broken session verification on the
    first user request.
    """
    _get_secret()


def _sign(session_id: str, expires_at: int) -> str:
    return hmac.new(_get_secret(), f"{session_id}.{expires_at}".encode(), hashlib.sha256).hexdigest()


def create_session_token(session_id: str) -> str:
    """Create an HMAC-SHA256 token with an explicit expiry for ``session_id``."""
    expires_at = int(time.time()) + _token_ttl_seconds()
    return f"v1.{expires_at}.{_sign(session_id, expires_at)}"


def verify_session_token(session_id: str, token: str | None) -> bool:
    """Verify the token matches ``session_id`` and has not expired.

    Legacy deterministic tokens are accepted only while the migration window is
    open; see ``_legacy_tokens_allowed``. Returns False on any error.
    """
    if not session_id or not token:
        return False
    try:
        if token.startswith("v1."):
            parts = token.split(".")
            if len(parts) != 3:
                return False
            _, expires_raw, digest = parts
            expires_at = int(expires_raw)
            if expires_at < int(time.time()):
                return False
            return hmac.compare_digest(_sign(session_id, expires_at), digest)
        if not _legacy_tokens_allowed():
            return False
        expected = create_legacy_session_token(session_id)
        return hmac.compare_digest(expected, token)
    except Exception:
        return False


def create_legacy_session_token(session_id: str) -> str:
    """Pre-V5.1 deterministic token (no expiry). Kept for migration checks only."""
    return hmac.new(_get_secret(), session_id.encode(), hashlib.sha256).hexdigest()


def bearer_token(authorization: str | None) -> str | None:
    """Extract the raw token from an ``Authorization: Bearer <token>`` header.

    Returns ``None`` when the header is absent or malformed, so callers can
    distinguish "no credential supplied" from "credential supplied but wrong".
    """
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return authorization.removeprefix("Bearer ").strip() or None


def require_session_auth(session_id: str, authorization: str | None) -> None:
    """Raise HTTP 401 unless the Bearer token proves ownership of ``session_id``.

    Single shared guard used by every endpoint that reads or writes
    session-scoped data (profile, report, feedback, highlight). Reuses the
    existing HMAC session-token mechanism — no separate account system.
    """
    from fastapi import HTTPException

    token = bearer_token(authorization)
    if token is None:
        raise HTTPException(status_code=401, detail="Missing session token")
    if not verify_session_token(session_id, token):
        raise HTTPException(status_code=401, detail="Invalid or expired session token")
