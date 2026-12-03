import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from db.models import AdmissionScore, EnrollmentPlan, School
from server.agent import catalog_research_adapter as adapter
from server.agent.admissions_deepagents import ResearchScope, run_admissions_research
from server.agent.catalog_research_adapter import CatalogResearchError, read_catalog_history, verified_catalog_history

SCOPE = ResearchScope((1, 2), 10, "示例省", "物理", "本科批", 2024, 2024)


def record(school, *, synthetic=False):
    return {
        "id": school,
        "school_id": school,
        "major_id": 10,
        "year": 2024,
        "province": "示例省",
        "subject_type": "物理",
        "batch": "本科批",
        "min_score": 600,
        "max_score": None,
        "min_rank": 2000,
        "synthetic": synthetic,
    }


def test_http_query_projects_exact_scope_and_excludes_synthetic():
    def handler(request):
        assert request.url.path == "/api/v1/catalog/admissions"
        assert request.url.params["province"] == "示例省"
        assert request.url.params["major_id"] == "10"
        school = int(request.url.params["school_id"])
        items = [record(school, synthetic=school == 2)]
        return httpx.Response(
            200, json={"items": items, "count": 1, "total": 1, "has_more": False, "next_cursor": None}
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        rows = read_catalog_history(client, "http://catalog:8081", SCOPE)
    assert rows == [
        {"id": 1, "school_id": 1, "major_id": 10, "year": 2024, "min_score": 600, "max_score": None, "min_rank": 2000}
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"has_more": True, "next_cursor": 1},
        {"total": 2},
        {"items": [dict(record(1), province="其他省")]},
        {"items": [dict(record(1), synthetic=None)]},
    ],
)
def test_incomplete_or_untrusted_response_fails_closed(change):
    page = {"items": [record(1)], "count": 1, "total": 1, "has_more": False, "next_cursor": None}
    page.update(change)
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=page))) as client:
        with pytest.raises(CatalogResearchError):
            read_catalog_history(client, "http://catalog:8081", SCOPE)


def test_unavailable_catalog_fails_without_fallback():
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(503))) as client:
        with pytest.raises(CatalogResearchError):
            read_catalog_history(client, "http://catalog:8081", SCOPE)


def test_lost_lease_stops_before_next_catalog_request():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(
            200, json={"items": [record(1)], "count": 1, "total": 1, "has_more": False, "next_cursor": None}
        )

    def guard():
        if requests:
            raise RuntimeError("lease lost")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(RuntimeError, match="lease lost"):
            read_catalog_history(client, "http://catalog:8081", SCOPE, lease_guard=guard)
    assert len(requests) == 1


def test_trickling_response_exceeds_shared_deadline(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(adapter, "monotonic", lambda: clock[0])
    requests = []

    class Trickle(httpx.SyncByteStream):
        def __iter__(self):
            for _ in range(20):
                clock[0] += 1
                yield b" "

    def handler(request):
        requests.append(request)
        return httpx.Response(200, stream=Trickle())

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(CatalogResearchError, match="deadline"):
            read_catalog_history(client, "http://catalog:8081", SCOPE)
    assert len(requests) == 1
    assert clock[0] <= adapter._CATALOG_DEADLINE_SECONDS + 1


def test_lease_is_checked_while_response_is_streaming():
    chunks = []

    class Stream(httpx.SyncByteStream):
        def __iter__(self):
            chunks.append(1)
            yield b" "
            chunks.append(2)
            yield b" "

    def guard():
        if chunks:
            raise RuntimeError("lease lost in stream")

    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, stream=Stream()))) as client:
        with pytest.raises(RuntimeError, match="lease lost in stream"):
            read_catalog_history(client, "http://catalog:8081", SCOPE, lease_guard=guard)
    assert chunks == [1]


def test_deadline_is_shared_by_all_requests_and_io_timeout_is_bounded(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(adapter, "monotonic", lambda: clock[0])
    requests = []

    class SlowPage(httpx.SyncByteStream):
        def __init__(self, school):
            self.school = school

        def __iter__(self):
            clock[0] += 6
            yield json.dumps(
                {"items": [record(self.school)], "count": 1, "total": 1, "has_more": False, "next_cursor": None}
            ).encode()

    def handler(request):
        requests.append(request)
        assert request.headers["accept-encoding"] == "identity"
        assert all(value <= adapter._IO_TIMEOUT_SECONDS for value in request.extensions["timeout"].values())
        return httpx.Response(200, stream=SlowPage(int(request.url.params["school_id"])))

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(CatalogResearchError, match="deadline"):
            read_catalog_history(client, "http://catalog:8081", SCOPE)
    assert len(requests) == 2


def test_compressed_stream_is_rejected():
    response = httpx.Response(200, headers={"content-encoding": "gzip"}, stream=httpx.ByteStream(b"data"))
    with httpx.Client(transport=httpx.MockTransport(lambda request: response)) as client:
        with pytest.raises(CatalogResearchError, match="content encoding"):
            read_catalog_history(client, "http://catalog:8081", SCOPE)


def test_real_http_read_stall_times_out(monkeypatch):
    monkeypatch.setattr(adapter, "_IO_TIMEOUT_SECONDS", 0.1)
    release = threading.Event()

    class StalledHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "1")
            self.end_headers()
            release.wait(2)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), StalledHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with httpx.Client(trust_env=False) as client:
            with pytest.raises(CatalogResearchError, match="request failed"):
                read_catalog_history(client, f"http://127.0.0.1:{server.server_port}", SCOPE)
    finally:
        release.set()
        server.shutdown()
        thread.join()
        server.server_close()


def test_catalog_observation_must_match_actual_sql():
    engine = create_engine("sqlite://")
    School.__table__.create(engine)
    AdmissionScore.__table__.create(engine)
    with Session(engine) as session:
        session.add(School(id=1, name="虚构学校", province="示例省"))
        session.add(
            AdmissionScore(
                id=1,
                school_id=1,
                major_id=10,
                year=2024,
                province="示例省",
                subject_type="物理",
                batch="本科批",
                min_score=600,
                min_rank=2000,
            )
        )
        session.commit()

        def handler(request):
            items = [record(1)] if request.url.params["school_id"] == "1" else []
            return httpx.Response(
                200,
                json={"items": items, "count": len(items), "total": len(items), "has_more": False, "next_cursor": None},
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            assert verified_catalog_history(session, client, "http://catalog:8081", SCOPE)[0]["min_score"] == 600
            session.query(AdmissionScore).filter_by(id=1).one().min_score = 601
            session.flush()
            with pytest.raises(CatalogResearchError, match="differs from SQL"):
                verified_catalog_history(session, client, "http://catalog:8081", SCOPE)
    engine.dispose()


@pytest.mark.parametrize("catalog_score, expected", [(600, "VERIFIED_RESEARCH"), (601, "BLOCKED"), (None, "BLOCKED")])
def test_research_delegation_calls_catalog_and_requires_sql_agreement(monkeypatch, catalog_score, expected):
    requests = []

    class CatalogHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            if catalog_score is None:
                self.send_response(503)
                self.end_headers()
                return
            args = parse_qs(urlsplit(self.path).query)
            school = int(args["school_id"][0])
            item = dict(record(school), min_score=catalog_score)
            body = json.dumps(
                {"items": [item], "count": 1, "total": 1, "has_more": False, "next_cursor": None}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for table in (School.__table__, AdmissionScore.__table__, EnrollmentPlan.__table__):
        table.create(engine)
    with Session(engine) as session:
        for school in (1, 2):
            session.add(School(id=school, name=f"虚构学校{school}", province="示例省"))
            session.add(
                AdmissionScore(
                    id=school,
                    school_id=school,
                    major_id=10,
                    year=2024,
                    province="示例省",
                    subject_type="物理",
                    batch="本科批",
                    min_score=600,
                    min_rank=2000,
                )
            )
            session.add(
                EnrollmentPlan(
                    school_id=school,
                    major_id=10,
                    year=2024,
                    province="示例省",
                    batch="本科批",
                    plan_count=1,
                    subject_requirement="物理",
                )
            )
        session.commit()

    def factory(_model, tools, subagents):
        class Agent:
            def invoke(self, *_args, **_kwargs):
                receipts = {}
                for agent in subagents:
                    result = agent["runnable"].invoke({"messages": [{"role": "user", "content": "research"}]})
                    receipts[agent["name"]] = json.loads(result["messages"][-1].content)["receipt"]
                tools[0](receipts["admission-history"], receipts["enrollment-plans"])
                return {"messages": []}

        return Agent()

    server = ThreadingHTTPServer(("127.0.0.1", 0), CatalogHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("ADMISSIONS_RESEARCH_CATALOG_URL", f"http://127.0.0.1:{server.server_port}")
    try:
        with pytest.raises(ValueError, match="authorization"):
            run_admissions_research(SCOPE, lambda: Session(engine), "openai:test-model", approval_ref="test")
        assert not requests
        report = run_admissions_research(
            SCOPE,
            lambda: Session(engine),
            "openai:test-model",
            approval_ref="test",
            authorized=True,
            model_authorized=True,
            agent_factory=factory,
        )
        assert requests
        assert report["status"] == expected
        if expected == "BLOCKED":
            assert report["error"] == "research_failed"
            assert "evidence" not in report
        else:
            assert [row["min_score"] for row in report["evidence"]["admission-history"]] == [600, 600]
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
        engine.dispose()
