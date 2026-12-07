"""Neutral SYNTHETIC demo fixture constants.

Kept free of ``scripts`` and route imports so the formal runtime can reference
the frozen demo catalog without pulling in the fixture generator at import time.
"""

from __future__ import annotations

from datetime import datetime

SYNTHETIC_MARKER = "SYNTHETIC_DEMO_DATA"
SYNTHETIC_NOTICE = (
    "合成演示数据 / SYNTHETIC DEMO DATA — 全部内容为虚构占位，"
    "不对应任何真实院校、专业或录取结果，不得用于真实志愿决策。"
)
# Keep in sync with legacy.gaokao_data.DATA_YEAR: the query layer defaults to
# "current year - 1", so a pinned literal would silently return empty results
# once the calendar advances. Recomputing at seed time keeps a freshly seeded
# demo answerable. Within a given year the output remains fully deterministic.
DEMO_YEAR = datetime.now().year - 1
# Three synthetic admission years make the public trend view meaningful without
# implying a real historical series. The newest year stays the query-layer
# default so a fresh demo remains answerable.
DEMO_YEARS = tuple(range(DEMO_YEAR - 2, DEMO_YEAR + 1))
RANDOM_SEED = 20240617
DATASET_VERSION = "1.1.0"

# Fictional provinces (single source: config.constants). Deliberately not real
# administrative divisions.
DEMO_CITIES = {
    "示例省·甲": ["示例市·晨", "示例市·暮"],
    "示例省·乙": ["示例市·星", "示例市·岚"],
    "示例省·丙": ["示例市·澜"],
    "示例省·丁": ["示例市·砚"],
}

DEMO_SCHOOLS = [
    ("北辰示例科技大学（合成）", "示例省·甲", "示例市·晨", "985", "综合", 1, 1, 1),
    ("海岳示例师范大学（合成）", "示例省·甲", "示例市·晨", "211", "师范", 1, 1, 1),
    ("云栖示例理工大学（合成）", "示例省·乙", "示例市·星", "双一流", "理工", 1, 1, 1),
    ("南岭示例医科大学（合成）", "示例省·乙", "示例市·星", "普通", "医药", 0, 0, 0),
    ("东洲示例财经大学（合成）", "示例省·丙", "示例市·澜", "211", "财经", 0, 1, 1),
    ("西岭示例工业大学（合成）", "示例省·丙", "示例市·澜", "普通", "理工", 0, 0, 0),
    ("沧澜示例农业大学（合成）", "示例省·丁", "示例市·砚", "普通", "综合", 0, 0, 0),
    ("长风示例师范大学（合成）", "示例省·丁", "示例市·砚", "普通", "师范", 0, 0, 0),
]

DEMO_MAJORS = [
    ("计算机科学与技术（合成）", "工学", "计算机类", 0.93, 18500, 16500),
    ("软件工程（合成）", "工学", "计算机类", 0.94, 19200, 17100),
    ("电子信息工程（合成）", "工学", "电子信息类", 0.92, 15800, 14100),
    ("临床医学（合成）", "医学", "临床医学类", 0.97, 12400, 11600),
    ("药学（合成）", "医学", "药学类", 0.90, 11300, 10400),
    ("数学与应用数学（合成）", "理学", "数学类", 0.86, 14200, 12900),
    ("应用统计学（合成）", "理学", "统计学类", 0.88, 15600, 13900),
    ("汉语言文学（合成）", "文学", "中国语言文学类", 0.84, 11900, 10800),
    ("会计学（合成）", "经济学", "会计学", 0.91, 13800, 12600),
    ("金融学（合成）", "经济学", "金融学类", 0.90, 16200, 14400),
    ("机械设计制造及其自动化（合成）", "工学", "机械类", 0.85, 12900, 11700),
    ("土木工程（合成）", "工学", "土木类", 0.82, 12100, 11100),
]
