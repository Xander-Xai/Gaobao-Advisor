"""Graph node for LLM-as-Judge quality evaluation."""

import json
import logging

from quality.judge import QualityJudge
from server.llm_usage import observe_llm_usage, provider_label
from server.services.llm_call_guard import amodel_call

logger = logging.getLogger(__name__)


class _DeferredPersistence(Exception):
    """Public chat persists the final score with its answer transaction."""


def quality_judge_node(state: dict) -> dict:
    """Evaluate AI reply quality using LLM judge."""
    reply = state.get("reply", "")
    query = state.get("input_text", "")
    if not reply or not query:
        return {}

    judge = QualityJudge(
        call_guard=amodel_call,
        observe_usage=observe_llm_usage,
        provider_labeler=provider_label,
    )
    # The hallucination detector performs substring containment against the
    # evidence text. Pass one joined evidence string; a list would be compared
    # by element identity, flagging every real entity/number as fabricated.
    #
    # SQL rows (``data_query_results``) and the structured card are first-class
    # deterministic evidence for a structured query, exactly like RAG chunks
    # are for a policy answer. Validating entities only against RAG text made a
    # legitimate, DB-grounded school answer look "unverified" whenever the turn
    # had no RAG chunks, which rejected valid drafts (false JUDGE_REJECTED).
    evidence_parts = [
        str(c.get("text", "")) for c in state.get("rag_chunks", []) if isinstance(c, dict) and c.get("text")
    ]
    # User-provided slots are legitimate facts for this turn (their score,
    # province, subject); echoing them is not a hallucination.
    for key in ("data_query_results", "structured_result", "slots"):
        value = state.get(key)
        if value:
            evidence_parts.append(json.dumps(value, ensure_ascii=False, default=str))
    knowledge_text = "\n".join(evidence_parts)
    context = {
        "knowledge_chunks": knowledge_text,
        "conversation_history": state.get("messages", []),
        "slots": state.get("slots", {}),
    }

    result = judge.evaluate_sync(query, reply, context)
    # A placeholder score (e.g. 50 when the provider is unavailable) is
    # NOT proof that the final response has been evaluated.
    scored = bool(result.dimensions) and all(not d.unscored for d in result.dimensions)

    # Record Prometheus metrics
    try:
        from server.metrics import record_hallucination, record_judge_score

        if scored:
            for dim, score in result.scores.items():
                record_judge_score(dim, score)
            for flag in result.hallucination_flags:
                flag_type = flag.split(":")[0] if ":" in flag else "unknown"
                record_hallucination(flag_type)
    except Exception:
        logger.warning("Failed to record judge metrics", exc_info=True)

    # Persist to DB
    try:
        if state.get("defer_quality_persistence") or not scored:
            raise _DeferredPersistence()
        from db.database import SessionLocal
        from db.models import QualityScore

        with SessionLocal() as session:
            qs = QualityScore(
                conversation_id=state.get("session_id", ""),
                message_id=str(hash(reply) % (10**9)),
                factual_score=result.scores.get("factual"),
                relevance_score=result.scores.get("relevance"),
                helpfulness_score=result.scores.get("helpfulness"),
                style_score=result.scores.get("style"),
                aggregate_score=result.aggregate_score,
                hallucination_flags=json.dumps(result.hallucination_flags),
                judge_model=result.judge_model,
                judge_latency_ms=result.latency_ms,
            )
            session.add(qs)
            session.commit()
    except _DeferredPersistence:
        pass
    except Exception:
        logger.warning("Failed to persist quality score to DB", exc_info=True)

    return {
        "quality_scores": result.scores,
        "aggregate_score": result.aggregate_score,
        "hallucination_flags": result.hallucination_flags,
        "quality_grade": result.grade if scored else "unscored",
        "quality_scored": scored,
        "judge_needs_rewrite": result.should_rewrite if scored else False,
        "judge_model": result.judge_model,
        "judge_latency_ms": result.latency_ms,
    }
