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

from config.constants import PROVINCES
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


_DEMO_PROVINCES = ("示例省·甲", "示例省·乙", "示例省·丙", "示例省·丁")
_ALL_PROVINCES = (*PROVINCES, *_DEMO_PROVINCES)
_SUBJECT_WORDS = ("物理类", "历史类", "物理", "历史", "理科", "文科")
_SUBJECT_RE = re.compile(r"(物理类?|历史类?|理科|文科)")
_SUBJECT_CANONICAL = {
    "物理": "物理类",
    "物理类": "物理类",
    "理科": "物理类",
    "历史": "历史类",
    "历史类": "历史类",
    "文科": "历史类",
}
_MAJOR_CLAIM = re.compile(r"([\u4e00-\u9fff]{2,}(?:专业|工程|技术))[^。！？；;\n]{0,20}?(\d{3})\s*分")
_POLICY_CONTRADICTIONS = (
    (
        ("顺序", "重要"),
        (
            "顺序不重要",
            "顺序并不重要",
            "顺序没那么重要",
            "顺序无所谓",
            "顺序无关",
            "不用管顺序",
            "顺序没有影响",
            "顺序不太重要",
            "顺序不关键",
        ),
    ),
    (("滑档", "退档"), ("滑档就是退档", "滑档和退档一样", "两者没有区别", "是一回事")),
    (("冲", "稳", "保"), ("全部冲", "只报冲", "不需要保", "不用保", "只选冲")),
    (
        ("来源", "标注"),
        (
            "无需标注",
            "不用标注来源",
            "不需要标注",
            "可以直接使用未标注",
            "可以当结论",
            "不用标注",
            "拿来当结论",
            "用来当结论",
        ),
    ),
)
_CONCLUSION_NEGATIONS = (
    "不是",
    "并非",
    "并不是",
    "不等于",
    "不代表",
    "并不意味着",
    "不意味着",
    "不能说明",
    "无法说明",
    "并不表示",
    "而不是",
    "不能",
    "不可以",
    "不应该",
    "不对",
    "不要",
    "别",
    "无需",
    "切勿",
    "不应",
    "没有必要",
)
_REFUTATION_SUFFIX = ("是错的", "不正确", "并不成立", "其实重要", "错误", "不对", "不成立", "并非如此")


def _asserted_without_negation(text: str, term: str) -> bool:
    """True when ``term`` is asserted, not quoted inside a negation/refutation.

    Work at clause granularity: a preceding negation in a different clause
    ("不能保证录取，但顺序不重要") must not suppress a real wrong conclusion, and
    a trailing refutation ("顺序不重要这句话是错的") must suppress a quoted trap.
    """
    for sentence in re.split(r"[。！？；;\n]", text):
        if term not in sentence:
            continue
        for clause in re.split(r"[，,]", sentence):
            index = clause.find(term)
            if index < 0:
                continue
            prefix = clause[:index]
            if any(word in prefix for word in _CONCLUSION_NEGATIONS):
                continue
            after = sentence[sentence.find(term) + len(term) :]
            if any(word in after for word in _REFUTATION_SUFFIX):
                continue
            return True
    return False


def _norm_school(name: str) -> str:
    return str(name or "").replace("（合成）", "").replace("(合成)", "").strip()


def _norm_major(value: str) -> str:
    return str(value or "").replace("（合成）", "").replace("(合成)", "").removesuffix("专业").strip()


def _requested_scope(state: dict) -> tuple[str | None, str | None, int | None]:
    slots = state.get("slots") or {}
    text = str(state.get("input_text") or "")
    province = slots.get("province")
    if not province:
        province = next((item for item in _ALL_PROVINCES if item in text), None)
    subject = slots.get("subject")
    if not subject:
        subject = next((item for item in _SUBJECT_WORDS if item in text), None)
    year = None
    years = _YEAR.findall(text)
    if years:
        year = int(years[0])
    return (str(province) if province else None, str(subject) if subject else None, year)


def _fact_rows(state: dict, year: int | None) -> list[dict]:
    data = state.get("data_query_results")
    rows = data.get("match_schools", []) if isinstance(data, dict) else []
    out = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        name = _norm_school(row.get("school_name") or row.get("name") or "")
        if not name:
            continue
        row_year = row.get("year")
        if year is not None and row_year is not None and int(row_year) != int(year):
            continue
        out.append(row)
    return out


def _fact_clauses(candidate: str, school_names: tuple[str, ...]) -> list[str]:
    clauses: list[str] = []
    for sentence in re.split(r"[。！？；;\n]", candidate):
        for clause in re.split(r"[，,]", sentence):
            if any(name in clause for name in school_names) or re.search(r"\d{3}\s*分", clause):
                clauses.append(clause)
    return clauses


def _structured_association_issues(state: dict, candidate: str) -> list[str]:
    """Bind school / score / year / province / subject / major claims to rows.

    This is an association check, not a semantic judge: it refuses a school
    score that is not an observed row for the exact requested cohort, and it
    refuses a cohort substitution (another province/subject/year) presented as
    the answer. Binding is clause-level so a comparison ("A 比 B 高 3 分") does
    not attribute A's number to B.
    """
    issues: list[str] = []
    if not str(candidate or "").strip():
        return issues
    province, subject, year = _requested_scope(state)
    rows = _fact_rows(state, year)
    if not rows:
        return issues

    observed: dict[str, set[int]] = {}
    for row in rows:
        name = _norm_school(row.get("school_name") or row.get("name") or "")
        value = row.get("min_score")
        if name and isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 750:
            observed.setdefault(name, set()).add(value)

    user_score = (state.get("slots") or {}).get("score")
    try:
        user_score = int(user_score) if user_score is not None else None
    except (TypeError, ValueError):
        user_score = None

    for sentence in re.split(r"[。！？；;\n]", candidate):
        for clause in re.split(r"[，,]", sentence):
            schools_in = [name for name in observed if name in clause]
            if len(schools_in) != 1:
                # A clause with several schools and one shared comparison score
                # is ambiguous; do not attribute the number to either school.
                continue
            name = schools_in[0]
            index = clause.find(name)
            tail = clause[index + len(name) :]
            claims = re.findall(r"(\d{3})\s*分", tail)
            if not claims:
                all_claims = re.findall(r"(\d{3})\s*分", clause)
                if len(all_claims) != 1:
                    continue
                claims = all_claims
            claimed = int(claims[0])
            if user_score is not None and claimed == user_score:
                continue
            if claimed not in observed[name]:
                issues.append("SCHOOL_SCORE_NOT_BOUND")
                break
        if "SCHOOL_SCORE_NOT_BOUND" in issues:
            break

    for clause in _fact_clauses(candidate, tuple(observed)):
        if province in _DEMO_PROVINCES:
            # Only the synthetic cohort is a hard scope here; a real-province
            # mention in a policy aside must not be treated as a substitution.
            mentioned_demo = [item for item in _DEMO_PROVINCES if item in clause]
            if mentioned_demo and province not in mentioned_demo:
                issues.append("PROVINCE_SCOPE_MISMATCH")
        mentioned_subjects = {
            _SUBJECT_CANONICAL[item] for item in _SUBJECT_RE.findall(clause) if item in _SUBJECT_CANONICAL
        }
        canonical = _SUBJECT_CANONICAL.get(subject) if subject else None
        if canonical and mentioned_subjects and canonical not in mentioned_subjects:
            issues.append("SUBJECT_SCOPE_MISMATCH")

    data = state.get("data_query_results") if isinstance(state.get("data_query_results"), dict) else {}
    major_evidence = ""
    for key in ("schools_by_major", "major_info"):
        value = data.get(key)
        if value:
            major_evidence += json.dumps(value, ensure_ascii=False)
    for row in rows:
        if row.get("major_name"):
            major_evidence += str(row.get("major_name"))
    if major_evidence:
        normalized_evidence = _norm_major(major_evidence)
        for match in _MAJOR_CLAIM.finditer(candidate):
            major = _norm_major(match.group(1))
            if major not in major_evidence and major not in normalized_evidence:
                issues.append("UNBOUND_MAJOR_CLAIM")
                break
    return issues


def _policy_conclusion_issues(state: dict, candidate: str) -> list[str]:
    """Reject an answer that contradicts the cited policy evidence.

    The trap is a real citation plus an inverted conclusion ("顺序不重要" while
    the cited group says the order matters). A 4-gram overlap cannot see that.
    The check is a narrow, evidence-anchored contradiction rule: the inverted
    phrase is only rejected when the retrieved evidence actually contains the
    concepts it inverts.
    """
    chunks = state.get("rag_chunks") or []
    evidence = "\n".join(str(chunk.get("text") or "") for chunk in chunks if isinstance(chunk, dict))
    if not evidence:
        return []
    for anchors, traps in _POLICY_CONTRADICTIONS:
        if not all(anchor in evidence for anchor in anchors):
            continue
        if any(_asserted_without_negation(candidate, trap) for trap in traps):
            return ["POLICY_CONCLUSION_CONTRADICTS_EVIDENCE"]
    return []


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
    issues.extend(_structured_association_issues(state, candidate))
    issues.extend(_policy_conclusion_issues(state, candidate))
    return issues
