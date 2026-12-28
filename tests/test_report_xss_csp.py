"""Regression tests for report SVG stored XSS and CSP nonce hardening."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, Response
from httpx import ASGITransport, AsyncClient

from server.auth import create_session_token
from server.main import app
from server.middleware.csp import CSPMiddleware
from server.report.cover import CoverGenerator
from server.report.exporter import ReportExporter
from server.report.models import Report

PAYLOAD = "<script>alert(1)</script>"


def _bearer(session_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_session_token(session_id)}"}


def test_cover_svg_escapes_untrusted_student_fields():
    report = Report(
        student_name=PAYLOAD,
        province='<img src=x onerror="alert(1)">',
        score=600,
    )
    svg = CoverGenerator.generate_svg(report)
    assert "<script" not in svg.lower()
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in svg
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in svg


def test_report_html_escapes_untrusted_student_fields():
    report = Report(student_name=PAYLOAD, province="<svg onload=alert(1)>", score=600)
    html = ReportExporter.to_html(report)
    assert "<script" not in html.lower()
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<svg onload=alert(1)>" not in html


@pytest.mark.asyncio
async def test_report_endpoints_do_not_stamp_nonce_or_serve_raw_script():
    session_id = "report-xss-session"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        gen = await client.post(
            "/api/v1/report/generate",
            json={"session_id": session_id, "student_name": PAYLOAD},
            headers=_bearer(session_id),
        )
        assert gen.status_code == 200
        report_id = gen.json()["report_id"]

        html_resp = await client.get(f"/api/v1/report/{report_id}/html", headers=_bearer(session_id))
        assert html_resp.status_code == 200
        assert "<script" not in html_resp.text.lower()
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_resp.text
        assert "nonce-" not in html_resp.text
        assert "script-src 'none'" in html_resp.headers.get("content-security-policy", "")

        svg_resp = await client.get(f"/api/v1/report/{report_id}/cover.svg", headers=_bearer(session_id))
        assert svg_resp.status_code == 200
        assert "<script" not in svg_resp.text.lower()
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in svg_resp.text
        svg_csp = svg_resp.headers.get("content-security-policy", "")
        assert "default-src 'none'" in svg_csp
        assert "style-src 'unsafe-inline'" in svg_csp
        assert svg_resp.headers.get("x-content-type-options") == "nosniff"


@pytest.mark.asyncio
async def test_csp_middleware_respects_report_opt_out_and_skips_nonce_stamping():
    test_app = FastAPI()
    test_app.add_middleware(CSPMiddleware)

    @test_app.get("/report-opt-out")
    async def report_opt_out():
        return Response(
            content="<html><body><script>alert(1)</script></body></html>",
            media_type="text/html",
            headers={"Content-Security-Policy": "default-src 'none'; script-src 'none'; style-src 'unsafe-inline'"},
        )

    @test_app.get("/api/v1/report/abc/html")
    async def report_path_without_header():
        return Response(content="<html><body><script>alert(1)</script></body></html>", media_type="text/html")

    @test_app.get("/trusted")
    async def trusted():
        return Response(content="<html><body><script>console.log(1)</script></body></html>", media_type="text/html")

    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        opted_out = await client.get("/report-opt-out")
        assert "nonce=" not in opted_out.text
        assert opted_out.headers["content-security-policy"] == (
            "default-src 'none'; script-src 'none'; style-src 'unsafe-inline'"
        )

        report_path = await client.get("/api/v1/report/abc/html")
        assert "nonce=" not in report_path.text
        assert "script-src 'none'" in report_path.headers.get("content-security-policy", "")

        trusted_resp = await client.get("/trusted")
        assert 'nonce="' in trusted_resp.text
        assert "script-src 'self' 'nonce-" in trusted_resp.headers.get("content-security-policy", "")
