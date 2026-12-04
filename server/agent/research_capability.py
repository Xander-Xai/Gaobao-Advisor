"""Server-side gate for the managed complex-research capability.

The feature is available by default in a configured runtime. The two boolean
switches are the operator-facing control surface: ``ADMISSIONS_RESEARCH_ENABLED``
is the master switch and ``ADMISSIONS_RESEARCH_EMERGENCY_STOP`` is the emergency
kill switch. Missing credentials, data references or sandbox images are reported
as explicit reasons; they never silently downgrade to a fabricated result.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DATASET = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
IMAGE = re.compile(r"sha256:[0-9a-f]{64}")

REQUIRED_CONFIG = (
    "ADMISSIONS_RESEARCH_DATASET_REF",
    "ADMISSIONS_RESEARCH_JOURNAL",
    "ADMISSIONS_RESEARCH_MODEL_ID",
    "ADMISSIONS_RESEARCH_IMAGE_ID",
    "ADMISSIONS_RESEARCH_APPROVAL_REF",
)


@dataclass(frozen=True)
class Capability:
    enabled: bool
    reasons: tuple[str, ...]

    @property
    def message(self) -> str:
        if self.enabled:
            return "复杂研究能力可用"
        return "复杂研究能力不可用：" + "；".join(self.reasons)


def _flag(name: str, default: str, env: Mapping[str, str]) -> bool:
    return str(env.get(name, default)).strip().lower() == "true"


def _valid_journal(value: str) -> bool:
    try:
        path = Path(value)
        if not path.is_absolute() or path.is_symlink() or path.parent.is_symlink():
            return False
        try:
            parent = path.parent.stat()
        except FileNotFoundError:
            return True
        import stat

        return stat.S_ISDIR(parent.st_mode) and not parent.st_mode & 0o077
    except OSError:
        return False


def research_gate(env: Mapping[str, str] | None = None) -> Capability:
    """Evaluate request-time availability without calling a provider or Docker."""
    env = os.environ if env is None else env
    reasons: list[str] = []
    if not _flag("ADMISSIONS_RESEARCH_ENABLED", "true", env):
        reasons.append("研究能力已由主开关关闭")
    if not _flag("ADMISSIONS_RESEARCH_USER_REQUESTS_ENABLED", "true", env):
        reasons.append("用户提交入口已关闭")
    if _flag("ADMISSIONS_RESEARCH_EMERGENCY_STOP", "false", env):
        reasons.append("研究能力处于紧急停止状态")
    for name in REQUIRED_CONFIG:
        if not str(env.get(name, "")).strip():
            reasons.append(f"缺少配置 {name}")
    dataset = str(env.get("ADMISSIONS_RESEARCH_DATASET_REF", "")).strip()
    if dataset and not DATASET.fullmatch(dataset):
        reasons.append("授权数据引用格式无效")
    image = str(env.get("ADMISSIONS_RESEARCH_IMAGE_ID", "")).strip()
    if image and not IMAGE.fullmatch(image):
        reasons.append("Sandbox 镜像必须是 sha256 固定摘要")
    journal = str(env.get("ADMISSIONS_RESEARCH_JOURNAL", "")).strip()
    if journal and not _valid_journal(journal):
        reasons.append("私有任务日志目录无效或权限过宽")
    return Capability(not reasons, tuple(reasons))


def research_execution_readiness(env: Mapping[str, str] | None = None) -> Capability:
    """Add the model credential preflight required before any paid execution."""
    env = os.environ if env is None else env
    gate = research_gate(env)
    reasons = list(gate.reasons)
    try:
        from config.loader import require_research_model

        require_research_model(env.get("ADMISSIONS_RESEARCH_MODEL_ID") or None)
    except (ValueError, TypeError, OSError):
        reasons.append("研究模型凭据或批准的端点未配置")
    return Capability(not reasons, tuple(reasons))
