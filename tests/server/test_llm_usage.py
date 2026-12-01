"""Usage observation stays provider-reported and never invents an invoice."""

from __future__ import annotations

from types import SimpleNamespace

from server.llm_usage import estimate_cost_cny, extract_usage, provider_label


def test_extracts_openai_compatible_usage_object() -> None:
    usage = SimpleNamespace(
        prompt_tokens=120,
        completion_tokens=30,
        prompt_tokens_details=SimpleNamespace(cached_tokens=40),
    )

    parsed = extract_usage(usage)

    assert parsed is not None
    assert (parsed.input_tokens, parsed.output_tokens, parsed.cached_tokens) == (120, 30, 40)
    assert parsed.source == "provider"


def test_extracts_langchain_usage_metadata_with_cache_details() -> None:
    parsed = extract_usage(
        {
            "input_tokens": 90,
            "output_tokens": 12,
            "input_token_details": {"cache_read": 30},
        }
    )

    assert parsed is not None
    assert (parsed.input_tokens, parsed.output_tokens, parsed.cached_tokens) == (90, 12, 30)


def test_missing_usage_is_not_a_zero() -> None:
    assert extract_usage(None) is None
    assert extract_usage({}) is None


def test_cost_requires_an_operator_rate_card(monkeypatch) -> None:
    monkeypatch.delenv("GAOBAO_LLM_INPUT_COST_CNY_PER_MILLION", raising=False)
    monkeypatch.delenv("GAOBAO_LLM_OUTPUT_COST_CNY_PER_MILLION", raising=False)
    parsed = extract_usage({"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000})

    assert estimate_cost_cny(parsed) is None


def test_cost_estimate_uses_cached_input_rate(monkeypatch) -> None:
    monkeypatch.setenv("GAOBAO_LLM_INPUT_COST_CNY_PER_MILLION", "2")
    monkeypatch.setenv("GAOBAO_LLM_OUTPUT_COST_CNY_PER_MILLION", "8")
    monkeypatch.setenv("GAOBAO_LLM_CACHED_INPUT_COST_CNY_PER_MILLION", "1")
    parsed = extract_usage({"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000, "cache_read": 400_000})

    # 600k billable input * 2 + 400k cached * 1 + 1M output * 8, per million.
    assert str(estimate_cost_cny(parsed)) == "9.600000000"


def test_provider_label_is_a_bounded_host() -> None:
    assert provider_label("https://api.siliconflow.cn/v1") == "api.siliconflow.cn"
    assert provider_label("") == "unknown"
