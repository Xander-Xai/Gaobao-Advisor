"""Bounded Catalog history read for the existing admissions research scope.

Catalog observations are untrusted until compared with the research SQL reader.
This module does not select or authorize a research run.
"""

from __future__ import annotations

import json
from time import monotonic
from urllib.parse import urlsplit

import httpx

from server.agent.admissions_deepagents import MAX_ROWS, ResearchScope, read_research_rows

_FIELDS = ("id", "school_id", "major_id", "year", "min_score", "max_score", "min_rank")
_MAX_RESPONSE_BYTES = 1024 * 1024
_CATALOG_DEADLINE_SECONDS = 10.0
_IO_TIMEOUT_SECONDS = 2.0


class CatalogResearchError(RuntimeError):
    """The observation is unavailable, incomplete, or inconsistent."""


def read_catalog_history(client: httpx.Client, base_url: str, scope: ResearchScope, *, lease_guard=None) -> list[dict]:
    """Read complete slices within a cooperative overall deadline.

    Synchronous HTTPX calls cannot be interrupted while blocked. Each request is
    issued with a per-request socket timeout capped at ``_IO_TIMEOUT_SECONDS``
    and the remaining ``_CATALOG_DEADLINE_SECONDS`` budget, so a slow DNS/header
    phase cannot exceed the socket cap and a whole multi-page read still aborts
    once the cooperative deadline is spent. The deadline is checked between
    pages and before parsing each response.
    """
    url = urlsplit(base_url)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or url.username
        or url.password
        or url.path not in ("", "/")
        or url.query
        or url.fragment
    ):
        raise ValueError("Catalog base URL must be an HTTP(S) origin")
    rows = []
    seen = set()
    deadline = monotonic() + _CATALOG_DEADLINE_SECONDS

    def check_budget():
        if lease_guard is not None:
            lease_guard()
        if monotonic() >= deadline:
            raise CatalogResearchError("Catalog deadline exceeded")

    for school in scope.school_ids:
        for year in range(scope.year_from, scope.year_to + 1):
            check_budget()
            params = {
                "school_id": school,
                "major_id": scope.major_id,
                "year": year,
                "province": scope.province,
                "subject_type": scope.subject_type,
                "batch": scope.batch,
                "limit": MAX_ROWS,
            }
            try:
                with client.stream(
                    "GET",
                    base_url.rstrip("/") + "/api/v1/catalog/admissions",
                    params=params,
                    timeout=min(_IO_TIMEOUT_SECONDS, max(0.001, deadline - monotonic())),
                    headers={"Accept-Encoding": "identity"},
                    follow_redirects=False,
                ) as response:
                    check_budget()
                    response.raise_for_status()
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise CatalogResearchError("Unsupported Catalog content encoding")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        check_budget()
                        body.extend(chunk)
                        if len(body) > _MAX_RESPONSE_BYTES:
                            raise CatalogResearchError("Catalog response exceeds byte budget")
                    check_budget()
                page = json.loads(body)
            except (httpx.HTTPError, ValueError) as exc:
                raise CatalogResearchError("Catalog request failed") from exc
            if (
                not isinstance(page, dict)
                or not isinstance(page.get("items"), list)
                or type(page.get("count")) is not int
                or type(page.get("total")) is not int
                or page["count"] != len(page["items"])
                or page["total"] != page["count"]
                or page.get("has_more") is not False
                or page.get("next_cursor") is not None
                or page["count"] > MAX_ROWS
            ):
                raise CatalogResearchError("Incomplete Catalog response")
            for item in page["items"]:
                if not isinstance(item, dict):
                    raise CatalogResearchError("Invalid Catalog row")
                expected = {
                    "school_id": school,
                    "major_id": scope.major_id,
                    "year": year,
                    "province": scope.province,
                    "subject_type": scope.subject_type,
                    "batch": scope.batch,
                }
                if (
                    any(item.get(k) != v or type(item.get(k)) is not type(v) for k, v in expected.items())
                    or type(item.get("synthetic")) is not bool
                    or type(item.get("id")) is not int
                    or item["id"] < 1
                    or item["id"] in seen
                    or any(
                        k not in item or (item[k] is not None and type(item[k]) is not int)
                        for k in ("min_score", "max_score", "min_rank")
                    )
                ):
                    raise CatalogResearchError("Invalid or out-of-scope Catalog row")
                seen.add(item["id"])
                if not item["synthetic"]:
                    rows.append({k: item[k] for k in _FIELDS})
                    if len(rows) > MAX_ROWS:
                        raise CatalogResearchError("Research scope exceeds row budget")
    check_budget()
    return sorted(rows, key=lambda row: (row["school_id"], row["year"], row["id"]))


def verified_catalog_history(
    session, client: httpx.Client, base_url: str, scope: ResearchScope, *, lease_guard=None
) -> list[dict]:
    """Fail closed unless Catalog agrees exactly with the authoritative SQL read."""
    rows = read_catalog_history(client, base_url, scope, lease_guard=lease_guard)
    if lease_guard is not None:
        lease_guard()
    if rows != read_research_rows(session, scope, "admission-history"):
        raise CatalogResearchError("Catalog observation differs from SQL evidence")
    return rows


def _validate_origin(base_url: str) -> None:
    url = urlsplit(base_url)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or url.username
        or url.password
        or url.path not in ("", "/")
        or url.query
        or url.fragment
    ):
        raise ValueError("Catalog base URL must be an HTTP(S) origin")


def read_catalog_screen(
    client: httpx.Client,
    base_url: str,
    *,
    province: str,
    subject_type: str,
    from_year: int | None = None,
    to_year: int | None = None,
    school_id: int | None = None,
    major_id: int | None = None,
    batch: str | None = None,
    min_score_gte: int | None = None,
    min_score_lte: int | None = None,
    min_rank_gte: int | None = None,
    min_rank_lte: int | None = None,
    level: str | None = None,
    school_type: str | None = None,
    limit: int = 50,
    lease_guard=None,
) -> dict:
    """Bounded, read-only Java screening observation for a Python agent tool.

    One request, one bounded page: if the result is paginated the caller must
    narrow the scope instead of silently treating a partial page as complete.
    Synthetic rows are excluded; provenance is carried through, never invented.
    """
    _validate_origin(base_url)
    if limit < 1 or limit > MAX_ROWS:
        raise ValueError(f"limit must be between 1 and {MAX_ROWS}")
    deadline = monotonic() + _CATALOG_DEADLINE_SECONDS

    def check_budget():
        if lease_guard is not None:
            lease_guard()
        if monotonic() >= deadline:
            raise CatalogResearchError("Catalog deadline exceeded")

    params = {
        "province": province,
        "subject_type": subject_type,
        "from_year": from_year,
        "to_year": to_year,
        "school_id": school_id,
        "major_id": major_id,
        "batch": batch,
        "min_score_gte": min_score_gte,
        "min_score_lte": min_score_lte,
        "min_rank_gte": min_rank_gte,
        "min_rank_lte": min_rank_lte,
        "level": level,
        "school_type": school_type,
        "limit": limit,
    }
    params = {k: v for k, v in params.items() if v is not None}
    check_budget()
    try:
        with client.stream(
            "GET",
            base_url.rstrip("/") + "/api/v1/catalog/screen",
            params=params,
            timeout=min(_IO_TIMEOUT_SECONDS, max(0.001, deadline - monotonic())),
            headers={"Accept-Encoding": "identity"},
            follow_redirects=False,
        ) as response:
            check_budget()
            response.raise_for_status()
            if response.headers.get("content-encoding", "identity").lower() != "identity":
                raise CatalogResearchError("Unsupported Catalog content encoding")
            body = bytearray()
            for chunk in response.iter_bytes():
                check_budget()
                body.extend(chunk)
                if len(body) > _MAX_RESPONSE_BYTES:
                    raise CatalogResearchError("Catalog response exceeds byte budget")
            check_budget()
        page = json.loads(body)
    except (httpx.HTTPError, ValueError) as exc:
        raise CatalogResearchError("Catalog screening request failed") from exc

    if (
        not isinstance(page, dict)
        or not isinstance(page.get("items"), list)
        or type(page.get("count")) is not int
        or type(page.get("total")) is not int
        or page["count"] != len(page["items"])
        or page["total"] < page["count"]
        or type(page.get("has_more")) is not bool
        or (page.get("has_more") and not isinstance(page.get("next_cursor"), int))
        or page["count"] > limit
    ):
        raise CatalogResearchError("Incomplete Catalog screening response")
    provenance = page.get("provenance") if isinstance(page.get("provenance"), dict) else {}
    rows = []
    synthetic_filtered = 0
    for item in page["items"]:
        if (
            not isinstance(item, dict)
            or type(item.get("id")) is not int
            or type(item.get("school_id")) is not int
            or type(item.get("year")) is not int
            or type(item.get("synthetic")) is not bool
        ):
            raise CatalogResearchError("Invalid Catalog screening row")
        if item["synthetic"]:
            synthetic_filtered += 1
            continue
        rows.append(
            {
                "source_id": f"admission_scores:{item['id']}",
                "school_id": item["school_id"],
                "school_name": item.get("school_name"),
                "major_id": item.get("major_id"),
                "major_name": item.get("major_name"),
                "province": item.get("province"),
                "year": item["year"],
                "batch": item.get("batch"),
                "subject_type": item.get("subject_type"),
                "min_score": item.get("min_score"),
                "min_rank": item.get("min_rank"),
            }
        )
    return {
        "data_profile": "CATALOG_SCREEN",
        "items": rows,
        "count": len(rows),
        "total_reported": page["total"],
        "synthetic_rows_filtered": synthetic_filtered,
        "has_more": page["has_more"],
        "next_cursor": page.get("next_cursor"),
        "provenance": provenance,
    }
