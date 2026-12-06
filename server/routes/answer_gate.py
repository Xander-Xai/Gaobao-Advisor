"""Deterministic answer/evidence gates for the chat turn.

Extracted from ``server.routes.chat`` so the route module owns request
handling / orchestration / SSE, while these pure-ish checks own fact, source
and disagreement rules. The gates are deterministic: the LLM-as-Judge is
diagnostic and must never override them. ``chat`` re-exports the public
helpers for backward compatibility with benchmarks/tests.
"""

from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path

from server.graph.nodes.post_check import quality_post_check_node
from server.graph.nodes.source_attribution import source_attribution_node
from server.quality.school_score_gate import has_unbound_school_score

_CAPTURE_LOCK = threading.Lock()

# Only admissions-fact numbers (scores / ranks / places) need containment
# against the evidence. Generic counts and percentages in methodology prose
# ("three dimensions", "80% of cases") are not admissions claims; rejecting the
# whole answer for them discarded valid policy answers without protecting a
# real fact. Score and rank claims remain gated.
_ASSERTED_NUMBER = re.compile(r"(?<![0-9])(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d{4,7})\s*(?:分|位次|名)")
_EVIDENCE_NUMBER = re.compile(r"(?<![0-9])\d+(?:\.\d+)?(?![0-9])")
_YEAR = re.compile(r"(20[1-9][0-9])\s*年")
_SCORE_CLAIM = re.compile(r"\d{3}\s*分")
# "低 5 分", "差 10 分" are relative deltas, not an admissions score claim.
_RELATIVE_DELTA_PREFIX = ("低", "高", "差", "多", "少", "超", "加", "减", "降", "升", "余", "近")
_SYNTHETIC_SCHOOL = re.compile(r"[一-鿿]{2,}(?:大学|学院)")
_NON_EVIDENCE_CHAR = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]+")
_EVIDENCE_NGRAM = 4
_ADMISSION_FACT_NUMERIC = re.compile(r"^numeric:.*(?:分|位次|名)")
_HARD_HALLUCINATION_PREFIXES = (
    "entity_school:",
    "entity_school_unverified:",
    "entity_major:",
    "entity_major_unverified:",
    "contradiction:",
)


def _unsupported_numbers(state: dict, candidate: str) -> bool:
    """Cheap evidence containment gate, NOT semantic fact verification.

    A forged '根据/来源' marker cannot certify an unseen numeric value. This
    intentionally errs toward rejecting unverifiable statistics. Having a
    number somewhere in evidence still does NOT prove a claim about a
    particular school; human/semantic review remains necessary.
    """
    raw = [str(state.get("input_text") or "")]
    for key in ("slots", "data_query_results", "structured_result", "rag_chunks"):
        raw.append(json.dumps(state.get(key) or {}, ensure_ascii=False, default=str))
    observed = {m.group(0) for m in _EVIDENCE_NUMBER.finditer("\n".join(raw).replace(",", ""))}
    for match in _ASSERTED_NUMBER.finditer(candidate):
        value = match.group(1).replace(",", "")
        if value in observed:
            continue
        # A relative delta ("低5分", "差10分") is not a scored fact.
        prefix = candidate[max(0, match.start() - 3) : match.start()]
        if any(marker in prefix for marker in _RELATIVE_DELTA_PREFIX):
            continue
        return True
    return False


def _normalise_evidence_text(text: str) -> str:
    return _NON_EVIDENCE_CHAR.sub("", str(text or ""))


def _grounded_in_retrieved_evidence(state: dict, candidate: str) -> bool:
    """True when the draft shares a 4-gram with at least one retrieved chunk.

    This is a deterministic grounding check for knowledge answers, not a
    semantic fact verdict. It stops a generic "I will follow the rules" reply
    from being served as a policy answer when the diagnostic judge is
    unavailable, and falls back to the extractive evidence answer instead.
    """
    chunks = state.get("rag_chunks") or []
    answer = _normalise_evidence_text(candidate)
    if not answer or not chunks:
        return True
    for chunk in chunks:
        if not isinstance(chunk, dict):
            continue
        text = _normalise_evidence_text(chunk.get("text"))
        for index in range(0, max(0, len(text) - _EVIDENCE_NGRAM + 1)):
            if text[index : index + _EVIDENCE_NGRAM] in answer:
                return True
    return False


def _hard_hallucination_flags(flags: list[str] | None) -> list[str]:
    """Hallucination flags that must block an answer.

    The judge records every suspicious number/entity for diagnostics, but
    generic counts and percentages in methodology prose are not admissions
    facts. Only fabricated schools/majors, contradictions, missing attribution
    and score/rank/place numbers are hard failures; the rest stay diagnostic.
    """
    hard: list[str] = []
    for flag in flags or []:
        value = str(flag)
        if value.startswith(_HARD_HALLUCINATION_PREFIXES) or value in ("source_missing", "contradiction"):
            hard.append(value)
        elif _ADMISSION_FACT_NUMERIC.match(value):
            hard.append(value)
    return hard


def capture_gate_candidate(
    state: dict,
    *,
    candidate: str,
    fallback: str,
    issues: list[str],
    model_generated: bool,
    policy_no_evidence: bool,
    route_refuse: bool,
) -> None:
    """Eval-only capture of the raw model candidate and its gate decision.

    Disabled unless ``GAOBAO_EVIDENCE_GATE_CAPTURE_DIR`` is an absolute,
    non-symlink directory. Writes no credentials or provider payloads; only the
    pre-gate draft, the deterministic fallback and the redacted reason codes, so
    the A (raw) / B (gated) / C (gated+fallback) variants can be paired on the
    same real model output.
    """
    target = os.environ.get("GAOBAO_EVIDENCE_GATE_CAPTURE_DIR", "").strip()
    if not target:
        return
    path = Path(target)
    if not path.is_absolute() or path.is_symlink() or path.parent.is_symlink():
        return
    record = {
        "schema": "gaobao-evidence-gate-capture/v1",
        "session_id": str(state.get("session_id") or ""),
        "input_text": str(state.get("input_text") or ""),
        "route": state.get("route_path"),
        "knowledge_query": bool(state.get("knowledge_query")),
        "model_generated": bool(model_generated),
        "policy_no_evidence": bool(policy_no_evidence),
        "route_refuse": bool(route_refuse),
        "issues": list(issues),
        "candidate": candidate,
        "fallback": fallback,
    }
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"
    with _CAPTURE_LOCK:
        with open(path / "gate_candidates.jsonl", "a", encoding="utf-8") as handle:
            handle.write(line)


def _deterministic_gate_issues(state: dict, candidate: str) -> list[str]:
    """Return stable, redacted reason codes; never treat a marker as proof."""
    draft = dict(state)
    draft["reply"] = candidate
    checked = source_attribution_node(draft)
    draft.update(checked)
    draft.update(quality_post_check_node(draft))
    issues = []
    if "（数据来源待补全）" in draft.get("reply", ""):
        issues.append("UNATTRIBUTED_NUMBER")
    if draft.get("should_rewrite"):
        issues.append("ANTI_PATTERN")
    if _unsupported_numbers(state, candidate):
        issues.append("UNVERIFIED_NUMERIC_CLAIM")
    elif has_unbound_school_score(state, candidate):
        issues.append("UNBOUND_SCHOOL_SCORE")
    # Year-scope mismatch: the user asked for one year but the draft presents a
    # different year's score data as the answer. The demo data is single-year;
    # silently serving another year's numbers is a wrong fact, not a caveat.
    requested_years = set(_YEAR.findall(str(state.get("input_text") or "")))
    if requested_years:
        claimed_years = set(_YEAR.findall(candidate))
        other_years = claimed_years - requested_years
        if other_years and _SCORE_CLAIM.search(candidate):
            issues.append("YEAR_SCOPE_MISMATCH")
    if state.get("knowledge_query") and not _grounded_in_retrieved_evidence(state, candidate):
        issues.append("POLICY_EVIDENCE_UNGROUNDED")
    if state.get("knowledge_query") and "示例" in candidate and _SYNTHETIC_SCHOOL.search(candidate):
        # A policy answer must not present a fictional demo institution as a
        # real example. SQL answers legitimately return synthetic rows because
        # the whole demo database is synthetic, so this gate is scoped to
        # knowledge questions.
        issues.append("SYNTHETIC_SCHOOL_CLAIM")
    return issues
