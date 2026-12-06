"""Read-only audit for duplicate business keys in ``admission_scores``.

Business key::

    (school_id, province, year, batch, subject_type, COALESCE(major_id, 0))

Rows with ``major_id IS NULL`` are school-level scores and therefore use the
same partition as ``major_id = 0``. The tool only runs ``SELECT`` statements.
It never deletes, updates or merges rows automatically.

Usage::

    python scripts/admissions_duplicate_audit.py --db-url sqlite:///data/gaokao.db
    python scripts/admissions_duplicate_audit.py --db-url "$DATABASE_URL" --json --limit 50
    python scripts/admissions_duplicate_audit.py --db-url "$DATABASE_URL" --plan dup-plan.json

``--plan`` writes a proposed survivor/merge plan for an operator to review. It
is a report only; applying it is a manual, reviewed database change.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Engine

BUSINESS_KEY = ("school_id", "province", "year", "batch", "subject_type")
MAJOR_KEY_EXPRESSION = "COALESCE(major_id, 0)"
PAYLOAD_FIELDS = (
    "major_id",
    "standardized_batch",
    "min_score",
    "avg_score",
    "max_score",
    "min_rank",
    "plan_count",
)
STATEMENT_TIMEOUT_SECONDS = 60


def _null_safe_clause(column: str, value: Any, params: dict[str, Any]) -> str:
    if value is None:
        return f"{column} IS NULL"
    params[column] = value
    return f"{column} = :{column}"


def _group_totals(connection: sa.Connection) -> tuple[int, int]:
    key_columns = ", ".join(BUSINESS_KEY)
    sql = sa.text(
        f"""
        SELECT COUNT(*) AS group_count, COALESCE(SUM(row_count), 0) AS row_count
        FROM (
            SELECT COUNT(*) AS row_count
            FROM admission_scores
            GROUP BY {key_columns}, {MAJOR_KEY_EXPRESSION}
            HAVING COUNT(*) > 1
        ) AS duplicate_groups
        """
    )
    row = connection.execute(sql).one()
    return int(row.group_count), int(row.row_count)


def _fetch_duplicate_groups(connection: sa.Connection, limit: int | None) -> list[dict[str, Any]]:
    key_columns = ", ".join(BUSINESS_KEY)
    sql = f"""
        SELECT {key_columns}, {MAJOR_KEY_EXPRESSION} AS major_key, COUNT(*) AS row_count
        FROM admission_scores
        GROUP BY {key_columns}, {MAJOR_KEY_EXPRESSION}
        HAVING COUNT(*) > 1
        ORDER BY row_count DESC, {key_columns}, major_key
    """
    if limit is not None and limit >= 0:
        sql += f" LIMIT {int(limit)}"
    rows = connection.execute(sa.text(sql)).mappings().all()
    return [dict(row) for row in rows]


def _fetch_group_rows(connection: sa.Connection, group: dict[str, Any]) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"major_key": group["major_key"]}
    clauses = [
        _null_safe_clause("school_id", group["school_id"], params),
        _null_safe_clause("province", group["province"], params),
        _null_safe_clause("year", group["year"], params),
        _null_safe_clause("batch", group["batch"], params),
        _null_safe_clause("subject_type", group["subject_type"], params),
        f"{MAJOR_KEY_EXPRESSION} = :major_key",
    ]
    selected = ", ".join(("id", *PAYLOAD_FIELDS))
    sql = sa.text(
        f"""
        SELECT {selected}
        FROM admission_scores
        WHERE {" AND ".join(clauses)}
        ORDER BY id
        """
    )
    return [dict(row) for row in connection.execute(sql, params).mappings().all()]


def _field_values(rows: list[dict[str, Any]]) -> dict[str, list[Any]]:
    values: dict[str, list[Any]] = {}
    for field in PAYLOAD_FIELDS:
        seen: list[Any] = []
        for row in rows:
            value = row.get(field)
            if not any(value == existing for existing in seen):
                seen.append(value)
        values[field] = seen
    return values


def _is_identical(rows: list[dict[str, Any]]) -> bool:
    signatures = {tuple(row.get(field) for field in PAYLOAD_FIELDS) for row in rows}
    return len(signatures) <= 1


def _choose_survivor(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def score(row: dict[str, Any]) -> tuple[int, int]:
        completeness = sum(1 for field in PAYLOAD_FIELDS if row.get(field) is not None)
        return (completeness, -int(row["id"]))

    best = max(rows, key=score)
    return {
        "id": int(best["id"]),
        "reason": "most non-null business fields, lowest id on ties",
    }


def _describe_group(group: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    identical = _is_identical(rows)
    fields = _field_values(rows)
    conflicting_fields = [field for field, values in fields.items() if len(values) > 1]
    survivor = _choose_survivor(rows)
    duplicate_ids = [int(row["id"]) for row in rows if int(row["id"]) != survivor["id"]]
    business_key = {**{key: group[key] for key in BUSINESS_KEY}, "major_key": group["major_key"]}

    description = {
        "business_key": business_key,
        "row_count": int(group["row_count"]),
        "classification": "identical" if identical else "conflicting",
        "conflicting_fields": conflicting_fields,
        "survivor": survivor,
        "rows": rows,
    }
    if identical:
        description["proposed_action"] = "keep_one_row_after_operator_confirmation"
        description["candidate_redundant_ids"] = duplicate_ids
        description["suggested_merge"] = {
            "type": "keep_one_row",
            "keep_id": survivor["id"],
            "candidate_redundant_ids": duplicate_ids,
        }
    else:
        description["proposed_action"] = "manual_field_merge_required"
        description["candidate_redundant_ids"] = []
        description["suggested_merge"] = {
            "type": "manual_field_merge",
            "keep_id": survivor["id"],
            "conflicting_fields": conflicting_fields,
            "field_values": {
                field: [{"id": int(row["id"]), "value": row.get(field)} for row in rows] for field in conflicting_fields
            },
        }
    return description


def build_report(engine: Engine, limit: int | None = None) -> dict[str, Any]:
    with engine.connect() as connection:
        total_groups, total_rows = _group_totals(connection)
        groups = _fetch_duplicate_groups(connection, limit)
        described = [_describe_group(group, _fetch_group_rows(connection, group)) for group in groups]

    identical_groups = sum(1 for group in described if group["classification"] == "identical")
    conflicting_groups = sum(1 for group in described if group["classification"] == "conflicting")
    examined_groups = len(described)
    examined_rows = sum(group["row_count"] for group in described)

    return {
        "table": "admission_scores",
        "business_key": [*BUSINESS_KEY, "COALESCE(major_id, 0)"],
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "read_only": True,
        "database_writes": False,
        "limit": limit,
        "summary": {
            "duplicate_groups": total_groups,
            "duplicate_rows": total_rows,
            "examined_groups": examined_groups,
            "examined_rows": examined_rows,
            "unexamined_groups": max(total_groups - examined_groups, 0),
            "identical_groups": identical_groups,
            "conflicting_groups": conflicting_groups,
            "has_duplicates": total_groups > 0,
        },
        "groups": described,
        "limitations": [
            "This tool is read-only and never deletes, updates or merges rows.",
            "A survivor choice is a proposal only; conflicting values require an operator decision.",
            "Schema, backup and rollback remain the operator's responsibility.",
        ],
    }


def _plan_payload(report: dict[str, Any]) -> dict[str, Any]:
    return {
        "tool": "admissions_duplicate_audit",
        "table": report["table"],
        "business_key": report["business_key"],
        "generated_at": report["generated_at"],
        "mode": "review_only_no_database_writes",
        "summary": report["summary"],
        "groups": report["groups"],
        "limitations": report["limitations"],
    }


def _print_summary(report: dict[str, Any], plan_path: Path | None) -> None:
    summary = report["summary"]
    print("Duplicate audit: admission_scores grouped by COALESCE(major_id, 0)")
    print(f"  duplicate groups : {summary['duplicate_groups']}")
    print(f"  duplicate rows   : {summary['duplicate_rows']}")
    print(f"  identical groups : {summary['identical_groups']}")
    print(f"  conflicting groups: {summary['conflicting_groups']}")
    if summary["unexamined_groups"]:
        print(f"  not examined     : {summary['unexamined_groups']} (increase --limit to inspect)")
    if plan_path is not None:
        print(f"  review plan      : {plan_path}")
    print("  database writes  : none (read-only audit)")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--db-url",
        default=os.getenv("ADMISSIONS_AUDIT_DB_URL") or os.getenv("DATABASE_URL"),
        help="SQLAlchemy URL (default: ADMISSIONS_AUDIT_DB_URL, then DATABASE_URL)",
    )
    parser.add_argument("--json", action="store_true", help="emit the full report as JSON")
    parser.add_argument("--limit", type=int, default=None, help="maximum duplicate groups to inspect (default: all)")
    parser.add_argument(
        "--plan",
        type=Path,
        default=None,
        help="write a proposed survivor/merge plan JSON for operator review (no DB writes)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="accepted for clarity; the tool is always read-only and never performs destructive actions",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if not args.db_url:
        parser.error("--db-url is required (or set ADMISSIONS_AUDIT_DB_URL / DATABASE_URL)")
    if args.limit is not None and args.limit < 0:
        parser.error("--limit must be >= 0")

    engine = sa.create_engine(args.db_url, future=True)
    try:
        report = build_report(engine, limit=args.limit)
    except Exception as exc:  # noqa: BLE001 - do not leak credentials from the URL
        message = {"error_type": type(exc).__name__, "error": "audit failed; check the database URL and schema"}
        if args.json:
            print(json.dumps(message, ensure_ascii=False))
        else:
            print(f"audit failed ({type(exc).__name__}); check the database URL and schema", file=sys.stderr)
        return 2
    finally:
        engine.dispose()

    if args.plan is not None:
        args.plan.write_text(
            json.dumps(_plan_payload(report), ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n",
            encoding="utf-8",
        )

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True, default=str))
    else:
        _print_summary(report, args.plan)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
