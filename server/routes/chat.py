"""Chat endpoint with SSE streaming — backed by LangGraph workflow."""

import asyncio
import json
import logging
import re
import secrets

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from config.loader import load_llm_config
from db.database import get_session
from db.models import Highlight
from server.agent.task_budget import TaskBudget, use_task_budget
from server.auth import create_session_token, require_session_auth, verify_session_token
from server.graph.graph import get_chat_preparation_graph as get_advisor_graph
from server.graph.nodes.feedback_node import feedback_node
from server.graph.nodes.judge_node import quality_judge_node
from server.graph.nodes.llm_node import generate_chat_candidate
from server.graph.nodes.memory import memory_node
from server.graph.nodes.post_check import quality_post_check_node
from server.graph.nodes.render import _DISCLAIMER
from server.graph.nodes.source_attribution import source_attribution_node
from server.metrics import record_chat_route
from server.quality.chat_repair import chat_rewrite_enabled, generate_chat_rewrite
from server.quality.school_score_gate import has_unbound_school_score
from slots.persistence import extract_query_state, flatten_slots

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["chat"])


class ChatRequest(BaseModel):
    session_id: str = Field(
        ...,
        min_length=4,
        max_length=64,
        pattern=r"^[a-zA-Z0-9_\-]+$",
        description="会话ID：4-64位字母数字下划线连字符",
    )
    scene: str = "gaokao"
    message: str = Field(..., min_length=1, max_length=3000)
    slots: dict | None = None


def _load_chat_state(session_id: str, provided_slots: dict | None) -> tuple[dict, dict]:
    """Load persisted slots/query state and flatten them for the graph.

    The database is the source of truth for an authenticated session. Client
    slots only fill keys the database does not know yet, which keeps a stale
    browser tab from overwriting a profile edited through ``/api/v1/profile``.
    """
    from db.crud import load_conversation_slots
    from db.database import get_session
    from server.industrial_runtime import industrial_enabled

    industrial = industrial_enabled()
    stored: dict = {}
    db = None
    try:
        db = get_session()
        if industrial:
            stored = load_conversation_slots(db, session_id, strict=True) or {}
        else:
            stored = load_conversation_slots(db, session_id) or {}
    except Exception:
        if industrial:
            raise RuntimeError("Session storage unavailable") from None
        logger.warning("Could not load persisted slots for session %s", session_id, exc_info=True)
    finally:
        if db is not None:
            db.close()

    slots = flatten_slots(stored, derive_score=not industrial)
    for key, value in (provided_slots or {}).items():
        if key not in slots and value not in (None, "", False):
            slots[key] = value
    return slots, extract_query_state(stored)


# Only admissions-fact numbers (scores / ranks / places) need containment
# against the evidence. Generic counts and percentages in methodology prose
# ("three dimensions", "80% of cases") are not admissions claims; rejecting the
# whole answer for them discarded valid policy answers without protecting a
# real fact. Score and rank claims remain gated.
_ASSERTED_NUMBER = re.compile(r"(?<![0-9])(\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d{4,7})\s*(?:分|位次|名)")
_EVIDENCE_NUMBER = re.compile(r"(?<![0-9])\d+(?:\.\d+)?(?![0-9])")
_MANAGED_RESEARCH_PATTERNS = None  # retained for backward-compatible imports


def requires_managed_admissions_research(message: str) -> bool:
    """Conservatively identify explicit multi-school/constraint requests.

    This is a routing hint only: it does not infer a task scope or authorize a
    provider call. False positives are preferable to an unverified model answer.

    The pattern source of truth is ``research_routing.classify_request``; this
    helper exists so callers/tests share the same decision instead of keeping a
    second regex that could drift from the seven-path classifier.
    """
    from server.agent.research_routing import DYNAMIC_RESEARCH, classify_request

    return classify_request(message, is_research_request=None).path == DYNAMIC_RESEARCH


def _managed_research_request_enabled() -> bool:
    from server.agent.research_capability import research_gate

    return research_gate().enabled


def _unsupported_numbers(state: dict, candidate: str) -> bool:
    """Cheap evidence containment gate, NOT semantic fact verification.

    A forged '根据/来源' marker cannot certify an unseen numeric value. This
    intentionally errs toward rejecting unverifiable statistics. Having a
    number somewhere in evidence still does NOT prove a claim about a
    particular school; human/semantic review remains necessary.
    """
    raw = [str(state.get("input_text") or "")]
    for key in ("slots", "data_query_results", "rag_chunks"):
        raw.append(json.dumps(state.get(key) or {}, ensure_ascii=False, default=str))
    observed = {m.group(0) for m in _EVIDENCE_NUMBER.finditer("\n".join(raw).replace(",", ""))}
    return any(m.group(1).replace(",", "") not in observed for m in _ASSERTED_NUMBER.finditer(candidate))


_SYNTHETIC_SCHOOL = re.compile(r"[一-鿿]{2,}(?:大学|学院)")
_NON_EVIDENCE_CHAR = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]+")
_EVIDENCE_NGRAM = 4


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


_ADMISSION_FACT_NUMERIC = re.compile(r"^numeric:.*(?:分|位次|名)")
_HARD_HALLUCINATION_PREFIXES = (
    "entity_school:",
    "entity_school_unverified:",
    "entity_major:",
    "entity_major_unverified:",
    "contradiction:",
)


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
    if state.get("knowledge_query") and not _grounded_in_retrieved_evidence(state, candidate):
        issues.append("POLICY_EVIDENCE_UNGROUNDED")
    if state.get("knowledge_query") and "示例" in candidate and _SYNTHETIC_SCHOOL.search(candidate):
        # A policy answer must not present a fictional demo institution as a
        # real example. SQL answers legitimately return synthetic rows because
        # the whole demo database is synthetic, so this gate is scoped to
        # knowledge questions.
        issues.append("SYNTHETIC_SCHOOL_CLAIM")
    return issues


def _finalize_chat_answer(
    state: dict,
    candidate: str,
    *,
    model_generated: bool,
    rewrite_attempts: int = 0,
    turn_version=None,
    turn_key=None,
) -> tuple[dict, bool]:
    """Verify the exact answer, then persist it once before SSE publishes it.

    A deterministic answer/fallback is deliberately preferred to a risky model
    completion. The LLM-as-Judge is diagnostic: a 50-point *unscored* fallback
    must not be mistaken for evidence of safety or a verified business result.
    """
    from server.industrial_runtime import industrial_enabled

    final = dict(state)
    if industrial_enabled():
        from server.services.industrial_admissions import build_history_reply

        final["reply"], final["structured_result"] = build_history_reply(final)
        final["atomic_memory"] = True
        final["industrial_turn_version"] = turn_version
        final["industrial_turn_key"] = turn_key
        final.update(memory_node(final))
        final.pop("industrial_turn_version", None)
        final.pop("industrial_turn_key", None)
        if not any(
            event.get("node") == "memory_update" and event.get("event") == "persisted"
            for event in final.get("trace", [])
        ):
            raise RuntimeError("Final-answer persistence failed")
        return final, False
    fallback = final.get("template_reply") or final.get("reply") or "当前信息不足，无法完成分析。"
    if not candidate.strip():
        candidate, model_generated = fallback, False

    if model_generated and (
        final.get("route_path") == "REFUSE"
        or (final.get("knowledge_query") and not final.get("rag_evidence"))
    ):
        # A SQL score row does not establish the text of an admissions policy.
        candidate = "当前知识库未收录足够的政策或规则依据，无法验证该问题。请查阅当地教育考试院官方公告。"
        model_generated = False

    def check(text: str) -> dict:
        draft = dict(final)
        if final.get("research_request_intent"):
            notice = "声明：这只是受控研究入口提示，不是录取建议；提交后仍需审批和独立证据核验。"
            draft["reply"] = text if "声明：" in text else text + "\n\n" + notice
        else:
            draft["reply"] = text if "声明：以上分析基于" in text else text + _DISCLAIMER
        draft.update(source_attribution_node(draft))
        draft.update(quality_post_check_node(draft))
        return draft

    checked = check(candidate)
    degraded = False
    review_reasons = []
    if model_generated:
        review_reasons = _deterministic_gate_issues(final, candidate)
        if review_reasons:
            # Reject the untrusted draft, not just its offending sentence.
            checked = check(fallback)
            degraded = True

    try:
        if final.get("research_request_intent"):
            # This turn only routes the user to the approval form. Avoid even a
            # separate paid Judge request; the response is a deterministic notice.
            checked["quality_grade"] = "unscored"
            checked["quality_scored"] = False
            checked["quality_scores"] = {}
            checked["hallucination_flags"] = []
            checked["aggregate_score"] = None
        elif model_generated and not degraded:
            # Scoring is computed on the proposed final answer, without writing a
            # quality row before its owning conversation message exists.
            checked.update(quality_judge_node({**checked, "defer_quality_persistence": True}))
            judge_unavailable = checked.get("quality_grade") == "unscored"
            hard_flags = _hard_hallucination_flags(checked.get("hallucination_flags"))
            if hard_flags:
                # Only deterministic, admissions-fact content signals reject a
                # draft. The LLM-as-Judge itself remains diagnostic.
                review_reasons.append("JUDGE_REJECTED")
                checked = check(fallback)
                degraded = True
                # The rejected model score must not be reported as the
                # delivered fallback's quality score; it has not been
                # independently graded.
                checked["quality_grade"] = "unscored"
                checked["quality_scored"] = False
                checked["quality_scores"] = {}
                checked["hallucination_flags"] = []
                checked["aggregate_score"] = None
            elif judge_unavailable:
                # The LLM-as-Judge is diagnostic, not an evidence gate. A
                # slow or unavailable scorer must not discard a draft that
                # already passed the deterministic evidence and source
                # checks and replace it with a content-less template. Serve
                # the draft, drop the placeholder score, and flag it for
                # review instead of reporting it as a verified answer.
                review_reasons.append("JUDGE_UNAVAILABLE")
                checked["quality_grade"] = "unscored"
                checked["quality_scored"] = False
                checked["quality_scores"] = {}
                checked["hallucination_flags"] = []
                checked["aggregate_score"] = None
            elif checked.get("judge_needs_rewrite") or checked.get("quality_grade") == "fail":
                # A low subjective grade is a review signal, not a content
                # verdict: the deterministic evidence gates already passed and
                # no hard hallucination flag was raised. Keep the draft and
                # surface the score honestly with a review flag.
                review_reasons.append("JUDGE_LOW_QUALITY")
        else:
            # A deterministic template has already passed the evidence gates
            # that apply to it. Running the paid, latency-bound LLM judge here
            # only delays the user's answer, so record it as unscored.
            checked["quality_grade"] = "unscored"
            checked["quality_scored"] = False
            checked["quality_scores"] = {}
            checked["hallucination_flags"] = []
            checked["aggregate_score"] = None
    except Exception:
        logger.exception("Final-answer quality evaluation failed")
        if model_generated and not degraded:
            # Judge infrastructure failure is not a content verdict. Keep the
            # deterministic-gate-clean draft and flag it for review instead of
            # downgrading a valid answer to the content-less fallback template.
            review_reasons.append("JUDGE_ERROR")
        checked["quality_grade"] = "unscored"
        checked["quality_scored"] = False
        checked["quality_scores"] = {}
        checked["aggregate_score"] = None

    # No model rewriting is asserted unless an explicit attempt happened.
    checked["rewrite_attempts"] = min(max(rewrite_attempts, 0), 1)
    checked["review_required"] = bool(review_reasons)
    checked["review_reason_codes"] = sorted(set(review_reasons))
    checked.update(feedback_node(checked))
    checked["atomic_memory"] = True
    checked.update(memory_node(checked))
    if not any(
        event.get("node") == "memory_update" and event.get("event") == "persisted" for event in checked.get("trace", [])
    ):
        raise RuntimeError("Final-answer persistence failed")
    return checked, degraded


def _receipt_events(session_id: str, receipt: dict):
    """Both original and retry use the same committed reply and message identity."""
    if receipt["slots"]:
        yield {"type": "slots", "data": receipt["slots"]}
    yield {"type": "structured", "result": receipt["structured_result"]}
    reply = receipt["reply"]
    for offset in range(0, len(reply), 20):
        yield {"type": "token", "content": reply[offset : offset + 20]}
    yield {
        "type": "done",
        "session_id": session_id,
        "message_id": receipt["message_id"],
        "idempotency_supported": True,
        "session_token": create_session_token(session_id),
    }


async def _sse_generator(
    session_id: str,
    scene: str,
    message: str,
    existing_slots: dict | None,
    user_memory: list[dict] | None = None,
    semantic_memory: list[dict] | None = None,
    *,
    fresh: bool = False,
    turn_key=None,
):
    """Prepare graph state, generate a candidate and validate/persist before SSE.

    The graph used here ends at render_reply. This endpoint alone owns the
    final source gate, quality evaluation and durable conversation turn. No
    unchecked provider chunks are ever emitted to the browser.
    """
    from server.industrial_runtime import industrial_enabled

    if turn_key is not None:
        from server.services.industrial_chat_receipt import RequestKeyConflict, lookup_receipt

        try:
            receipt = await asyncio.to_thread(lookup_receipt, session_id, turn_key)
        except RequestKeyConflict:
            yield f"data: {json.dumps({'type': 'error', 'code': 'IDEMPOTENCY_CONFLICT', 'message': '请求键已用于其他请求'})}\n\n"
            return
        except Exception:
            yield f"data: {json.dumps({'type': 'error', 'code': 'SESSION_UNAVAILABLE', 'message': '会话服务暂时不可用'})}\n\n"
            return
        if receipt is not None:
            for event in _receipt_events(session_id, receipt):
                yield f"data: {json.dumps(event)}\n\n"
            return

    turn_version = None
    try:
        if industrial_enabled():
            from server.services.industrial_session import load_turn

            persisted_slots, query_state, turn_version = await asyncio.to_thread(
                load_turn, session_id, existing_slots, fresh=fresh
            )
        else:
            persisted_slots, query_state = await asyncio.to_thread(_load_chat_state, session_id, existing_slots)
    except Exception:
        yield f"data: {json.dumps({'type': 'error', 'code': 'SESSION_UNAVAILABLE', 'message': '会话服务暂时不可用'})}\n\n"
        return
    initial_state = {
        "session_id": session_id,
        "input_text": message,
        "scene": scene,
        "slots": persisted_slots,
        "user_memory": user_memory or [],
        "semantic_memory": semantic_memory or [],
        "messages": [],
        "trace": [],
    }
    if query_state:
        initial_state["_query_state"] = query_state

    from server.agent.research_routing import DYNAMIC_RESEARCH, classify_request

    # One authoritative routing decision per turn. The path is carried into
    # state/trace, counted as a metric, and echoed on the final event so the
    # seven-path policy is observable rather than computed and discarded.
    route = classify_request(message)
    initial_state["route_path"] = route.path
    initial_state["route_reason"] = route.reason
    research_intent = route.path == DYNAMIC_RESEARCH
    try:
        if research_intent:
            record_chat_route(route.path)
            # Reuse the existing security gate, then go directly to the
            # approval-form prompt. Do not run SQL/RAG preparation, a provider
            # model, or the paid quality judge on this routing turn.
            from server.graph.nodes.security_scan import security_scan_node

            result = dict(initial_state)
            result.update(await asyncio.to_thread(security_scan_node, initial_state))
        else:
            graph = get_advisor_graph()
            result = await asyncio.to_thread(graph.invoke, initial_state)
            # Re-classify once evidence is known so REFUSE/POLICY_RAG/etc. reflect
            # the actual turn outcome, not just the surface phrasing. A confirmed
            # policy question with no retrieved evidence is a REFUSE, and the
            # deterministic answer gate below enforces it without a model call.
            effective = classify_request(
                message,
                knowledge_query=bool(result.get("knowledge_query")),
                rag_evidence=result.get("rag_evidence"),
            )
            result["route_path"] = effective.path
            result["route_reason"] = effective.reason
            record_chat_route(effective.path)
    except Exception:
        logger.exception("Chat preparation failed")
        yield f"data: {json.dumps({'type': 'error', 'code': 'GRAPH_FAILED', 'message': '服务暂时不可用，请稍后重试'})}\n\n"
        return

    # A rejected turn is not a business answer. Do not send the rejected
    # input to a model/judge or persist it as conversation/profile memory.
    if result.get("security_blocked"):
        if industrial_enabled() and (fresh or turn_key is not None):
            yield f"data: {json.dumps({'type': 'error', 'code': 'SECURITY_BLOCKED', 'message': result['reply']})}\n\n"
            return
        refusal = result["reply"]
        for i in range(0, len(refusal), 20):
            yield f"data: {json.dumps({'type': 'token', 'content': refusal[i : i + 20]})}\n\n"
        yield f"data: {json.dumps({'type': 'done', 'session_id': session_id, 'message_id': f'{session_id}-response', 'session_token': create_session_token(session_id)})}\n\n"
        return

    if research_intent:
        from server.agent.research_capability import research_gate

        capability = research_gate()
        enabled = capability.enabled
        unavailable = "；".join(capability.reasons) or "能力未就绪"
        result = dict(result)
        result.update(
            {
                "reply": (
                    "这类多院校或多条件请求需要结构化招生研究和独立证据核验。"
                    "请使用下方结构化研究表单指定两所院校、专业与数据范围；提交后先等待运营人员审核。"
                    "该流程不会生成录取概率。"
                    if enabled
                    else "这类多院校或多条件请求需要结构化招生研究和独立证据核验，"
                    "但当前环境未启用该功能（" + unavailable + "），因此不会生成未经核验的志愿建议。"
                    "请改为询问一个范围明确、可核验的事实问题。"
                ),
                "template_reply": "",
                "reply_source": "research_request",
                "structured_result": None,
                "rag_sources": [],
                "rag_state": None,
                "research_request_intent": True,
                "research_request_enabled": enabled,
            }
        )

    reply = result.get("reply") or ""
    is_template = result.get("reply_source") == "template"
    llm_configured = not industrial_enabled() and bool(str(load_llm_config().get("api_key", "")).strip())
    degraded = False
    degraded_message = ""
    turn_budget = TaskBudget(profile="consultation")

    if is_template and llm_configured:
        if result.get("route_path") == "REFUSE" or (
            result.get("knowledge_query") and not result.get("rag_evidence")
        ):
            reply = "当前知识库未收录足够的政策或规则依据，无法验证该问题。请查阅当地教育考试院官方公告。"
            degraded = True
            degraded_message = "缺少可验证的知识依据，已停止模型生成"
        else:
            try:
                with use_task_budget(turn_budget):
                    reply, degraded = await generate_chat_candidate(result)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Chat candidate generation failed")
                reply = result.get("template_reply") or result.get("reply") or ""
                degraded = True
            if degraded:
                degraded_message = "模型生成失败，已使用本地确定性模板"
    elif is_template:
        degraded = True
        degraded_message = "未配置 LLM Key，已使用基于结构化数据的确定性模板答复"

    rewrite_attempts = 0
    if is_template and llm_configured and not degraded and chat_rewrite_enabled():
        # Only repair a model answer rejected by *deterministic* rules.
        # Judge-only failures fail closed to the template; they cannot trigger
        # unbounded model calls or invent citations.
        reasons = _deterministic_gate_issues(result, reply)
        if reasons:
            rewrite_attempts = 1
            try:
                rewritten = await generate_chat_rewrite(result, reply, reasons)
                if rewritten:
                    reply = rewritten
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Chat rewrite orchestration failed")

    try:
        with use_task_budget(turn_budget):
            final, quality_degraded = await asyncio.to_thread(
                _finalize_chat_answer,
                result,
                reply,
                model_generated=is_template and llm_configured and not degraded,
                rewrite_attempts=rewrite_attempts,
                turn_version=turn_version,
                turn_key=turn_key,
            )
    except asyncio.CancelledError:
        raise
    except Exception:
        if turn_key is not None:
            try:
                receipt = await asyncio.to_thread(lookup_receipt, session_id, turn_key)
            except RequestKeyConflict:
                yield f"data: {json.dumps({'type': 'error', 'code': 'IDEMPOTENCY_CONFLICT', 'message': '请求键已用于其他请求'})}\n\n"
                return
            except Exception:
                receipt = None
            if receipt is not None:
                for event in _receipt_events(session_id, receipt):
                    yield f"data: {json.dumps(event)}\n\n"
                return
        logger.exception("Chat finalization/persistence failed")
        yield f"data: {json.dumps({'type': 'error', 'code': 'FINALIZATION_FAILED', 'message': '回答校验或保存失败，请稍后重试'})}\n\n"
        return

    if turn_key is not None:
        for event in _receipt_events(session_id, final["industrial_receipt"]):
            yield f"data: {json.dumps(event)}\n\n"
        return

    if final.get("research_request_intent"):
        yield f"data: {json.dumps({'type': 'research_intent', 'enabled': final['research_request_enabled'], 'reasons': [] if final['research_request_enabled'] else list(research_gate().reasons)})}\n\n"

    if quality_degraded:
        degraded = True
        degraded_message = "模型回答未通过来源或质量规则检查，已使用本地模板"

    if final.get("slots"):
        yield f"data: {json.dumps({'type': 'slots', 'data': final['slots']})}\n\n"
    if final.get("emotion_state"):
        yield f"data: {json.dumps({'type': 'emotion', 'state': final['emotion_state']})}\n\n"
    if final.get("structured_result"):
        yield f"data: {json.dumps({'type': 'structured', 'result': final['structured_result']})}\n\n"
    if final.get("rag_state") == "RAG_ENABLED" and final.get("rag_sources"):
        yield f"data: {json.dumps({'type': 'sources', 'data': final['rag_sources'], 'has_evidence': True})}\n\n"
    elif final.get("rag_state") == "RAG_ENABLED":
        yield f"data: {json.dumps({'type': 'rag_status', 'state': 'NO_EVIDENCE', 'reason': final.get('rag_reason', '')})}\n\n"
    elif final.get("rag_state") in ("RAG_DISABLED", "RAG_ERROR"):
        yield f"data: {json.dumps({'type': 'rag_status', 'state': final['rag_state'], 'reason': final.get('rag_reason', '')})}\n\n"

    if degraded:
        yield f"data: {json.dumps({'type': 'degraded', 'message': degraded_message})}\n\n"
    if final.get("review_required"):
        yield f"data: {json.dumps({'type': 'review', 'status': 'required', 'reason_codes': final['review_reason_codes'], 'review_ticket_id': final.get('review_ticket_id'), 'message': '当前模型草稿未通过自动核验，已返回保守答复；如需实际决策请人工核验官方来源'})}\n\n"
    final_reply = final.get("reply") or ""
    for i in range(0, len(final_reply), 20):
        yield f"data: {json.dumps({'type': 'token', 'content': final_reply[i : i + 20]})}\n\n"

    done = {
        "type": "done",
        "session_id": session_id,
        "message_id": f"{session_id}-response",
        "session_token": create_session_token(session_id),
        "route": final.get("route_path"),
        "route_reason": final.get("route_reason"),
    }
    if industrial_enabled():
        done["idempotency_supported"] = True
    yield f"data: {json.dumps(done)}\n\n"


@router.post("/chat")
async def chat(
    request: ChatRequest,
    authorization: str | None = Header(None),
    x_user_memory_token: str | None = Header(None),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
):
    """Anonymous clients get a *new server-owned* session; existing sessions need proof.

    Never mint a bearer credential for an unauthenticated, caller-selected ID:
    that would turn knowledge of a session ID into access to its profile.
    """
    if authorization is None:
        # Ignore the untrusted session_id (which may name another user's session).
        # The generated ID has 192 bits of randomness and fits ChatRequest's shape.
        session_id = "session-" + secrets.token_urlsafe(24)
    else:
        if not authorization.startswith("Bearer ") or not verify_session_token(
            request.session_id, authorization.removeprefix("Bearer ").strip()
        ):
            raise HTTPException(status_code=401, detail="Invalid session token")
        session_id = request.session_id

    from server.industrial_runtime import industrial_enabled

    turn_key = None
    if idempotency_key is not None and not industrial_enabled():
        raise HTTPException(status_code=409, detail="Idempotent chat is not enabled")
    if idempotency_key is not None:
        from server.services.industrial_chat_receipt import make_turn_key

        if authorization is None or x_user_memory_token is not None:
            raise HTTPException(status_code=400, detail="Keyed chat requires existing session without memory token")
        if not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", idempotency_key):
            raise HTTPException(status_code=400, detail="Invalid Idempotency-Key")
        try:
            turn_key = make_turn_key(idempotency_key, request.scene, request.message, request.slots)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail="Invalid keyed request") from exc

    # Validate the independent vault credential before any SSE response.
    memory_items: list[dict] = []
    semantic_items: list[dict] = []
    if x_user_memory_token is not None:
        from server.user_memory import MemoryDisabled, MemoryUnauthorized, list_memories

        try:
            memory_items = await asyncio.to_thread(list_memories, x_user_memory_token)
        except MemoryDisabled as exc:
            raise HTTPException(status_code=503, detail="User memory is not enabled") from exc
        except MemoryUnauthorized as exc:
            raise HTTPException(status_code=401, detail="Invalid memory credential") from exc
        except Exception as exc:
            logger.error("Memory read failed (error type: %s)", type(exc).__name__)
            raise HTTPException(status_code=503, detail="User memory storage unavailable") from exc
        # Semantic memory is optional, untrusted context; a retrieval failure is
        # logged and the turn continues without it (it is never evidence).
        try:
            from server import semantic_memory

            if semantic_memory.enabled():
                semantic_items = await asyncio.to_thread(
                    semantic_memory.retrieve, x_user_memory_token, request.message
                )
        except Exception as exc:
            logger.warning("Semantic memory retrieval skipped (error type: %s)", type(exc).__name__)

    return StreamingResponse(
        _sse_generator(
            session_id,
            request.scene,
            request.message,
            request.slots,
            memory_items,
            semantic_items,
            fresh=authorization is None,
            turn_key=turn_key,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


class FeedbackRequest(BaseModel):
    """用户反馈请求"""

    session_id: str = Field(..., min_length=4, max_length=64, pattern=r"^[a-zA-Z0-9_\-]+$")
    message_index: int = Field(..., ge=0, le=10000)
    rating: str = Field(..., pattern=r"^(helpful|not_helpful)$")
    feedback_text: str | None = Field(default=None, max_length=2000)
    quality_score_id: int | None = None


@router.post("/chat/feedback")
async def submit_feedback(request: FeedbackRequest, authorization: str | None = Header(None)):
    """提交用户反馈（有帮助/没帮助）— 仅限会话所有者。"""
    require_session_auth(request.session_id, authorization)
    from server.industrial_runtime import industrial_enabled

    if industrial_enabled():
        raise HTTPException(status_code=503, detail="Session feedback/highlight writes not released")

    from server.quality.feedback import FeedbackCollector

    collector = FeedbackCollector()
    ok = collector.save_feedback(
        conversation_id=request.session_id,
        message_index=request.message_index,
        rating=request.rating,
        feedback_text=request.feedback_text,
        quality_score_id=request.quality_score_id,
    )
    if ok:
        return {"success": True}
    # Generic failure detail: never surface storage/exception internals.
    raise HTTPException(status_code=500, detail="Failed to save feedback")


class HighlightExtractRequest(BaseModel):
    """金句提取请求"""

    session_id: str = Field(..., min_length=4, max_length=64, pattern=r"^[a-zA-Z0-9_\-]+$")
    content: str = Field(..., min_length=10, max_length=2000)
    score: int = Field(default=0, ge=0, le=100)


@router.post("/chat/highlight")
async def submit_highlight(request: HighlightExtractRequest, authorization: str | None = Header(None)):
    """提取金句 — 仅限会话所有者。"""
    require_session_auth(request.session_id, authorization)
    from server.industrial_runtime import industrial_enabled

    if industrial_enabled():
        raise HTTPException(status_code=503, detail="Session feedback/highlight writes not released")

    db = None
    try:
        hl = Highlight(
            session_id=request.session_id,
            content=request.content,
            score=request.score,
        )
        db = get_session()
        db.add(hl)
        db.commit()
        return {"success": True}
    except Exception:
        if db is not None:
            try:
                db.rollback()
            except Exception:  # noqa: BLE001 - rollback best-effort, still fail closed
                logger.exception("Highlight rollback failed")
        logger.exception("Highlight save failed")
        raise HTTPException(status_code=500, detail="Failed to save highlight") from None
    finally:
        if db is not None:
            db.close()
