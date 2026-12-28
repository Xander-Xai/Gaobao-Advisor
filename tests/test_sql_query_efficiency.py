"""Regression tests for SQL N+1 loads, nested dual DB sessions and duplicate rank work.

Ticket 05: data catalog and legacy data-query paths must issue bounded SQL
queries per request, hold only one DB session per legacy call, and compute the
user rank once when building a volunteer table.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from db import crud as crud_module
from db.database import Base
from db.models import AdmissionScore, EnrollmentPlan, Major, School
from legacy import gaokao_data
from server.services.data_catalog import search_plans, search_scores
from tests.conftest import _seed as seed_synthetic_payload


def _count_queries(engine, fn):
    statements: list[str] = []

    def _before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", _before_cursor_execute)
    try:
        result = fn()
    finally:
        event.remove(engine, "before_cursor_execute", _before_cursor_execute)
    return result, statements


@pytest.fixture
def catalog_factory(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'catalog-n-plus-one.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    with factory() as session:
        school = School(
            name="查询测试大学（合成）",
            province="测试省甲",
            city="测试市",
            level="985",
            school_type="综合",
        )
        session.add(school)
        session.flush()
        majors = [
            Major(name=f"测试专业{i:02d}（合成）", category="工学", sub_category="测试类")
            for i in range(20)
        ]
        session.add_all(majors)
        session.flush()
        session.add_all(
            [
                AdmissionScore(
                    school_id=school.id,
                    major_id=major.id,
                    province="测试省甲",
                    year=2025,
                    batch="本科批",
                    subject_type="物理类",
                    min_score=600 + i,
                    avg_score=610 + i,
                    max_score=620 + i,
                    min_rank=1000 + i,
                    plan_count=10 + i,
                )
                for i, major in enumerate(majors)
            ]
        )
        session.add_all(
            [
                EnrollmentPlan(
                    school_id=school.id,
                    major_id=major.id,
                    province="测试省甲",
                    year=2025,
                    plan_count=10 + i,
                    subject_requirement="物理必选",
                    batch="本科批",
                    duration=4,
                    tuition=5000,
                )
                for i, major in enumerate(majors)
            ]
        )
        session.commit()
    try:
        yield factory, engine
    finally:
        engine.dispose()


def test_search_scores_query_count_is_bounded(catalog_factory):
    factory, engine = catalog_factory
    with factory() as session:
        result, statements = _count_queries(
            engine,
            lambda: search_scores(
                session,
                school_name="查询测试大学（合成）",
                province="测试省甲",
                limit=200,
            ),
        )
    assert len(result["items"]) == 20
    assert {item["major"] for item in result["items"]} == {
        f"测试专业{i:02d}（合成）" for i in range(20)
    }
    assert len(statements) <= 3, f"expected <=3 queries, got {len(statements)}"


def test_search_plans_query_count_is_bounded(catalog_factory):
    factory, engine = catalog_factory
    with factory() as session:
        result, statements = _count_queries(
            engine,
            lambda: search_plans(
                session,
                school_name="查询测试大学（合成）",
                province="测试省甲",
                year=2025,
                limit=200,
            ),
        )
    assert len(result["items"]) == 20
    assert {item["major"] for item in result["items"]} == {
        f"测试专业{i:02d}（合成）" for i in range(20)
    }
    assert len(statements) <= 3, f"expected <=3 queries, got {len(statements)}"


@pytest.fixture
def legacy_factory(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as session:
        seed_synthetic_payload(session)
    monkeypatch.setattr(gaokao_data, "_crud", crud_module)
    yield factory, engine
    engine.dispose()


def _instrument_legacy_sessions(monkeypatch, factory):
    calls: list[int] = []

    def _fake_get_session():
        calls.append(1)
        return factory()

    monkeypatch.setattr(gaokao_data, "_get_session", _fake_get_session)
    return calls


def test_query_match_schools_v2_uses_single_db_session(legacy_factory, monkeypatch):
    factory, _engine = legacy_factory
    calls = _instrument_legacy_sessions(monkeypatch, factory)
    result = gaokao_data.query_match_schools_v2(
        600, "示例省·甲", "物理", "稳", year=gaokao_data.DATA_YEAR
    )
    assert isinstance(result, list)
    assert len(calls) == 1, f"expected 1 DB session, got {len(calls)}"


def test_query_schools_by_major_uses_single_db_session(legacy_factory, monkeypatch):
    factory, _engine = legacy_factory
    calls = _instrument_legacy_sessions(monkeypatch, factory)
    result = gaokao_data.query_schools_by_major(
        "计算机", "示例省·甲", 600, "物理类", year=gaokao_data.DATA_YEAR
    )
    assert result["major_name"]
    assert len(calls) == 1, f"expected 1 DB session, got {len(calls)}"


def test_generate_volunteer_table_computes_rank_once(legacy_factory, monkeypatch):
    factory, _engine = legacy_factory
    _instrument_legacy_sessions(monkeypatch, factory)
    rank_calls: list[int] = []
    original = gaokao_data.query_yi_fen_yi_duan

    def _counting_rank(*args, **kwargs):
        rank_calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(gaokao_data, "query_yi_fen_yi_duan", _counting_rank)
    table = gaokao_data.generate_volunteer_table(
        600, "示例省·甲", "物理", year=gaokao_data.DATA_YEAR
    )
    assert table["rank"] is not None
    assert len(rank_calls) == 1, f"expected 1 rank computation, got {len(rank_calls)}"


def test_legacy_school_queries_load_school_in_bounded_queries(legacy_factory, monkeypatch):
    factory, engine = legacy_factory
    _instrument_legacy_sessions(monkeypatch, factory)

    eligible, eligible_statements = _count_queries(
        engine,
        lambda: gaokao_data.query_eligible_schools(
            600, "示例省·甲", "物理", year=gaokao_data.DATA_YEAR
        ),
    )
    assert len(eligible) >= 2
    assert len(eligible_statements) <= 2, (
        f"query_eligible_schools expected <=2 queries, got {len(eligible_statements)}"
    )

    plans, plan_statements = _count_queries(
        engine,
        lambda: gaokao_data.query_enrollment_plan(
            "北辰示例科技大学（合成）", "示例省·甲", year=gaokao_data.DATA_YEAR
        ),
    )
    assert len(plans) >= 2
    assert len(plan_statements) <= 4, (
        f"query_enrollment_plan expected <=4 queries, got {len(plan_statements)}"
    )
