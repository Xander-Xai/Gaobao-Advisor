"""Explicit dual-path request routing contract for chat requests.

The deterministic consultation graph and the managed Deep Agents research
harness remain separate. This policy codifies which requests belong on which
path. A RAG retrieval failure is never a reason to promote a request into the
research harness.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SQL_FACT = "SQL_FACT"
POLICY_RAG = "POLICY_RAG"
PERSONALIZED_GRAPH = "PERSONALIZED_GRAPH"
DETERMINISTIC_STAT = "DETERMINISTIC_STAT"
DYNAMIC_RESEARCH = "DYNAMIC_RESEARCH"
CLARIFY = "CLARIFY"
REFUSE = "REFUSE"

_FACT = re.compile(r"\d{4}\s*(?:分|位次|名)|分数线|录取分|最低分|位次|排名|多少分|能否上")
_POLICY = re.compile(r"政策|规则|规定|平行志愿|批次|加分|选科要求|招生章程|简章|是否允许")
_STAT = re.compile(r"统计|分布|均值|中位数|逐年|趋势|占比|计数|汇总表|分数区间")
_DYNAMIC = re.compile(
    r"(?:比较|对比).{0,36}(?:院校|学校|大学|专业|志愿|选校)"
    r"|(?:院校|学校|专业|志愿).{0,24}(?:比较|对比|筛选|排序)"
    r"|(?:院校|选校).{0,24}(?:规划|方案)"
    r"|(?:多校|多院校|多专业).{0,30}(?:研究|分析|比较|筛选|规划)"
    r"|(?:志愿|选校|选专业).{0,16}(?:方案|规划|组合|约束|冲稳保)"
    r"|\bcompare\b.{0,36}\b(?:schools?|universities|colleges|majors)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Route:
    path: str
    reason: str


def classify_request(
    message: str,
    *,
    profile_complete: bool = True,
    knowledge_query: bool = False,
    rag_evidence: bool | None = None,
    is_research_request: bool | None = None,
) -> Route:
    """Choose one authoritative path. Explicit research requests win first."""
    explicit = is_research_request is not None
    if is_research_request is None:
        is_research_request = bool(_DYNAMIC.search(message or ""))
    policy_comparison = bool(_POLICY.search(message or "")) and not re.search(
        r"院校|学校|选校|冲稳保|志愿方案", message or ""
    )
    if is_research_request and (explicit or not policy_comparison):
        return Route(DYNAMIC_RESEARCH, "explicit dynamic multi-stage research request")
    is_policy = bool(knowledge_query or _POLICY.search(message or ""))
    # A missing RAG receipt blocks a *policy* answer, which has no other
    # evidence source. It must NOT block a structured fact query: those rows
    # come from the admissions database, so an empty RAG result is irrelevant
    # (and treating it as REFUSE silently killed valid SQL answers).
    if is_policy and rag_evidence is False:
        return Route(REFUSE, "no verifiable evidence; refuse or degrade instead of researching")
    if is_policy:
        return Route(POLICY_RAG, "policy knowledge answered from verified RAG receipts")
    if _STAT.search(message or ""):
        return Route(DETERMINISTIC_STAT, "fixed statistics use deterministic SQL/tools")
    if _FACT.search(message or ""):
        return Route(SQL_FACT, "simple fact queried from authoritative SQL")
    if not profile_complete:
        return Route(CLARIFY, "missing profile information; ask a follow-up")
    return Route(PERSONALIZED_GRAPH, "personalized consultation on the LangGraph workflow")
