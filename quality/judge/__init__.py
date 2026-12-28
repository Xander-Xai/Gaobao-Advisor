"""judge — LLM-as-Judge 质量评估系统。

提供基于 LLM 的多维度质量评估和幻觉检测能力。

用法:
    from quality.judge import QualityJudge

    judge = QualityJudge()
    result = await judge.evaluate(
        query="680分能上什么大学？",
        reply="680分可以报考清华大学...",
        context={"knowledge_chunks": "..."},
    )
    print(result.grade)        # excellent / pass / fail
    print(result.should_rewrite)  # True / False
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any

from quality.judge.hallucination import HallucinationDetector
from quality.judge.judge_router import JudgeRouter
from quality.judge.scorecard import (
    DIMENSION_WEIGHTS,
    DimensionScore,
    JudgeResult,
    compute_aggregate,
)

logger = logging.getLogger(__name__)

# The judge is diagnostic: it must never dominate the user-visible latency of
# an answer that already passed the deterministic evidence/source gates. The
# per-dimension budget bounds a single provider call; this total budget bounds
# the whole scoring round. Invalid values fall back to the documented default.
_DEFAULT_TOTAL_TIMEOUT_SECONDS = 8.0


def _judge_total_timeout_seconds() -> float:
    raw = os.getenv("GAOBAO_JUDGE_TOTAL_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return _DEFAULT_TOTAL_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        logger.warning("GAOBAO_JUDGE_TOTAL_TIMEOUT_SECONDS is not a number; using the default budget")
        return _DEFAULT_TOTAL_TIMEOUT_SECONDS
    if not 1.0 <= value <= 120.0:
        logger.warning("GAOBAO_JUDGE_TOTAL_TIMEOUT_SECONDS must be between 1 and 120; using the default budget")
        return _DEFAULT_TOTAL_TIMEOUT_SECONDS
    return value


class QualityJudge:
    """LLM-as-Judge 质量评估器。

    协调维度评分和幻觉检测，输出完整的评估结果。
    """

    def __init__(
        self,
        model_name: str | None = None,
        *,
        call_guard: Any | None = None,
        observe_usage: Any | None = None,
        provider_labeler: Any | None = None,
    ) -> None:
        """初始化评估器。

        Args:
            model_name: 评分使用的 LLM 模型名称。为 None 时从配置加载。
            call_guard: Optional provider admission guard injected by the server
                layer. Standalone quality usage falls back to a no-op guard.
            observe_usage: Optional usage observation callable.
            provider_labeler: Optional provider-label resolver.
        """
        self._router = JudgeRouter(
            model_name=model_name,
            call_guard=call_guard,
            observe_usage=observe_usage,
            provider_labeler=provider_labeler,
        )
        self._hallucination_detector = HallucinationDetector()

    async def evaluate(
        self,
        query: str,
        reply: str,
        context: dict[str, Any] | None = None,
    ) -> JudgeResult:
        """评估 AI 回答的质量。

        1. 并行调用 JudgeRouter 评估 4 个维度
        2. 调用 HallucinationDetector 检测幻觉
        3. 计算聚合分数
        4. 返回 JudgeResult

        Args:
            query: 用户原始问题。
            reply: AI 生成的回答。
            context: 评估上下文，可包含:
                - knowledge_chunks: 知识库参考文本
                - conversation_history: 对话历史

        Returns:
            JudgeResult 完整评估结果。
        """
        start_time = time.monotonic()
        context = context or {}

        knowledge_chunks = context.get("knowledge_chunks")
        conversation_history = context.get("conversation_history")

        # 1. 并行评估所有维度, bounded by a whole-round deadline. The
        # deterministic hallucination detector below still runs on timeout, so
        # the safety-relevant flags are not lost when the provider is slow.
        total_timeout = _judge_total_timeout_seconds()
        try:
            dimensions = await asyncio.wait_for(
                self._router.evaluate_all(
                    query=query,
                    reply=reply,
                    knowledge_chunks=knowledge_chunks,
                    conversation_history=conversation_history,
                ),
                timeout=total_timeout,
            )
        except asyncio.TimeoutError:
            logger.warning("Judge total budget exceeded (%.1fs); marking dimensions unscored", total_timeout)
            dimensions = [
                DimensionScore(
                    dimension=dim,
                    score=50.0,
                    reason=f"总预算超时 ({total_timeout:.1f}s)",
                    unscored=True,
                )
                for dim in DIMENSION_WEIGHTS
            ]

        # 2. 幻觉检测
        hallucination_flags = self._hallucination_detector.detect(
            reply=reply,
            query=query,
            knowledge_chunks=knowledge_chunks,
        )

        # 3. 计算聚合分数
        scores = {d.dimension: d.score for d in dimensions}
        aggregate_score = compute_aggregate(scores)

        # 4. 计算延迟
        elapsed_ms = int((time.monotonic() - start_time) * 1000)

        return JudgeResult(
            scores=scores,
            aggregate_score=aggregate_score,
            dimensions=dimensions,
            hallucination_flags=hallucination_flags,
            judge_model=self._router.model_name,
            latency_ms=elapsed_ms,
        )

    def evaluate_sync(
        self,
        query: str,
        reply: str,
        context: dict[str, Any] | None = None,
    ) -> JudgeResult:
        """同步版本的评估方法。

        在没有事件循环的场景下使用，内部创建临时事件循环。
        """
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            # 已有运行中的事件循环，使用 nest_asyncio 或新线程
            import concurrent.futures

            pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            try:
                future = pool.submit(
                    asyncio.run,
                    self.evaluate(query, reply, context),
                )
                # The async path is already bounded by the judge total budget;
                # add a small scheduling allowance rather than a fixed 30 s.
                return future.result(timeout=_judge_total_timeout_seconds() + 2.0)
            finally:
                pool.shutdown(wait=False)
        else:
            return asyncio.run(self.evaluate(query, reply, context))
