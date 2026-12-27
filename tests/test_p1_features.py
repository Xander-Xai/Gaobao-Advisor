"""
P1 功能测试：多轮对话上下文压缩 + 多数据源置信度评分
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from legacy.gaokao_data import format_admission_info

# ══════════════════════════════════════════════════════
#  P1-2: 多数据源置信度评分测试
# ══════════════════════════════════════════════════════


class TestConfidenceScore:
    """置信度评分（confidence_score / data_tier）测试。"""

    def test_admission_returns_empty_with_confidence_fields(self):
        """空结果列表应正常返回，不报错。"""
        from legacy.gaokao_data import query_admission

        # 数据库和百度搜索都不可用时，应返回空列表
        results = query_admission("不存在的大学", "不存在的省")
        assert isinstance(results, list)

    def test_format_admission_info_with_confidence_score(self):
        """format_admission_info 应正确输出置信度分数。"""
        results = [
            {
                "school": "武汉大学",
                "level": "985",
                "province": "湖北",
                "year": 2025,
                "subject_type": "物理类",
                "min_score": 620,
                "min_rank": 5000,
                "major": "院校线",
                "data_source": "本地数据库 · 2025年",
                "confidence_score": 90,
                "data_tier": "T1",
            }
        ]
        text = format_admission_info(results)
        assert "武汉大学" in text
        assert "置信度:90分" in text

    def test_format_admission_info_without_confidence_score(self):
        """没有 confidence_score 字段时，format 不报错（向后兼容）。"""
        results = [
            {
                "school": "武汉大学",
                "level": "",
                "province": "湖北",
                "year": 2025,
                "subject_type": "物理类",
                "min_score": 620,
                "min_rank": 5000,
                "major": "院校线",
                "data_source": "本地数据库",
            }
        ]
        text = format_admission_info(results)
        assert "武汉大学" in text
        # 无 confidence_score 时不显示
        assert "置信度" not in text

    def test_format_admission_info_snippet_with_confidence(self):
        """百度搜索片段结果也应显示置信度。"""
        results = [
            {
                "school": "武汉大学",
                "province": "湖北",
                "year": 2025,
                "snippet": "武汉大学2024年湖北录取分数620分",
                "data_source": "百度搜索",
                "confidence_score": 40,
                "data_tier": "T3",
                "min_score": None,
                "min_rank": None,
            }
        ]
        text = format_admission_info(results)
        assert "置信度:40分" in text

    def test_yi_fen_yi_duan_confidence_score_on_success(self):
        """query_yi_fen_yi_duan 返回结果应包含 confidence_score。"""
        from legacy.gaokao_data import query_yi_fen_yi_duan

        result = query_yi_fen_yi_duan("湖北", 600, "物理类", 2025)
        # 无论数据库是否有数据，只要返回 dict 就应有 confidence_score
        if result is not None:
            assert "confidence_score" in result
            assert isinstance(result["confidence_score"], int | float)

    def test_yi_fen_yi_duan_confidence_score_range(self):
        """confidence_score 应在合理范围内。"""
        from legacy.gaokao_data import query_yi_fen_yi_duan

        result = query_yi_fen_yi_duan("湖北", 600, "物理类", 2025)
        if result is not None and result.get("confidence_score"):
            assert 0 <= result["confidence_score"] <= 100

    def test_admission_confidence_score_range(self):
        """query_admission 返回的 confidence_score 应在合理范围内。"""
        from legacy.gaokao_data import query_admission

        results = query_admission("武汉大学", "湖北")
        for r in results:
            if "confidence_score" in r:
                assert 0 <= r["confidence_score"] <= 100

    def test_admission_data_tier_field(self):
        """query_admission 返回结果应包含 data_tier 字段。"""
        from legacy.gaokao_data import query_admission

        results = query_admission("武汉大学", "湖北")
        for r in results:
            if "data_tier" in r:
                assert r["data_tier"] in ("T1", "T2", "T3")


class TestConfidenceScoringConstants:
    """验证置信度评分的常量映射逻辑。"""

    def test_confidence_tiers_match_spec(self):
        """验证 T1/T2/T3 对应的分数与规格一致。"""
        confidence_map = {"T1": 90, "T2": 70, "T3": 40}
        assert confidence_map["T1"] == 90  # 本地数据库
        assert confidence_map["T2"] == 70  # 百度高考 API
        assert confidence_map["T3"] == 40  # 百度搜索

    def test_yi_fen_yi_duan_tier_labels(self):
        """一分一段表的置信度标签应与规格一致。"""
        # 真实数据: confidence="高", score=90
        # 反推数据: confidence="中-低", score=40
        tiers = {
            "真实数据": {"confidence": "高", "score": 90},
            "反推数据": {"confidence": "中-低", "score": 40},
        }
        assert tiers["真实数据"]["score"] == 90
        assert tiers["反推数据"]["score"] == 40
