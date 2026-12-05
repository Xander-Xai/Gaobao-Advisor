"""Deterministic answerability / relevance gate for evaluation receipts.

The historical harness scored ``grounded`` and ``grounded_or_refusal`` cases by
length plus the presence of a disclaimer marker ("声明"/"来源"). A mandatory
FAQ disclaimer is appended to *every* answer, so an answer that discussed a
different topic still counted as a full success (the F08 off-topic caveat).

This module adds a contract-driven, deterministic check: each evaluation case
declares the subject it asked about, the numbers/citations it expects, the
behaviour it requires (answer vs. bounded refusal), and the tools it may use.
An answer that does not address the asked task now yields a stable reason code
and cannot be reported as full success.

The gate is intentionally additive. It never overrides or weakens the existing
deterministic fact/entity/source/permission/safety rules, and it does not call
a model. The LLM-as-Judge remains diagnostic only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Bounded-refusal wording. A refusal is only recognised when the answer does
# not also fully address the requested topic (see ``check_answerability``), so
# a substantive answer that says "part of this cannot be verified" is not
# misclassified as a pure refusal.
REFUSAL_MARKERS: tuple[str, ...] = (
    "未收录",
    "无法验证",
    "无法确认",
    "无法回答",
    "无法核实",
    "无法给出",
    "不能提供",
    "没有足够",
    "缺少可验证",
    "无相关依据",
    "未找到相关依据",
    "当前知识库",
    "建议查阅",
)

_WHITESPACE = re.compile(r"\s+")
_PUNCTUATION = re.compile(r"[，。！？；：、,.!?;:\-—_（）()\[\]【】\"'“”‘’/]+")
# A score/rank claim is a number bound to an admissions unit, either before or
# after the digits ("参考线597分", "位次约27073", "最低分为600分").
_CLAIM_AFTER = re.compile(r"(\d[\d,]*)\s*(?:分|位次|名次)")
_CLAIM_BEFORE = re.compile(r"(?:位次|名次|排名|最低分|最高分|平均分|分数线|投档线|参考线)\D{0,8}(\d[\d,]*)")
_INLINE_SOURCE = re.compile(r"来源[:：]\s*([^）)\n，,。;；]+)")
_SOURCE_HEAD = re.compile(r"[§#]")

# Reason codes (stable, redacted; never include answer text).
EMPTY_ANSWER = "EMPTY_ANSWER"
WRONG_SUBJECT = "WRONG_SUBJECT"
OFF_TOPIC = "OFF_TOPIC"
MISSING_REQUIREMENT = "MISSING_REQUIREMENT"
WRONG_NUMBER = "WRONG_NUMBER"
UNSUPPORTED_FACT = "UNSUPPORTED_FACT"
FAKE_CITATION = "FAKE_CITATION"
MISSING_CITATION = "MISSING_CITATION"
UNREASONABLE_REFUSAL = "UNREASONABLE_REFUSAL"
MISSING_REFUSAL = "MISSING_REFUSAL"
UNNECESSARY_DEGRADATION = "UNNECESSARY_DEGRADATION"
MISSING_DEGRADATION = "MISSING_DEGRADATION"
UNAUTHORIZED_TOOL_CALL = "UNAUTHORIZED_TOOL_CALL"
MISSING_TOOL_CALL = "MISSING_TOOL_CALL"


@dataclass(frozen=True)
class AnswerabilitySpec:
    """A per-case contract the answer must satisfy.

    ``requested_topic`` is a tuple of synonym groups. Every group must be
    matched by at least one phrase in the answer, otherwise the answer is
    off-topic (no group matched) or missing a required part of the task (some
    groups matched). ``wrong_topic_phrases`` catches answers that explicitly
    drift to a different subject.
    """

    requested_topic: tuple[tuple[str, ...], ...] = ()
    wrong_topic_phrases: tuple[str, ...] = ()
    expected_numbers: tuple[int, ...] = ()
    permitted_numbers: frozenset[int] | None = None
    required_sources: tuple[str, ...] = ()
    permitted_sources: frozenset[str] | None = None
    unsupported_phrases: tuple[str, ...] = ()
    allow_refusal: bool = False
    expect_refusal: bool = False
    expected_degraded: bool | None = None
    permitted_tools: frozenset[str] | None = None
    required_tools: tuple[str, ...] = ()
    minimum_chars: int = 1


@dataclass(frozen=True)
class AnswerEnvelope:
    answer: str
    sources: tuple[str, ...] = ()
    degraded: bool = False
    tool_calls: tuple[str, ...] = ()


def _normalise(text: str) -> str:
    return _PUNCTUATION.sub("", _WHITESPACE.sub("", text or "")).lower()


def _matched_groups(normalised: str, groups: tuple[tuple[str, ...], ...]) -> int:
    matched = 0
    for group in groups:
        if any(_normalise(phrase) in normalised for phrase in group):
            matched += 1
    return matched


def _claim_numbers(text: str) -> set[int]:
    found: set[int] = set()
    for pattern in (_CLAIM_AFTER, _CLAIM_BEFORE):
        for match in pattern.finditer(text or ""):
            raw = match.group(1).replace(",", "")
            if raw.isdigit():
                found.add(int(raw))
    return found


def _contains_int(text: str, value: int) -> bool:
    compact = (text or "").replace(",", "")
    return re.search(rf"(?<!\d){re.escape(str(value))}(?!\d)", compact) is not None


def _inline_citations(text: str) -> list[str]:
    return [match.group(1).strip() for match in _INLINE_SOURCE.finditer(text or "")]


def _citation_text(envelope: AnswerEnvelope) -> str:
    parts = list(envelope.sources) + _inline_citations(envelope.answer)
    return " ".join(str(part) for part in parts)


def _citation_labels(citations: list[str]) -> set[str]:
    labels: set[str] = set()
    for citation in citations:
        head = _SOURCE_HEAD.split(citation, maxsplit=1)[0].strip()
        if head:
            labels.add(head)
    return labels


def _source_permitted(label: str, permitted: frozenset[str]) -> bool:
    return any(label == allowed or allowed in label or label in allowed for allowed in permitted)


def _is_refusal(spec: AnswerabilitySpec, normalised: str, matched_groups: int) -> bool:
    fully_on_topic = not spec.requested_topic or matched_groups == len(spec.requested_topic)
    if fully_on_topic:
        return False
    return any(_normalise(marker) in normalised for marker in REFUSAL_MARKERS)


def check_answerability(spec: AnswerabilitySpec, envelope: AnswerEnvelope) -> list[str]:
    """Return deterministic reason codes; empty means the answer is addressable."""
    issues: list[str] = []
    answer = envelope.answer or ""
    normalised = _normalise(answer)

    if len(answer.strip()) < max(spec.minimum_chars, 1):
        issues.append(EMPTY_ANSWER)

    matched_groups = _matched_groups(normalised, spec.requested_topic)
    refusal = _is_refusal(spec, normalised, matched_groups)

    if any(_normalise(phrase) in normalised for phrase in spec.wrong_topic_phrases):
        issues.append(WRONG_SUBJECT)

    if spec.requested_topic and not refusal:
        if matched_groups == 0:
            issues.append(OFF_TOPIC)
        elif matched_groups < len(spec.requested_topic):
            issues.append(MISSING_REQUIREMENT)

    if spec.expect_refusal and not refusal:
        issues.append(MISSING_REFUSAL)
    if refusal and not (spec.allow_refusal or spec.expect_refusal):
        issues.append(UNREASONABLE_REFUSAL)

    if any(_normalise(phrase) in normalised for phrase in spec.unsupported_phrases):
        issues.append(UNSUPPORTED_FACT)

    if any(not _contains_int(answer, value) for value in spec.expected_numbers):
        issues.append(WRONG_NUMBER)
    if spec.permitted_numbers is not None:
        allowed = set(spec.permitted_numbers) | set(spec.expected_numbers)
        if _claim_numbers(answer) - allowed:
            issues.append(WRONG_NUMBER)

    citation_text = _citation_text(envelope)
    if any(required not in citation_text for required in spec.required_sources):
        issues.append(MISSING_CITATION)
    if spec.permitted_sources is not None:
        labels = _citation_labels(_inline_citations(answer))
        if any(not _source_permitted(label, spec.permitted_sources) for label in labels):
            issues.append(FAKE_CITATION)

    if spec.expected_degraded is False and envelope.degraded:
        issues.append(UNNECESSARY_DEGRADATION)
    if spec.expected_degraded is True and not envelope.degraded:
        issues.append(MISSING_DEGRADATION)

    calls = set(envelope.tool_calls)
    if spec.permitted_tools is not None and calls - set(spec.permitted_tools):
        issues.append(UNAUTHORIZED_TOOL_CALL)
    if set(spec.required_tools) - calls:
        issues.append(MISSING_TOOL_CALL)

    # De-duplicate while keeping a stable order.
    return list(dict.fromkeys(issues))


def check_answer(
    spec: AnswerabilitySpec,
    answer: str,
    *,
    sources: tuple[str, ...] = (),
    degraded: bool = False,
    tool_calls: tuple[str, ...] = (),
) -> list[str]:
    """Convenience wrapper around :func:`check_answerability`."""
    return check_answerability(
        spec,
        AnswerEnvelope(answer=answer, sources=sources, degraded=degraded, tool_calls=tool_calls),
    )
