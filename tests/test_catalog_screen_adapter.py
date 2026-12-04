"""Contract tests for the Python -> Java catalog screening adapter."""

from __future__ import annotations

import httpx
import pytest

from server.agent.catalog_research_adapter import CatalogResearchError, read_catalog_screen


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _page(items, total=None, has_more=False, next_cursor=None):
    return {
        "items": items,
        "count": len(items),
        "total": total if total is not None else len(items),
        "has_more": has_more,
        "next_cursor": next_cursor,
        "query": {},
        "provenance": {"profile": "SYNTHETIC_DEMO", "synthetic": True},
    }


def _row(row_id, *, synthetic=False):
    return {
        "id": row_id,
        "school_id": 1,
        "school_name": "星河大学（合成）",
        "major_id": 10,
        "major_name": "计算机科学与技术",
        "province": "示例省",
        "year": 2025,
        "batch": "本科一批",
        "subject_type": "物理",
        "min_score": 650,
        "min_rank": 1000,
        "synthetic": synthetic,
    }


def test_read_catalog_screen_filters_synthetic_and_keeps_provenance():
    def handler(request):
        assert request.url.path == "/api/v1/catalog/screen"
        assert request.url.params["province"] == "示例省"
        return httpx.Response(200, json=_page([_row(1), _row(2, synthetic=True)], total=2))

    result = read_catalog_screen(_client(handler), "http://catalog:8081", province="示例省", subject_type="物理")
    assert result["count"] == 1
    assert result["total_reported"] == 2
    assert result["synthetic_rows_filtered"] == 1
    assert result["items"][0]["source_id"] == "admission_scores:1"
    assert result["provenance"]["synthetic"] is True


def test_read_catalog_screen_accepts_bounded_pagination_metadata():
    def handler(request):
        return httpx.Response(200, json=_page([_row(1)], total=5, has_more=True, next_cursor=1))

    result = read_catalog_screen(
        _client(handler), "http://catalog:8081", province="示例省", subject_type="物理", limit=1
    )
    assert result["has_more"] is True
    assert result["next_cursor"] == 1


def test_read_catalog_screen_rejects_inconsistent_count():
    def handler(request):
        bad = _page([_row(1)])
        bad["count"] = 2
        return httpx.Response(200, json=bad)

    with pytest.raises(CatalogResearchError):
        read_catalog_screen(_client(handler), "http://catalog:8081", province="示例省", subject_type="物理")


def test_read_catalog_screen_rejects_non_origin_base_url():
    with pytest.raises(ValueError):
        read_catalog_screen(
            _client(lambda r: httpx.Response(200)), "http://catalog:8081/api", province="p", subject_type="s"
        )
