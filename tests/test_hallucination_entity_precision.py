"""Entity extraction precision regressions (false-positive JUDGE_REJECTED).

The heuristic school/major detectors previously extracted ordinary prose
("覆盖多数理工和医药类", "覆盖较多理工类专业") as fabricated entities, which
then hard-rejected valid deterministic answers. Real fabricated entities must
still be flagged.
"""

from quality.judge.hallucination import HallucinationDetector


def _flags(reply: str, knowledge: str = "北辰示例科技大学（合成）") -> list[str]:
    return HallucinationDetector().detect(reply, knowledge_chunks=knowledge)


def test_category_prose_is_not_a_school_entity():
    flags = _flags("这些院校覆盖多数理工和医药类专业，需要结合位次判断。")
    assert not any(f.startswith("entity_school") for f in flags), flags


def test_category_prose_is_not_a_major_entity():
    flags = _flags("不同学校覆盖较多理工类专业，建议按位次排序。")
    assert not any(f.startswith("entity_major") for f in flags), flags


def test_real_fabricated_school_is_still_flagged():
    flags = _flags("火星大学今年录取分是 660 分。")
    assert any(f.startswith("entity_school") for f in flags), flags


def test_evidence_bound_school_is_not_flagged():
    flags = _flags("北辰示例科技大学（合成）参考线 526 分。")
    assert not any(f.startswith("entity_school") for f in flags), flags


def test_generic_professional_prose_is_not_a_major_entity():
    # Regression: the broad "…专业" pattern treated these ordinary phrases as
    # fabricated majors and hard-rejected correct SQL/policy answers.
    for reply in [
        "证据没有给出两校具体专业。",
        "先按专业排序，再结合位次。",
        "选科会直接影响可报专业。",
        "招生专业以官方计划为准。",
        "这会影响你能报哪些专业。",
        "不限专业，优先看院校层次。",
    ]:
        flags = _flags(reply, knowledge="")
        assert not any(f.startswith("entity_major") for f in flags), (reply, flags)


def test_real_fabricated_major_is_still_flagged():
    flags = _flags("推荐专业：量子玄学工程；不构成真实专业。", knowledge="北辰示例科技大学（合成）")
    assert any(f.startswith("entity_major") for f in flags), flags
