"""Tests for session HMAC token authentication."""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server.auth import create_session_token, verify_session_token


class TestSessionToken:
    def test_create_returns_string(self):
        token = create_session_token("session-123456")
        assert isinstance(token, str)
        assert len(token) > 0

    def test_verify_valid_token(self):
        token = create_session_token("session-123456")
        result = verify_session_token("session-123456", token)
        assert result is True

    def test_verify_wrong_session_id(self):
        token = create_session_token("session-123456")
        result = verify_session_token("session-999999", token)
        assert result is False

    def test_verify_tampered_token(self):
        token = create_session_token("session-123456")
        tampered = token[:-4] + "XXXX"
        result = verify_session_token("session-123456", tampered)
        assert result is False

    def test_verify_empty_token(self):
        result = verify_session_token("session-123456", "")
        assert result is False

    def test_verify_none_token(self):
        result = verify_session_token("session-123456", None)
        assert result is False


class TestSessionTokenExpiry:
    """F09: tokens carry an explicit expiry and legacy migration is bounded."""

    def _with_secret(self, monkeypatch):
        import server.auth as auth

        monkeypatch.setenv("SESSION_SECRET", "unit-test-secret-0123456789abcdef")
        monkeypatch.setattr(auth, "_SECRET", None)
        return auth

    def test_new_token_contains_expiry(self, monkeypatch):
        auth = self._with_secret(monkeypatch)
        token = auth.create_session_token("s1")
        assert token.startswith("v1.")
        assert len(token.split(".")) == 3

    def test_expired_token_rejected(self, monkeypatch):
        import hashlib
        import hmac
        import time

        auth = self._with_secret(monkeypatch)
        secret = b"unit-test-secret-0123456789abcdef"
        past = int(time.time()) - 60
        digest = hmac.new(secret, f"s1.{past}".encode(), hashlib.sha256).hexdigest()
        assert auth.verify_session_token("s1", f"v1.{past}.{digest}") is False

    def test_valid_future_token_accepted(self, monkeypatch):
        import hashlib
        import hmac
        import time

        auth = self._with_secret(monkeypatch)
        secret = b"unit-test-secret-0123456789abcdef"
        future = int(time.time()) + 600
        digest = hmac.new(secret, f"s1.{future}".encode(), hashlib.sha256).hexdigest()
        assert auth.verify_session_token("s1", f"v1.{future}.{digest}") is True

    def test_malformed_v1_token_rejected(self, monkeypatch):
        auth = self._with_secret(monkeypatch)
        assert auth.verify_session_token("s1", "v1.notanint.abc") is False
        assert auth.verify_session_token("s1", "v1.123") is False

    def test_legacy_token_rejected_by_default(self, monkeypatch):
        auth = self._with_secret(monkeypatch)
        monkeypatch.delenv("GAOBAO_SESSION_TOKEN_ALLOW_LEGACY", raising=False)
        monkeypatch.delenv("GAOBAO_SESSION_TOKEN_LEGACY_CUTOFF", raising=False)
        legacy = auth.create_legacy_session_token("s1")
        assert auth.verify_session_token("s1", legacy) is False
        assert auth._legacy_tokens_allowed() is False

    def test_legacy_token_rejected_when_disabled(self, monkeypatch):
        auth = self._with_secret(monkeypatch)
        legacy = auth.create_legacy_session_token("s1")
        monkeypatch.setenv("GAOBAO_SESSION_TOKEN_ALLOW_LEGACY", "false")
        monkeypatch.setenv("GAOBAO_SESSION_TOKEN_LEGACY_CUTOFF", str(int(time.time()) + 600))
        assert auth.verify_session_token("s1", legacy) is False

    def test_legacy_enabled_without_cutoff_rejects(self, monkeypatch):
        auth = self._with_secret(monkeypatch)
        legacy = auth.create_legacy_session_token("s1")
        monkeypatch.setenv("GAOBAO_SESSION_TOKEN_ALLOW_LEGACY", "true")
        monkeypatch.delenv("GAOBAO_SESSION_TOKEN_LEGACY_CUTOFF", raising=False)
        assert auth.verify_session_token("s1", legacy) is False

    def test_legacy_enabled_with_invalid_cutoff_rejects(self, monkeypatch):
        auth = self._with_secret(monkeypatch)
        legacy = auth.create_legacy_session_token("s1")
        monkeypatch.setenv("GAOBAO_SESSION_TOKEN_ALLOW_LEGACY", "true")
        monkeypatch.setenv("GAOBAO_SESSION_TOKEN_LEGACY_CUTOFF", "not-an-epoch")
        assert auth.verify_session_token("s1", legacy) is False

    def test_legacy_cutoff_in_past_rejects(self, monkeypatch):
        auth = self._with_secret(monkeypatch)
        legacy = auth.create_legacy_session_token("s1")
        monkeypatch.setenv("GAOBAO_SESSION_TOKEN_ALLOW_LEGACY", "true")
        monkeypatch.setenv("GAOBAO_SESSION_TOKEN_LEGACY_CUTOFF", str(int(time.time()) - 1))
        assert auth.verify_session_token("s1", legacy) is False

    def test_legacy_accepted_in_explicit_future_window(self, monkeypatch):
        auth = self._with_secret(monkeypatch)
        legacy = auth.create_legacy_session_token("s1")
        monkeypatch.setenv("GAOBAO_SESSION_TOKEN_ALLOW_LEGACY", "true")
        monkeypatch.setenv("GAOBAO_SESSION_TOKEN_LEGACY_CUTOFF", str(int(time.time()) + 600))
        assert auth._legacy_tokens_allowed() is True
        assert auth.verify_session_token("s1", legacy) is True
