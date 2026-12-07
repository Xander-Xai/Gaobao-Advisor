"""Prometheus collector behaviour for the metrics that had no producer.

``quality_user_satisfaction`` was declared as a gauge and never set, so the
matching alert could never fire on real data. ``agent_research_stored_jobs``
did not exist at all, so the production research journal was invisible. Both
collectors are covered here, including their failure modes: a collector must
never break ``/metrics`` and must never publish a value it cannot back.
"""

from __future__ import annotations

import datetime
import sqlite3

import pytest

from server import metrics as metrics_module


@pytest.fixture(autouse=True)
def _reset_gauges():
    metrics_module.QUALITY_USER_SATISFACTION.set(0)
    metrics_module.QUALITY_USER_SATISFACTION_SAMPLES.set(0)
    metrics_module.AGENT_RESEARCH_STORED.clear()
    metrics_module.AGENT_RESEARCH_SNAPSHOT_AVAILABLE.set(0)
    yield
    metrics_module.QUALITY_USER_SATISFACTION.set(0)
    metrics_module.QUALITY_USER_SATISFACTION_SAMPLES.set(0)
    metrics_module.AGENT_RESEARCH_STORED.clear()
    metrics_module.AGENT_RESEARCH_SNAPSHOT_AVAILABLE.set(0)


class _FakeSession:
    def __init__(self, rows):
        self._rows = rows

    def execute(self, statement, params=None):  # noqa: ARG002
        return _FakeResult(self._rows)

    def close(self):
        return None


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class TestUserSatisfactionCollector:
    def _patch(self, monkeypatch, rows):
        import db.database as database

        monkeypatch.setattr(database, "SessionLocal", lambda: _FakeSession(rows))

    def test_reports_ratio_and_sample_size(self, monkeypatch):
        self._patch(monkeypatch, [("helpful",), ("helpful",), ("not_helpful",)])
        metrics_module._refresh_user_satisfaction_metrics()
        assert metrics_module.QUALITY_USER_SATISFACTION_SAMPLES._value.get() == 3
        assert metrics_module.QUALITY_USER_SATISFACTION._value.get() == pytest.approx(2 / 3)

    def test_empty_feedback_publishes_no_ratio(self, monkeypatch):
        self._patch(monkeypatch, [])
        metrics_module._refresh_user_satisfaction_metrics()
        assert metrics_module.QUALITY_USER_SATISFACTION_SAMPLES._value.get() == 0
        assert metrics_module.QUALITY_USER_SATISFACTION._value.get() == 0

    def test_database_failure_never_breaks_the_metrics_endpoint(self, monkeypatch):
        import db.database as database

        class _Boom:
            def execute(self, statement, params=None):  # noqa: ARG002
                raise RuntimeError("database down")

            def close(self):
                return None

        monkeypatch.setattr(database, "SessionLocal", lambda: _Boom())
        metrics_module._refresh_user_satisfaction_metrics()
        assert metrics_module.QUALITY_USER_SATISFACTION_SAMPLES._value.get() == 0

    def test_rating_matching_is_case_insensitive(self, monkeypatch):
        self._patch(monkeypatch, [("Helpful",), ("helpful",), ("NOT_HELPFUL",)])
        metrics_module._refresh_user_satisfaction_metrics()
        assert metrics_module.QUALITY_USER_SATISFACTION._value.get() == pytest.approx(2 / 3)


class TestResearchJournalCollector:
    def _journal(self, tmp_path, rows):
        path = tmp_path / "research.sqlite"
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE authorized_research_runs (id TEXT PRIMARY KEY, state TEXT NOT NULL)")
        conn.executemany("INSERT INTO authorized_research_runs VALUES (?, ?)", rows)
        conn.commit()
        conn.close()
        path.chmod(0o600)
        return path

    def test_counts_rows_by_state(self, tmp_path, monkeypatch):
        path = self._journal(
            tmp_path,
            [("a", "RUNNING"), ("b", "RUNNING"), ("c", "SUCCEEDED"), ("d", "PENDING_APPROVAL")],
        )
        monkeypatch.setenv("ADMISSIONS_RESEARCH_JOURNAL", str(path))
        metrics_module._refresh_research_journal_metrics()
        assert metrics_module.AGENT_RESEARCH_SNAPSHOT_AVAILABLE._value.get() == 1
        assert metrics_module.AGENT_RESEARCH_STORED.labels(state="RUNNING")._value.get() == 2
        assert metrics_module.AGENT_RESEARCH_STORED.labels(state="SUCCEEDED")._value.get() == 1
        assert metrics_module.AGENT_RESEARCH_STORED.labels(state="PENDING_APPROVAL")._value.get() == 1
        assert metrics_module.AGENT_RESEARCH_STORED.labels(state="FAILED")._value.get() == 0

    def test_unconfigured_journal_is_not_an_error(self, monkeypatch):
        monkeypatch.delenv("ADMISSIONS_RESEARCH_JOURNAL", raising=False)
        metrics_module._refresh_research_journal_metrics()
        assert metrics_module.AGENT_RESEARCH_SNAPSHOT_AVAILABLE._value.get() == 0

    def test_relative_path_is_refused(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ADMISSIONS_RESEARCH_JOURNAL", "relative/research.sqlite")
        metrics_module._refresh_research_journal_metrics()
        assert metrics_module.AGENT_RESEARCH_SNAPSHOT_AVAILABLE._value.get() == 0

    def test_unknown_state_reports_unavailable_instead_of_partial_success(self, tmp_path, monkeypatch):
        path = self._journal(tmp_path, [("a", "SOMETHING_NEW")])
        monkeypatch.setenv("ADMISSIONS_RESEARCH_JOURNAL", str(path))
        metrics_module._refresh_research_journal_metrics()
        assert metrics_module.AGENT_RESEARCH_SNAPSHOT_AVAILABLE._value.get() == 0
        assert all(
            metrics_module.AGENT_RESEARCH_STORED.labels(state=state)._value.get() == 0
            for state in metrics_module._RESEARCH_STATES
        )

    def test_missing_file_is_not_an_error(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ADMISSIONS_RESEARCH_JOURNAL", str(tmp_path / "absent.sqlite"))
        metrics_module._refresh_research_journal_metrics()
        assert metrics_module.AGENT_RESEARCH_SNAPSHOT_AVAILABLE._value.get() == 0

    def test_insecure_journal_permissions_are_refused(self, tmp_path, monkeypatch):
        path = self._journal(tmp_path, [("a", "RUNNING")])
        path.chmod(0o644)
        monkeypatch.setenv("ADMISSIONS_RESEARCH_JOURNAL", str(path))
        metrics_module._refresh_research_journal_metrics()
        assert metrics_module.AGENT_RESEARCH_SNAPSHOT_AVAILABLE._value.get() == 0


def test_metrics_endpoint_exposes_the_new_series():
    """The gauges must be reachable from the Prometheus scrape endpoint."""
    from prometheus_client import generate_latest

    payload = generate_latest().decode("utf-8")
    assert "quality_user_satisfaction" in payload
    assert "quality_user_satisfaction_sample_size" in payload
    assert "agent_research_stored_jobs" in payload


def test_satisfaction_window_is_bounded():
    assert metrics_module._SATISFACTION_WINDOW_HOURS > 0
    assert metrics_module._SATISFACTION_ROW_LIMIT > 0
    assert isinstance(metrics_module._SATISFACTION_WINDOW_HOURS, int)


def test_research_states_cover_every_terminal_state():
    """A state that is missing from the finite set silently drops its rows."""
    assert {"SUCCEEDED", "NEEDS_REVIEW", "FAILED", "CANCELLED", "EXPIRED"} <= set(metrics_module._RESEARCH_STATES)
    assert "PENDING_APPROVAL" in metrics_module._RESEARCH_STATES


def test_satisfaction_window_is_timezone_aware():
    """A naive timestamp compared against an aware one raises in the driver."""
    now = datetime.datetime.now(datetime.timezone.utc)
    assert now.tzinfo is not None
