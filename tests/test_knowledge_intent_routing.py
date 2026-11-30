"""Knowledge-intent routing for selection-method questions.

These phrasings do not name a policy term ("平行志愿") or a scene keyword, so
they previously fell through to profile collection and were answered with a
follow-up question instead of the knowledge corpus. They must be recognised as
knowledge questions so the RAG path runs.
"""

from __future__ import annotations

import pytest

from server.graph.nodes.intent import intent_detect_node


@pytest.mark.parametrize(
    "query",
    [
        "选专业时应该关注哪些课程要求？",
        "回答里为什么要标注来源？",
        "大学生活规划应该怎么开始？",
        "常见的就业路径有哪些？",
    ],
)
def test_selection_and_source_questions_are_knowledge_queries(query: str) -> None:
    result = intent_detect_node({"input_text": query})
    assert result["knowledge_query"] is True


@pytest.mark.parametrize(
    "query",
    [
        "我是河北考生，2025年考了600分，想学计算机，能报哪些大学？",
        "帮我查一下这个学校去年的录取分数线",
    ],
)
def test_score_and_rank_queries_are_not_forced_into_knowledge(query: str) -> None:
    result = intent_detect_node({"input_text": query})
    assert result["knowledge_query"] is False
