"""
LLM 配置加载器 — 从 YAML 配置文件 + 环境变量合并生成最终配置。

优先级: 环境变量 > YAML 文件 > 默认值

用法:
    from config.loader import load_llm_config
    CONFIG = load_llm_config()
"""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)


def _load_yaml_simple(path: str) -> dict[str, Any]:
    """极简 YAML 解析器（仅支持本项目需要的子集）。
    不引入 pyyaml 依赖，避免增加安装复杂度。
    支持: 嵌套字典、字符串/数字/null 值、带冒号的引号字符串。

    注意: 使用 partition(":") 只在第一个冒号处分割，因此
    "key: https://example.com:8080/v1" 会正确解析为 key="https://example.com:8080/v1"。
    但如果 VALUE 本身不含引号且包含冒号（如 "note: This is: important"），
    也会被正确解析，因为 partition 只分割第一个冒号。
    """
    result: dict[str, Any] = {}
    current_section: dict[str, Any] = result
    section_stack: list[tuple[int, dict]] = [(-1, result)]

    with open(path, encoding="utf-8") as f:
        for line in f:
            stripped = line.rstrip()
            if not stripped or stripped.lstrip().startswith("#"):
                continue

            indent = len(line) - len(line.lstrip())
            raw = stripped.lstrip()

            # 回退到正确的父级
            while section_stack and indent <= section_stack[-1][0] and len(section_stack) > 1:
                section_stack.pop()
            current_section = section_stack[-1][1]

            if ":" in raw:
                key, _, value = raw.partition(":")
                key = key.strip()
                value = value.strip()

                if value == "" or value == "|":
                    # 子字典或列表开始
                    new_section: dict[str, Any] = {}
                    current_section[key] = new_section
                    section_stack.append((indent, new_section))
                else:
                    current_section[key] = _parse_yaml_value(value)

    return result


def _load_yaml_legacy(path: str) -> dict[str, Any]:
    """Preserve the original Chat parser, including its indentation behavior."""
    result: dict[str, Any] = {}
    section_stack: list[tuple[int, dict]] = [(0, result)]
    with open(path, encoding="utf-8") as f:
        for line in f:
            stripped = line.rstrip()
            if not stripped or stripped.lstrip().startswith("#"):
                continue
            indent = len(line) - len(line.lstrip())
            raw = stripped.lstrip()
            while section_stack and indent <= section_stack[-1][0] and len(section_stack) > 1:
                section_stack.pop()
            current_section = section_stack[-1][1]
            if ":" in raw:
                key, _, value = raw.partition(":")
                key = key.strip()
                value = value.strip()
                if value == "" or value == "|":
                    new_section: dict[str, Any] = {}
                    current_section[key] = new_section
                    section_stack.append((indent + 2, new_section))
                else:
                    current_section[key] = _parse_yaml_value(value)
    return result


def _parse_yaml_value(value: str) -> Any:
    """解析 YAML 值：字符串、数字、布尔、null。"""
    if value in ("null", "~", ""):
        return None
    if value.lower() in ("true", "yes"):
        return True
    if value.lower() in ("false", "no"):
        return False
    # 数字
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        pass
    # 去除引号
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    return value


# 默认草稿生成超时（秒）。与文档化的历史行为一致：120 秒。
DEFAULT_LLM_TIMEOUT_SECONDS = 120.0
MIN_LLM_TIMEOUT_SECONDS = 5.0
MAX_LLM_TIMEOUT_SECONDS = 600.0


def llm_timeout_seconds() -> float:
    """读取草稿生成的超时预算（秒）。

    默认值不变，仍为 120 秒。环境变量 `GAOBAO_LLM_TIMEOUT_SECONDS` 只允许
    运维在部署时调整：慢速或自托管模型常常超过 120 秒，此时草稿会被丢弃
    并退回确定性模板，而调用方看不到任何原因。非法取值回退到默认值，避免
    因配置错误而关闭超时保护。
    """
    raw = os.getenv("GAOBAO_LLM_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_LLM_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        logger.warning("GAOBAO_LLM_TIMEOUT_SECONDS is not a number; using the default budget")
        return DEFAULT_LLM_TIMEOUT_SECONDS
    if not MIN_LLM_TIMEOUT_SECONDS <= value <= MAX_LLM_TIMEOUT_SECONDS:
        logger.warning(
            "GAOBAO_LLM_TIMEOUT_SECONDS must be between %s and %s; using the default budget",
            MIN_LLM_TIMEOUT_SECONDS,
            MAX_LLM_TIMEOUT_SECONDS,
        )
        return DEFAULT_LLM_TIMEOUT_SECONDS
    return value


DEFAULT_PROVIDER_TIMEOUT_SECONDS = 20.0


def provider_timeout_seconds() -> float:
    """读取 Harness/研究链路的 Provider 单次请求超时（秒）。

    默认值不变，仍为 20 秒。此前只有离线 A/B 基准读取
    `GAOBAO_PROVIDER_TIMEOUT_SECONDS`，正式研究链路把 20 秒写死，导致运维
    文档中的「可配置」只对基准成立。这里收敛为同一配置入口；非法取值回退
    默认值，避免配置错误关闭超时保护。
    """
    raw = os.getenv("GAOBAO_PROVIDER_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_PROVIDER_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        logger.warning("GAOBAO_PROVIDER_TIMEOUT_SECONDS is not a number; using the default budget")
        return DEFAULT_PROVIDER_TIMEOUT_SECONDS
    if not MIN_LLM_TIMEOUT_SECONDS <= value <= MAX_LLM_TIMEOUT_SECONDS:
        logger.warning(
            "GAOBAO_PROVIDER_TIMEOUT_SECONDS must be between %s and %s; using the default budget",
            MIN_LLM_TIMEOUT_SECONDS,
            MAX_LLM_TIMEOUT_SECONDS,
        )
        return DEFAULT_PROVIDER_TIMEOUT_SECONDS
    return value


DEFAULT_RESEARCH_OUTPUT_TOKENS = 4096
MAX_RESEARCH_OUTPUT_TOKENS = 8192
MIN_RESEARCH_OUTPUT_TOKENS = 512


def load_research_llm_config(config_path: str | None = None, *, identity_only: bool = False) -> dict[str, Any]:
    """研究链路独立模型配置。

    只读取 RESEARCH_LLM_* / MINIMAX_* 与 Provider 预设，不写回 OPENAI_* 或
    LLM_* 环境变量，避免覆盖普通 Chat、Judge 或其他供应商的全局配置。
    默认使用 MiniMax-M3.1-Flash；旧 OpenAI 配置必须显式选择 openai。
    """
    research_key = os.getenv("RESEARCH_LLM_API_KEY", "").strip()
    research_base = os.getenv("RESEARCH_LLM_BASE_URL", "").strip()
    research_model = os.getenv("RESEARCH_LLM_MODEL", "").strip()
    explicit_provider = os.getenv("RESEARCH_LLM_PROVIDER", "").strip().lower()
    standalone = any((research_key, research_base, research_model))
    if standalone and not all((research_base, research_model, explicit_provider)):
        raise ValueError("Custom research provider, API key, base URL and model must be configured together")
    if standalone and not research_key and not identity_only:
        raise ValueError("Custom research provider, API key, base URL and model must be configured together")
    if config_path is None:
        config_path = os.environ.get(
            "LLM_CONFIG_PATH",
            os.path.join(os.path.dirname(__file__), "llm_providers.yaml"),
        )
    yaml_config: dict[str, Any] = {}
    if not standalone and os.path.exists(config_path):
        yaml_config = _load_yaml_simple(config_path)

    provider_name = explicit_provider or "minimax-m3-flash"
    providers = yaml_config.get("providers", {})
    if not standalone and provider_name not in providers:
        raise ValueError(f"Unknown research LLM provider: {provider_name}")
    preset = providers.get(provider_name, {})
    is_minimax = provider_name.startswith("minimax")
    is_legacy_openai = provider_name == "openai"
    provider_key = (
        os.getenv("MINIMAX_API_KEY", "")
        if is_minimax
        else (os.getenv("OPENAI_API_KEY", "") if is_legacy_openai else "")
    )
    provider_base = (
        os.getenv("MINIMAX_BASE_URL", "")
        if is_minimax
        else ((os.getenv("OPENAI_BASE_URL") or os.getenv("OPENAI_API_BASE") or "") if is_legacy_openai else "")
    )

    raw_limit = os.getenv("RESEARCH_LLM_MAX_OUTPUT_TOKENS", "").strip()
    try:
        output_tokens = int(raw_limit) if raw_limit else int(preset.get("max_tokens") or DEFAULT_RESEARCH_OUTPUT_TOKENS)
    except (ValueError, TypeError):
        output_tokens = DEFAULT_RESEARCH_OUTPUT_TOKENS
    if not MIN_RESEARCH_OUTPUT_TOKENS <= output_tokens <= MAX_RESEARCH_OUTPUT_TOKENS:
        logger.warning("RESEARCH_LLM_MAX_OUTPUT_TOKENS out of range; clamping to a bounded budget")
        output_tokens = min(max(output_tokens, MIN_RESEARCH_OUTPUT_TOKENS), MAX_RESEARCH_OUTPUT_TOKENS)

    return {
        "provider": provider_name,
        "api_key": research_key if standalone else provider_key,
        "base_url": research_base or provider_base or preset.get("base_url") or "",
        "model": (research_model or (os.getenv("MINIMAX_MODEL") if is_minimax else "") or preset.get("model") or ""),
        "max_output_tokens": output_tokens,
        "reasoning_effort": os.getenv("RESEARCH_LLM_REASONING_EFFORT", "low").strip() or "low",
        "is_minimax": is_minimax,
        "timeout": provider_timeout_seconds(),
    }


def require_research_model(model_id: str | None = None, *, config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate the configured endpoint and reject an overriding model ID."""
    config = load_research_llm_config() if config is None else config
    if not all(str(config.get(key) or "").strip() for key in ("api_key", "base_url", "model")):
        raise ValueError("Research model credentials, endpoint and model must be configured")
    if model_id is not None:
        requested = model_id.removeprefix("openai:")
        if not requested or requested != config["model"]:
            raise ValueError("Requested model does not match configured research model")
    return config


def research_http_client(*, transport=None):
    """Never forward provider credentials or request bodies through redirects."""
    import httpx

    return httpx.Client(follow_redirects=False, transport=transport)


def load_llm_config(config_path: str | None = None) -> dict[str, Any]:
    """加载 LLM 配置，合并 YAML + 环境变量。

    Args:
        config_path: YAML 配置文件路径。为 None 时使用默认路径。

    Returns:
        配置字典，包含 base_url, api_key, model, max_tokens, temperature, enable_search
    """
    # 确定 YAML 路径
    if config_path is None:
        config_path = os.environ.get(
            "LLM_CONFIG_PATH",
            os.path.join(os.path.dirname(__file__), "llm_providers.yaml"),
        )

    # 加载 YAML（如果存在）
    yaml_config: dict[str, Any] = {}
    if os.path.exists(config_path):
        yaml_config = _load_yaml_legacy(config_path)

    providers = yaml_config.get("providers", {})
    defaults = yaml_config.get("defaults", {})
    provider_name = os.getenv("LLM_PROVIDER", "").lower()
    if not provider_name:
        provider_name = defaults.get("provider", "deepseek")
    preset = providers.get(provider_name, {})

    # 默认值
    default_temp = defaults.get("temperature", 0.7)
    default_search = defaults.get("enable_search", True)

    # 合并: 环境变量 > YAML > 默认值
    enable_search_raw = os.getenv("ENABLE_SEARCH", "")
    if enable_search_raw:
        enable_search = enable_search_raw.lower() in ("true", "1", "yes")
    else:
        enable_search = default_search

    # temperature: 环境变量 > YAML > 默认值
    temp_raw = os.getenv("LLM_TEMPERATURE", "")
    if temp_raw:
        try:
            temperature = float(temp_raw)
        except (ValueError, TypeError):
            temperature = float(preset.get("temperature", default_temp))
    else:
        temperature = float(preset.get("temperature", default_temp))

    # max_tokens: 环境变量 > YAML > 默认值
    max_tokens_raw = os.getenv("LLM_MAX_TOKENS", "")
    if max_tokens_raw:
        try:
            max_tokens = int(max_tokens_raw)
        except (ValueError, TypeError):
            max_tokens = preset.get("max_tokens") or defaults.get("max_tokens")
    else:
        max_tokens = preset.get("max_tokens") or defaults.get("max_tokens")

    return {
        "base_url": os.getenv("LLM_BASE_URL") or preset.get("base_url", "https://api.deepseek.com"),
        "api_key": os.getenv("LLM_API_KEY", ""),
        "model": os.getenv("LLM_MODEL") or preset.get("model", "deepseek-chat"),
        "max_tokens": max_tokens,
        "temperature": temperature,
        "enable_search": enable_search,
        "timeout": llm_timeout_seconds(),
    }
