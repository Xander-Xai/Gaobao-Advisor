"""
Content-Security-Policy Middleware with Nonce Support.

Generates a unique nonce for each request and injects it into:
1. CSP header (script-src 'nonce-xxx')
2. HTML response (via meta tag or inline script attribute)

This eliminates the need for 'unsafe-inline' in script-src, improving security.

Usage:
    from server.middleware.csp import CSPMiddleware

    app.add_middleware(CSPMiddleware)
"""

from __future__ import annotations

import base64
import os
import re
from collections.abc import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class CSPMiddleware(BaseHTTPMiddleware):
    """Middleware to add CSP header with per-request nonce."""

    def __init__(
        self,
        app,
        policy: str | None = None,
        nonce_length: int = 16,
    ):
        """Initialize CSP middleware.

        Args:
            app: ASGI application
            policy: CSP policy template (use {nonce} placeholder)
            nonce_length: Length of nonce in bytes (default 16)
        """
        super().__init__(app)
        self.nonce_length = nonce_length

        # Default policy with nonce placeholder
        self.policy_template = policy or (
            "default-src 'self'; "
            "script-src 'self' 'nonce-{nonce}'; "
            "style-src 'self' 'nonce-{nonce}'; "
            "img-src 'self' data:; "
            "connect-src 'self' ws: wss:; "
            "font-src 'self';"
        )

    def _generate_nonce(self) -> str:
        """Generate a cryptographically secure nonce."""
        return base64.b64encode(os.urandom(self.nonce_length)).decode("ascii")

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process request and add CSP header with nonce."""
        # Generate nonce for this request
        nonce = self._generate_nonce()

        # Call next middleware/handler
        response = await call_next(request)

        # Only modify HTML responses
        content_type = response.headers.get("content-type", "")
        if "text/html" not in content_type:
            return response

        # Respect explicit CSP opt-outs and never nonce-stamp report exports
        # (they may contain user-controlled content).
        if response.headers.get("content-security-policy"):
            return response
        if request.url.path.startswith("/api/v1/report/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; script-src 'none'; style-src 'unsafe-inline'"
            )
            return response

        # Build CSP header with nonce
        csp_header = self.policy_template.format(nonce=nonce)

        # Add CSP header
        response.headers["Content-Security-Policy"] = csp_header

        # Extract body whether the response is buffered or streaming.
        if hasattr(response, "body"):
            raw_body = response.body
            is_streaming = False
        elif hasattr(response, "body_iterator"):
            chunks = []
            async for chunk in response.body_iterator:
                chunks.append(chunk.encode("utf-8") if isinstance(chunk, str) else chunk)
            raw_body = b"".join(chunks)
            is_streaming = True
        else:
            return response

        # Inject nonce into HTML (for inline scripts/styles)
        body = raw_body.decode("utf-8")

        # Add nonce to <script> tags without src
        body = re.sub(
            r"<script\b([^>]*)>",
            lambda m: f'<script{m.group(1)} nonce="{nonce}">' if "src=" not in m.group(1) else f"<script{m.group(1)}>",
            body,
            flags=re.IGNORECASE,
        )

        # Add nonce to <style> tags (opening tags only; closing tags carry no
        # attributes). Case-insensitive HTML is valid, so match it explicitly.
        body = re.sub(r"<style\b([^>]*)>", f'<style\\1 nonce="{nonce}">', body, flags=re.IGNORECASE)

        encoded = body.encode("utf-8")
        if is_streaming:
            from starlette.responses import Response as StarletteResponse

            headers = {
                key: value for key, value in response.headers.items() if key.lower() != "content-length"
            }
            raw_headers = [
                (name, value)
                for name, value in getattr(response, "raw_headers", [])
                if name.lower() not in {b"content-length", b"content-security-policy"}
            ]
            res = StarletteResponse(
                content=encoded,
                status_code=response.status_code,
                background=response.background,
            )
            res.raw_headers = [
                *raw_headers,
                (b"content-security-policy", csp_header.encode("latin-1")),
                (b"content-length", str(len(encoded)).encode("latin-1")),
            ]
            return res

        # Update response body
        response.body = encoded
        response.headers["content-length"] = str(len(response.body))

        return response


# ── Helper Functions ────────────────────────────────────────


def get_csp_nonce_from_request(request: Request) -> str | None:
    """Extract nonce from request state (set by middleware)."""
    return getattr(request.state, "csp_nonce", None)
