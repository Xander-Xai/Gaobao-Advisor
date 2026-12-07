"""Deterministic SYNTHETIC demo dataset generator.

Every record produced by this module is fabricated. The schools, majors,
provinces, cities, scores and ranks below are invented placeholders. They do
not correspond to any real institution, programme or admissions outcome, and
must never be used to inform a real education decision.

Design constraints:

* **Reproducible** — driven by a fixed seed, so two runs produce byte-identical
  data and CI can assert on it.
* **Self-labelling** — every table carries a provenance marker so a consumer
  reading the database (not just the README) can tell it is synthetic.
* **Unmistakably fake** — institution names use an explicit fictional
  marker and provinces are invented, so the data cannot be mistaken for a real
  admissions table even if detached from this repository.

Run with::

    python -m scripts.seed_demo_data --db data/demo.db --reset
"""

from __future__ import annotations

import argparse

import json
import os
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

from config.constants import DEMO_PROVINCES
from server.agent.synthetic_fixtures import (
    DATASET_VERSION as DATASET_VERSION,
    DEMO_CITIES as DEMO_CITIES,
    DEMO_MAJORS as DEMO_MAJORS,
    DEMO_SCHOOLS as DEMO_SCHOOLS,
    DEMO_YEAR as DEMO_YEAR,
    DEMO_YEARS as DEMO_YEARS,
    RANDOM_SEED as RANDOM_SEED,
    SYNTHETIC_MARKER as SYNTHETIC_MARKER,
    SYNTHETIC_NOTICE as SYNTHETIC_NOTICE,
)

DEMO_SUBJECT_TYPES = ["物理类", "历史类"]


def _seeded_random() -> random.Random:
    return random.Random(RANDOM_SEED)


def build_payload() -> dict:
    """Return the full synthetic dataset as plain dicts.

    Pure function of :data:`RANDOM_SEED` — no I/O, no database access.
    """
    rng = _seeded_random()

    schools = [
        {
            "name": name,
            "province": province,
            "city": city,
            "level": level,
            "school_type": school_type,
            "is_985": is_985,
            "is_211": is_211,
            "is_double_first_class": is_dfc,
            "ranking": 10 + idx * 7,
            "website": None,
            "description": SYNTHETIC_NOTICE,
            "special_type": SYNTHETIC_MARKER,
            "data_source_note": "合成演示数据，无真实来源",
        }
        for idx, (name, province, city, level, school_type, is_985, is_211, is_dfc) in enumerate(DEMO_SCHOOLS)
    ]

    majors = [
        {
            "name": name,
            "category": category,
            "sub_category": sub_category,
            "employment_rate": employment_rate,
            "avg_salary": avg_salary,
            "median_salary": median,
            "salary_range": json.dumps({"low": int(median * 0.8), "high": int(median * 1.35)}, ensure_ascii=False),
            "top_industries": json.dumps(["示例行业·甲", "示例行业·乙", "示例行业·丙"], ensure_ascii=False),
            "employment_locations": json.dumps([DEMO_CITIES[prov][0] for prov in DEMO_CITIES], ensure_ascii=False),
            "postgraduate_rate": round(rng.uniform(0.15, 0.45), 3),
            "overseas_rate": round(rng.uniform(0.02, 0.12), 3),
            "description": SYNTHETIC_NOTICE,
            "job_directions": json.dumps(["示例岗位·甲", "示例岗位·乙"], ensure_ascii=False),
            "is_hot": 1 if rng.random() > 0.6 else 0,
            "education_level": "本科",
        }
        for (name, category, sub_category, employment_rate, avg_salary, median) in DEMO_MAJORS
    ]

    admission_scores = []
    for school_idx, school in enumerate(schools):
        for major_idx, major in enumerate(majors):
            if (school_idx + major_idx) % 3 != 0:
                continue
            for province in DEMO_PROVINCES:
                subject_type = DEMO_SUBJECT_TYPES[(school_idx + major_idx) % 2]
                # Keep the subject type and province stable across years so the
                # trend view compares like with like. The yearly drift is
                # synthetic, not a real admissions pattern.
                base = 520 + school_idx * 6 - major_idx * 2
                for year_offset, year in enumerate(DEMO_YEARS):
                    min_score = max(300, min(750, base + year_offset * 3 + rng.randint(-6, 6)))
                    max_score = min(750, min_score + rng.randint(18, 45))
                    admission_scores.append(
                        {
                            "school_idx": school_idx,
                            "major_idx": major_idx,
                            "province": province,
                            "year": year,
                            "batch": "本科批",
                            "standardized_batch": "本科批",
                            "subject_type": subject_type,
                            "min_score": min_score,
                            "avg_score": round((min_score + max_score) / 2, 1),
                            "max_score": max_score,
                            "min_rank": rng.randint(1_200, 88_000),
                            "plan_count": rng.randint(20, 180),
                        }
                    )

    enrollment_plans = []
    for school_idx, school in enumerate(schools):
        for major_idx, major in enumerate(majors):
            if (school_idx * 2 + major_idx) % 4 != 0:
                continue
            for province in DEMO_PROVINCES[:2]:
                for year in DEMO_YEARS:
                    enrollment_plans.append(
                        {
                            "school_idx": school_idx,
                            "major_idx": major_idx,
                            "province": province,
                            "year": year,
                            "plan_count": rng.randint(15, 120),
                            "subject_requirement": "物理必选" if major_idx % 2 == 0 else "不限",
                            "batch": "本科批",
                            "duration": 4,
                            "tuition": rng.choice([5000, 6000, 7000, 8000]),
                        }
                    )

    subject_rankings = []
    for school_idx, school in enumerate(schools):
        for category in sorted({m["category"] for m in majors}):
            subject_rankings.append(
                {
                    "school_idx": school_idx,
                    "major_category": category,
                    "ranking_source": "示例排名（合成）",
                    "ranking_year": DEMO_YEAR,
                    "ranking_position": rng.randint(5, 60),
                    "grade": rng.choice(["A", "A-", "B+", "B", "B-"]),
                }
            )

    return {
        "metadata": {
            "marker": SYNTHETIC_MARKER,
            "notice": SYNTHETIC_NOTICE,
            "seed": RANDOM_SEED,
            "years": list(DEMO_YEARS),
            "latest_year": DEMO_YEAR,
            "dataset_version": DATASET_VERSION,
            "disclaimer": "本数据集为程序生成的虚构数据，不可用于真实志愿决策。",
        },
        "schools": schools,
        "majors": majors,
        "admission_scores": admission_scores,
        "enrollment_plans": enrollment_plans,
        "subject_rankings": subject_rankings,
    }


def _bind_database_url(url: str):
    """Bind ``db.database`` and the ORM to ``url`` in place.

    ``db.database`` builds its engine at import time. Re-importing the package
    would create a second set of ORM classes and break callers holding the
    first, so the existing module is rebound instead.
    """
    from sqlalchemy.orm import sessionmaker

    import db.database as database

    url = database._normalize_url(url)  # noqa: SLF001 - shared validation source
    os.environ["DATABASE_URL"] = url
    if getattr(database, "DATABASE_URL", None) == url:
        return database.engine, database.SessionLocal

    engine = database._create_engine(url)  # noqa: SLF001 - reuse dialect handling
    database.engine = engine
    database.DATABASE_URL = url
    database.IS_SQLITE = database._is_sqlite(url)  # noqa: SLF001
    database.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, database.SessionLocal


def _bind_engine(db_path: Path):
    return _bind_database_url(f"sqlite:///{db_path.resolve()}")


def _current_counts(session) -> dict[str, int]:
    from db.models import AdmissionScore, EnrollmentPlan, Major, School, SubjectRanking

    return {
        "schools": int(session.query(School).count()),
        "majors": int(session.query(Major).count()),
        "admission_scores": int(session.query(AdmissionScore).count()),
        "enrollment_plans": int(session.query(EnrollmentPlan).count()),
        "subject_rankings": int(session.query(SubjectRanking).count()),
    }


def seed_database(
    db_path: str | Path | None = None,
    reset: bool = False,
    *,
    database_url: str | None = None,
    create_schema: bool = True,
) -> dict[str, int]:
    """Create schema and load the synthetic dataset. Returns row counts.

    Args:
        db_path: target SQLite file (ignored when ``database_url`` is given).
        reset: delete an existing SQLite file first. Refused for MySQL/other
            non-SQLite URLs: no unconditional destructive reset.
        database_url: explicit SQLAlchemy URL (e.g. mysql+pymysql://...). The
            seed is idempotent: if schools already exist it returns counts
            without inserting duplicates.
        create_schema: create missing tables with ``Base.metadata.create_all``.
            Set to ``False`` after Alembic has created the schema; this proves
            the seed does not depend on an implicit ``create_all`` bootstrap.
    """
    import db.database as database

    url = database_url
    if url is None:
        if db_path is None:
            raise ValueError("either db_path or database_url is required")
        target = Path(db_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{target.resolve()}"
    else:
        url = database._normalize_url(url)  # noqa: SLF001

    if reset:
        if not url.startswith("sqlite"):
            raise ValueError("refusing --reset for a non-SQLite database; use migrations/manual cleanup")
        existing_path = database._sqlite_path_from_url(url)  # noqa: SLF001
        if existing_path and Path(existing_path).exists():
            Path(existing_path).unlink()

    _engine, SessionLocal = _bind_database_url(url)

    from db.database import Base
    from db.models import (
        AdmissionScore,
        DatasetSnapshot,
        EnrollmentPlan,
        Major,
        School,
        SubjectRanking,
    )

    # SQLite demo bootstrap creates the schema; MySQL production deployments
    # run Alembic first and pass create_schema=False.
    if create_schema:
        Base.metadata.create_all(bind=database.engine)
    if database.IS_SQLITE:
        sqlite_path = database._sqlite_path_from_url(url)  # noqa: SLF001
        if sqlite_path:
            database._lock_db_permissions(sqlite_path)  # noqa: SLF001

    session = SessionLocal()
    try:
        existing = int(session.query(School).count())
        if existing:
            counts = _current_counts(session)
            print(f"database already contains {existing} school(s); skipping seed")
            return counts

        payload = build_payload()
        schools = [School(**row) for row in payload["schools"]]
        session.add_all(schools)
        session.flush()

        majors = [Major(**row) for row in payload["majors"]]
        session.add_all(majors)
        session.flush()

        session.add_all(
            [
                AdmissionScore(
                    school_id=schools[row["school_idx"]].id,
                    major_id=majors[row["major_idx"]].id,
                    province=row["province"],
                    year=row["year"],
                    batch=row["batch"],
                    standardized_batch=row["standardized_batch"],
                    subject_type=row["subject_type"],
                    min_score=row["min_score"],
                    avg_score=row["avg_score"],
                    max_score=row["max_score"],
                    min_rank=row["min_rank"],
                    plan_count=row["plan_count"],
                )
                for row in payload["admission_scores"]
            ]
        )
        session.add_all(
            [
                EnrollmentPlan(
                    school_id=schools[row["school_idx"]].id,
                    major_id=majors[row["major_idx"]].id,
                    province=row["province"],
                    year=row["year"],
                    plan_count=row["plan_count"],
                    subject_requirement=row["subject_requirement"],
                    batch=row["batch"],
                    duration=row["duration"],
                    tuition=row["tuition"],
                )
                for row in payload["enrollment_plans"]
            ]
        )
        session.add_all(
            [
                SubjectRanking(
                    school_id=schools[row["school_idx"]].id,
                    major_category=row["major_category"],
                    ranking_source=row["ranking_source"],
                    ranking_year=row["ranking_year"],
                    ranking_position=row["ranking_position"],
                    grade=row["grade"],
                )
                for row in payload["subject_rankings"]
            ]
        )
        metadata = payload["metadata"]
        session.add(
            DatasetSnapshot(
                id=1,
                dataset_version=metadata["dataset_version"],
                profile="SYNTHETIC_DEMO",
                source_note=SYNTHETIC_NOTICE,
                generated_at=datetime.now(timezone.utc).replace(tzinfo=None),
                year_from=min(metadata["years"]),
                year_to=max(metadata["years"]),
                seed=RANDOM_SEED,
                is_synthetic=1,
            )
        )
        session.commit()

        counts = {
            "schools": len(payload["schools"]),
            "majors": len(payload["majors"]),
            "admission_scores": len(payload["admission_scores"]),
            "enrollment_plans": len(payload["enrollment_plans"]),
            "subject_rankings": len(payload["subject_rankings"]),
        }
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed the SYNTHETIC demo database")
    parser.add_argument("--db", default="data/demo.db", help="target SQLite path")
    parser.add_argument("--database-url", default="", help="explicit SQLAlchemy URL (e.g. mysql+pymysql://...)")
    parser.add_argument("--reset", action="store_true", help="delete existing SQLite db first")
    parser.add_argument("--json-out", default="", help="also write payload metadata as JSON")
    parser.add_argument(
        "--no-create-schema",
        action="store_true",
        help="do not run create_all; require an existing migrated schema",
    )
    args = parser.parse_args(argv)

    payload = build_payload()

    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"wrote payload: {out}")

    counts = seed_database(
        args.db,
        reset=args.reset,
        database_url=args.database_url or None,
        create_schema=not args.no_create_schema,
    )
    print(f"{SYNTHETIC_MARKER}: {SYNTHETIC_NOTICE}")
    for table, count in counts.items():
        print(f"  {table:<20} {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
