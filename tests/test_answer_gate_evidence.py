"""Deterministic numeric gate treats the structured card as evidence too."""

from server.routes.answer_gate import _deterministic_gate_issues, _unsupported_numbers


def test_number_only_in_structured_result_is_bound():
    state = {"structured_result": {"matched_schools": [{"min_score": 555}]}}
    assert _unsupported_numbers(state, "参考线555分。") is False


def test_invented_number_is_still_unsupported():
    state = {"structured_result": {"matched_schools": [{"min_score": 555}]}}
    assert _unsupported_numbers(state, "参考线699分。") is True


def test_relative_delta_is_not_an_unverified_score_claim():
    state = {"structured_result": {"matched_schools": [{"min_score": 520}]}}
    # "低5分" / "差10分" are deltas, not admissions score claims.
    assert _unsupported_numbers(state, "你的分数比参考线低5分。") is False
    assert _unsupported_numbers(state, "比参考线差10分。") is False
    assert _unsupported_numbers(state, "参考线520分，低5分。") is False


def test_year_scope_mismatch_is_gated():
    state = {
        "input_text": "示例省·甲物理类2024年515分能上哪些大学？",
        "data_query_results": {"match_schools": [{"min_score": 508, "year": 2025}]},
    }
    issues = _deterministic_gate_issues(state, "2025年参考线508分。")
    assert "YEAR_SCOPE_MISMATCH" in issues


def test_same_year_is_not_gated():
    state = {
        "input_text": "示例省·甲物理类2025年515分能上哪些大学？",
        "data_query_results": {"match_schools": [{"min_score": 508, "year": 2025}]},
    }
    issues = _deterministic_gate_issues(state, "2025年参考线508分。")
    assert "YEAR_SCOPE_MISMATCH" not in issues
