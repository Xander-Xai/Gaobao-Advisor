"""Deterministic scope/entity boundaries for admissions fact questions.

These guards stop a request for an unsupported year or a non-existent school
from falling through to slot collection or a model draft. They are deliberately
narrow: a boundary is only raised when the user asks for an admissions fact
about a specific year/entity, and the check fails open when the database cannot
be read. The message is an explicit insufficiency notice, not an invented
answer or a fabricated score.
"""

from __future__ import annotations

import re

from config.constants import DEMO_PROVINCES
from server.services import data_query as dq

_YEAR = re.compile(r"(20[1-9][0-9])\s*年")
_DEMO_PROVINCE = re.compile(r"示例省·([\u4e00-\u9fff])")
_BARE_YEAR = re.compile(r"(?<!\d)(20[1-9][0-9])(?!\d)")
_FACT_CUE = re.compile(
    r"最低分|录取分|分数线|投档线|位次|介绍|哪些大学|哪些学校|能上|能报|可以上|"
    r"招多少人|招多少|招生计划|招生人数|计划数"
)
_POLICY_CUE = re.compile(r"平行志愿|退档|滑档|冲稳保|投档|志愿填报|选科|专业选择|录取规则|批次|服从调剂")
_SCHOOL = re.compile(r"([\u4e00-\u9fff]{2,}(?:大学|学院))(?:（合成）|\(合成\))?")
_GENERIC_SCHOOLS = {
    "师范大学",
    "医科大学",
    "财经大学",
    "理工大学",
    "科技大学",
    "农业大学",
    "工业大学",
    "综合大学",
    "政法大学",
    "语言大学",
    "艺术大学",
    "体育大学",
    "民族大学",
    "军事大学",
    "公安大学",
    "双一流大学",
    "985大学",
    "211大学",
    "一本大学",
    "二本大学",
    "三本大学",
    "本科大学",
    "专科大学",
}
_INTERROGATIVE_SCHOOL_WORDS = ("哪些", "什么", "哪所", "哪个", "所有", "这些", "那些", "各类", "一类")
# The regex starts at any Chinese run, so a request prefix can be captured with
# the entity ("请给出北辰示例科技大学"). Strip only known leading request verbs;
# never strip a character that belongs to the school name itself.
_LEADING_REQUEST_WORDS = (
    "请给出",
    "请介绍",
    "请查询",
    "请分析",
    "请对比",
    "请帮我",
    "请说明",
    "请介绍一下",
    "请问一下",
    "查询一下",
    "帮我",
    "给我",
    "我想了解",
    "想了解",
    "有没有",
    "有哪些",
    "我想冲",
    "想冲",
    "我想报",
    "想报",
    "了解一下",
    "介绍一下",
    "介绍",
    "查询",
    "查一下",
    "说说",
    "讲讲",
    "聊聊",
    "了解",
    "分析",
    "对比",
    "看看",
    "关于",
    "请问",
)

_known_schools: set[str] | None = None
_known_years: set[int] | None = None


def _school_key(name: str) -> str:
    value = str(name or "").replace("（合成）", "").replace("(合成)", "").strip()
    changed = True
    while changed:
        changed = False
        for word in _LEADING_REQUEST_WORDS:
            if value.startswith(word) and len(value) > len(word) + 1:
                value = value[len(word) :]
                changed = True
    return value


def _known_school_set() -> set[str]:
    global _known_schools
    if _known_schools is None:
        names = dq.known_school_names()
        if names:
            _known_schools = {_school_key(name) for name in names}
    return _known_schools or set()


def _known_year_set() -> set[int]:
    global _known_years
    if _known_years is None:
        years = dq.known_years()
        if years:
            _known_years = set(years)
    return _known_years or set()


def _is_known_school(name: str, known: set[str]) -> bool:
    if name in known:
        return True
    # A request prefix can remain on the captured run; a known name as a
    # substring is enough to prove the entity exists.
    return any(item and (item in name or name in item) for item in known)


def _is_generic_school(name: str) -> bool:
    if name in _GENERIC_SCHOOLS:
        return True
    if any(word in name for word in _INTERROGATIVE_SCHOOL_WORDS):
        return True
    return name.endswith(("类大学", "类学院"))


def detect_boundary(state: dict) -> str | None:
    """Return an explicit insufficiency message, or None when in scope."""
    if state.get("scene", "general") != "gaokao":
        return None
    text = str(state.get("input_text") or "")
    if state.get("knowledge_query") or _POLICY_CUE.search(text):
        return None
    if not _FACT_CUE.search(text):
        return None

    known_demo = {province.split("·", 1)[1] for province in DEMO_PROVINCES if "·" in province}
    unknown_demo = sorted({name for name in _DEMO_PROVINCE.findall(text) if name not in known_demo})
    if unknown_demo:
        return (
            f"当前合成招生数据中没有检索到“示例省·{unknown_demo[0]}”的招生记录，"
            "无法提供该省份的录取分数或院校结论，以免把未知省份映射成已有数据。"
            "请改问数据中已有的示例省份，或参考省级教育考试院官方发布的信息。"
        )

    years = {int(value) for value in _YEAR.findall(text)}
    if not years:
        years = {int(value) for value in _BARE_YEAR.findall(text)}
    supported = _known_year_set()
    if years and supported:
        unsupported = sorted(year for year in years if year not in supported)
        if unsupported:
            low, high = min(supported), max(supported)
            return (
                f"当前合成招生数据只覆盖已核验年份（{low}–{high}），无法验证 "
                f"{unsupported[0]} 年的录取分数或院校结论。请改问已支持的年份，"
                "或以省级教育考试院官方发布的信息为准。"
            )
        if len(years) > 1:
            return (
                "当前事实问答一次只核验一个年份，无法在同一回答中可靠对比多个年份。"
                "请分开询问，或使用结构化研究入口做多年度对照。"
            )

    known = _known_school_set()
    if known:
        unknown = []
        for match in _SCHOOL.finditer(text):
            name = _school_key(match.group(1))
            if not name or _is_known_school(name, known) or _is_generic_school(name):
                continue
            unknown.append(name)
        if unknown:
            return (
                f"当前合成招生数据中没有检索到“{unknown[0]}”，无法提供其录取分数、"
                "位次或院校介绍，以免编造不存在的实体。请确认院校名称，或改问数据中已有的示例院校。"
            )
    return None
