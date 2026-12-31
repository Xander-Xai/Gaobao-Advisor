"""Fail-closed TypeSafe Jev semantic routing layer.

The deterministic seven-path classifier in ``research_routing`` remains the
baseline and fallback. When ``TYPESAFE_API_KEY`` is configured, Jev is the
default first-pass semantic router for every eligible chat message; setting
``GAOBAO_ROUTING_JEV_ENABLED=false`` disables it. Every timeout, transport
error, invalid answer, low confidence, low fit probability, or low clarity
falls back to the deterministic route. Evidence gates (``REFUSE``),
clarification and profile handling are never overridden.

The industrial profile is always disabled. Only the user message and a
whitelisted scene are sent; session ids, tokens, history and profile fields are
never included.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx

from server.agent.llm_reliability import estimate_tokens
from server.agent.research_routing import (
    CLARIFY,
    DETERMINISTIC_STAT,
    DYNAMIC_RESEARCH,
    PERSONALIZED_GRAPH,
    POLICY_RAG,
    REFUSE,
    SQL_FACT,
    Route,
    classify_request,
)
from server.agent.task_budget import TaskBudget
from server.services.llm_call_guard import BudgetExhausted, LLMQuotaExceeded, amodel_call

logger = logging.getLogger(__name__)

JEV_ENDPOINT = "https://api.typesafe.ai/v1/systemone"
DEFAULT_MODEL = "jev-1.16.0"
NONE_CHOICE = "none"

SEMANTIC_ROUTES = (
    SQL_FACT,
    POLICY_RAG,
    DETERMINISTIC_STAT,
    PERSONALIZED_GRAPH,
    DYNAMIC_RESEARCH,
)

_ROUTE_CRITERIA = {
    SQL_FACT: (
        "查询某所院校、某个专业或某一年的录取分数、最低分、位次、分数线、招生计划等"
        "可从结构化招生数据库核验的确定性事实。"
    ),
    POLICY_RAG: (
        "解释招生政策、规则、批次、选科要求、志愿填报规则，或比较院校/专业的政策要求；"
        "需要政策知识库或可验证引用作为依据。即使句子里有“比较”，只要问的是规则/政策也选此项。"
    ),
    DETERMINISTIC_STAT: (
        "要求统计、分布、均值、中位数、逐年趋势、占比、计数、汇总表或分数区间等可由确定性 SQL/工具计算的统计分析。"
    ),
    PERSONALIZED_GRAPH: (
        "基于考生省份、分数、位次、选科等画像的个性化咨询、一般性问答、学习方法或闲聊，以及无法明确归入其他路线的问题。"
    ),
    DYNAMIC_RESEARCH: (
        "明确要求跨多所院校、多专业或多条件约束进行比较、筛选、排序、规划、组合或"
        "冲稳保志愿方案，需要结构化多阶段研究。政策/规则比较不选此项。"
    ),
    NONE_CHOICE: "消息无关、属于寒暄/闲聊且无法判断，或不属于上述任何一条路线。",
}

_JEV_INSTRUCTIONS = (
    "判断这条高考志愿咨询消息应走哪一条处理路线。只根据消息文本判断；"
    "不确定或不属于任何路线时选择 none。"
    "政策/规则比较即使包含“比较”“学校”也应选 POLICY_RAG，而不是 DYNAMIC_RESEARCH；"
    "只有明确要求跨多院校、多专业、多条件约束的研究/筛选/排序/规划/志愿方案时，"
    "才选 DYNAMIC_RESEARCH。"
)

_FIT_INSTRUCTIONS = "这条消息是否明确属于所列的某一条高考志愿咨询处理路线，而不是闲聊、无关内容或无法判断？"
_FIT_CRITERIA = {
    "true": "消息明确指向某一条路线（事实查询、政策规则、统计、个性化咨询或多条件研究）。",
    "false": "消息是寒暄、无关内容、无法判断，或同时混杂到无法确定单一主导路线。",
}
_CLARITY_INSTRUCTIONS = "用户意图指向单一处理路线的清晰程度"
_CLARITY_CRITERIA = [
    "意图模糊、自相矛盾、缺少对象，或明显不属于任何路线",
    "部分清晰但仍有两个以上可能路线相互竞争",
    "清晰且指向单一明确路线",
]

# Only transport/shape failures open the breaker. A valid model answer that
# fails a confidence gate is an uncertainty signal, not an outage.
_BREAKER_FAILURE_THRESHOLD = 3
_BREAKER_COOLDOWN_SECONDS = 60.0
_consecutive_failures = 0
_breaker_open_until = 0.0


class _InvalidJevResponse(ValueError):
    """The provider returned a response that does not match the contract."""


@dataclass(frozen=True)
class SemanticResult:
    route: Route
    confidence: float
    fit: float
    clarity: float
    model: str


@dataclass(frozen=True)
class RoutingDecision:
    route: Route
    source: str  # "deterministic" | "jev" | "jev_fallback"


def reset_jev_circuit_breaker() -> None:
    """Reset the in-process breaker (tests and process lifecycle)."""
    global _consecutive_failures, _breaker_open_until
    _consecutive_failures = 0
    _breaker_open_until = 0.0


def _breaker_is_open() -> bool:
    return time.monotonic() < _breaker_open_until


def _record_failure() -> None:
    global _consecutive_failures, _breaker_open_until
    _consecutive_failures += 1
    if _consecutive_failures >= _BREAKER_FAILURE_THRESHOLD:
        _breaker_open_until = time.monotonic() + _BREAKER_COOLDOWN_SECONDS
        _consecutive_failures = 0


def _record_success() -> None:
    global _consecutive_failures, _breaker_open_until
    _consecutive_failures = 0
    _breaker_open_until = 0.0


def _env(env: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if env is None else env


def _env_float(
    source: Mapping[str, str],
    name: str,
    default: float,
    *,
    minimum: float,
    maximum: float,
) -> float:
    raw = str(source.get(name, "")).strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        logger.warning("%s is not a number; using default %.2f", name, default)
        return default
    if not math.isfinite(value) or not minimum <= value <= maximum:
        logger.warning("%s must be between %.2f and %.2f; using default %.2f", name, minimum, maximum, default)
        return default
    return value


def jev_routing_enabled(env: Mapping[str, str] | None = None) -> bool:
    """Return True by default when an API key is configured.

    ``GAOBAO_ROUTING_JEV_ENABLED=false`` (or ``0`` / ``no`` / ``off``) is an
    explicit kill switch. Without ``TYPESAFE_API_KEY`` Jev cannot be called and
    the deterministic route is used; the industrial profile is always disabled.
    """
    source = _env(env)
    toggle = str(source.get("GAOBAO_ROUTING_JEV_ENABLED", "true")).strip().lower()
    if toggle in {"false", "0", "no", "off"}:
        return False
    if not str(source.get("TYPESAFE_API_KEY", "")).strip():
        return False
    profile = str(source.get("GAOBAO_RUNTIME_PROFILE", "")).strip()
    if profile:
        return profile != "industrial"
    if env is None:
        from server.industrial_runtime import industrial_enabled

        return not industrial_enabled()
    return True


def _jev_config(env: Mapping[str, str] | None = None) -> dict[str, float | str]:
    source = _env(env)
    return {
        "model": str(source.get("GAOBAO_ROUTING_JEV_MODEL", "")).strip() or DEFAULT_MODEL,
        "timeout": _env_float(source, "GAOBAO_ROUTING_JEV_TIMEOUT_SECONDS", 2.5, minimum=0.5, maximum=10.0),
        "min_confidence": _env_float(source, "GAOBAO_ROUTING_JEV_MIN_CONFIDENCE", 0.85, minimum=0.0, maximum=1.0),
        "min_fit": _env_float(source, "GAOBAO_ROUTING_JEV_MIN_FIT", 0.70, minimum=0.0, maximum=1.0),
        "min_clarity": _env_float(source, "GAOBAO_ROUTING_JEV_MIN_CLARITY", 1.0, minimum=0.0, maximum=2.0),
    }


def _safe_scene(scene: str | None) -> str:
    value = str(scene or "").strip().lower()
    if value in {"gaokao", "kaoyan", "career", "general"}:
        return value
    return "general"


def _build_payload(model: str, message: str, scene: str | None) -> dict[str, Any]:
    return {
        "model": model,
        "state": {"message": message, "scene": _safe_scene(scene)},
        "questions": {
            "route": {
                "type": "choice",
                "instructions": _JEV_INSTRUCTIONS,
                "criteria": dict(_ROUTE_CRITERIA),
            },
            "fits_route": {
                "type": "noul",
                "instructions": _FIT_INSTRUCTIONS,
                "criteria": dict(_FIT_CRITERIA),
            },
            "clarity": {
                "type": "score",
                "instructions": _CLARITY_INSTRUCTIONS,
                "criteria": list(_CLARITY_CRITERIA),
            },
        },
    }


def _required_float(value: Any, *, name: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _InvalidJevResponse(f"{name} must be numeric")
    number = float(value)
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise _InvalidJevResponse(f"{name} is outside [{minimum}, {maximum}]")
    return number


def _parse_semantic_response(
    data: Any,
    *,
    model: str,
    min_confidence: float,
    min_fit: float,
    min_clarity: float,
) -> SemanticResult | None:
    if not isinstance(data, dict):
        raise _InvalidJevResponse("response body must be an object")
    answers = data.get("answers")
    if not isinstance(answers, dict):
        raise _InvalidJevResponse("answers must be an object")
    route_answer = answers.get("route")
    fit_answer = answers.get("fits_route")
    clarity_answer = answers.get("clarity")
    if not all(isinstance(answer, dict) for answer in (route_answer, fit_answer, clarity_answer)):
        raise _InvalidJevResponse("missing route answers")

    choice = route_answer.get("choice")
    if choice == NONE_CHOICE:
        return None
    if choice not in SEMANTIC_ROUTES:
        raise _InvalidJevResponse("unknown route choice")
    confidence = _required_float(route_answer.get("confidence"), name="confidence", minimum=0.0, maximum=1.0)
    fit = _required_float(fit_answer.get("noul"), name="noul", minimum=0.0, maximum=1.0)
    clarity = _required_float(clarity_answer.get("score"), name="score", minimum=0.0, maximum=2.0)
    if confidence < min_confidence or fit < min_fit or clarity < min_clarity:
        return None

    response_model = data.get("model")
    resolved_model = response_model if isinstance(response_model, str) and response_model else model
    return SemanticResult(
        route=Route(choice, f"jev semantic route (confidence={confidence:.2f})"),
        confidence=confidence,
        fit=fit,
        clarity=clarity,
        model=resolved_model,
    )


async def classify_request_semantic(
    message: str,
    *,
    scene: str | None = None,
    env: Mapping[str, str] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    task_budget: TaskBudget | None = None,
) -> SemanticResult | None:
    """Ask Jev for a gated semantic route suggestion, or return None.

    ``None`` means "use the deterministic classifier". It is returned for a
    disabled feature, an open circuit breaker, transport/shape failures, quota
    or budget denial, and any answer that fails the confidence/fit/clarity
    gates.
    """
    if not jev_routing_enabled(env):
        return None
    if _breaker_is_open():
        return None

    source = _env(env)
    api_key = str(source.get("TYPESAFE_API_KEY", "")).strip()
    config = _jev_config(source)
    model = str(config["model"])
    payload = _build_payload(model, message, scene)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    timeout = httpx.Timeout(float(config["timeout"]))
    estimated_input_tokens = max(1, estimate_tokens(json.dumps(payload, ensure_ascii=False)))
    try:
        async with amodel_call(
            "typesafe",
            model,
            operation="chat_routing",
            estimated_input_tokens=estimated_input_tokens,
            reserved_output_tokens=256,
            task_budget=task_budget,
        ) as call:
            async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
                response = await client.post(JEV_ENDPOINT, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
            usage = data.get("usage") if isinstance(data, dict) else None
            call.settle(usage)
    except (BudgetExhausted, LLMQuotaExceeded) as exc:
        logger.warning(
            "Jev routing admission rejected (%s); using deterministic fallback",
            type(exc).__name__,
        )
        return None
    except Exception as exc:
        _record_failure()
        logger.warning(
            "Jev routing request failed (%s); using deterministic fallback",
            type(exc).__name__,
        )
        return None

    try:
        result = _parse_semantic_response(
            data,
            model=model,
            min_confidence=float(config["min_confidence"]),
            min_fit=float(config["min_fit"]),
            min_clarity=float(config["min_clarity"]),
        )
    except (ValueError, TypeError) as exc:
        _record_failure()
        logger.warning(
            "Jev routing response rejected (%s); using deterministic fallback",
            type(exc).__name__,
        )
        return None

    _record_success()
    return result


async def classify_chat_request(
    message: str,
    *,
    scene: str | None = None,
    env: Mapping[str, str] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    task_budget: TaskBudget | None = None,
    is_research_request: bool | None = None,
) -> RoutingDecision:
    """Classify one chat message with Jev first-pass and deterministic fallback."""
    deterministic = classify_request(message, is_research_request=is_research_request)
    if is_research_request is not None:
        return RoutingDecision(deterministic, "deterministic")
    try:
        if not jev_routing_enabled(env):
            return RoutingDecision(deterministic, "deterministic")
        semantic = await classify_request_semantic(
            message,
            scene=scene,
            env=env,
            transport=transport,
            task_budget=task_budget,
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.warning(
            "Jev routing semantic step failed (%s); using deterministic fallback",
            type(exc).__name__,
        )
        return RoutingDecision(deterministic, "jev_fallback")
    if semantic is None:
        return RoutingDecision(deterministic, "jev_fallback")
    return RoutingDecision(semantic.route, "jev")


def reconcile_post_graph_decision(
    deterministic: Route,
    decision: RoutingDecision,
    *,
    knowledge_query: bool,
    rag_evidence: bool | None,
) -> RoutingDecision:
    """Apply a gated semantic route after graph evidence is known.

    Deterministic REFUSE and CLARIFY stay terminal. A semantic POLICY_RAG label
    requires verified RAG evidence. A semantic DYNAMIC_RESEARCH label is never
    introduced after the graph ran (research scheduling happens before the
    graph). Every other case keeps the deterministic result and marks the
    source as a fallback when Jev had been attempted.
    """
    if deterministic.path in (REFUSE, CLARIFY):
        source = "deterministic" if decision.source == "deterministic" else "jev_fallback"
        return RoutingDecision(deterministic, source)
    if decision.source != "jev":
        return RoutingDecision(deterministic, decision.source)
    semantic = decision.route
    if semantic.path == DYNAMIC_RESEARCH:
        return RoutingDecision(deterministic, "jev_fallback")
    if semantic.path == POLICY_RAG and rag_evidence is not True:
        refusal = Route(REFUSE, "semantic policy route requires verified RAG evidence")
        return RoutingDecision(refusal, "jev_fallback")
    return RoutingDecision(semantic, "jev")


def reconcile_post_graph_route(
    deterministic: Route,
    decision: RoutingDecision,
    *,
    knowledge_query: bool,
    rag_evidence: bool | None,
) -> Route:
    """Backward-compatible Route-only wrapper around the decision reconciler."""
    return reconcile_post_graph_decision(
        deterministic,
        decision,
        knowledge_query=knowledge_query,
        rag_evidence=rag_evidence,
    ).route
