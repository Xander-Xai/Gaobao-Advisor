"""Evidence-bound numbers must not be flagged as unattributed claims."""

from server.graph.nodes.source_attribution import (
    source_attribution_node,
    validate_source_attribution,
)


def test_db_bound_score_is_not_flagged():
    state = {
        "reply": "推荐院校：北辰示例科技大学（合成），参考线526分。",
        "data_query_results": {"match_schools": [{"school_name": "北辰示例科技大学（合成）", "min_score": 526}]},
    }
    checked = source_attribution_node(state)
    assert "数据来源待补全" not in checked["reply"]
    assert "526分" in checked["reply"]


def test_invented_number_is_still_flagged():
    state = {
        "reply": "推荐院校：北辰示例科技大学（合成），参考线699分。",
        "data_query_results": {"match_schools": [{"school_name": "北辰示例科技大学（合成）", "min_score": 526}]},
    }
    checked = source_attribution_node(state)
    assert "数据来源待补全" in checked["reply"]


def test_no_evidence_keeps_legacy_behaviour():
    reply = "该校录取分是612分。"
    assert "数据来源待补全" in validate_source_attribution(reply)
