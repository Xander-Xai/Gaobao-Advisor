"""Deterministic numeric gate treats the structured card as evidence too."""

from server.routes.answer_gate import _unsupported_numbers


def test_number_only_in_structured_result_is_bound():
    state = {"structured_result": {"matched_schools": [{"min_score": 555}]}}
    assert _unsupported_numbers(state, "参考线555分。") is False


def test_invented_number_is_still_unsupported():
    state = {"structured_result": {"matched_schools": [{"min_score": 555}]}}
    assert _unsupported_numbers(state, "参考线699分。") is True
