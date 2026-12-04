"""Server-side, deterministic risk policy for managed research authorization.

This module never calls a model. It decides whether a frozen, validated scope
qualifies for automatic approval; everything else stays with the existing
independent human approval flow. Every decision is recorded by the journal in
the same transaction that creates the task.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

from server.agent.admissions_research_taskrun import (
    DATASET,
    IMAGE,
    _configured_model_identity,
    validate_spec,
)

AUTO_APPROVER = "auto_policy:v1"


@dataclass(frozen=True)
class AuthorizationDecision:
    auto_approve: bool
    reasons: tuple[str, ...]

    @property
    def label(self) -> str:
        return "AUTO_AUTHORIZED" if self.auto_approve else "HUMAN_APPROVAL_REQUIRED"


def evaluate_auto_authorization(
    spec: dict,
    *,
    owner: str,
    env: Mapping[str, str] | None = None,
) -> AuthorizationDecision:
    """Return the server policy verdict for a newly created research scope."""
    env = os.environ if env is None else env
    reasons: list[str] = []
    try:
        scope = validate_spec(spec)
    except (ValueError, TypeError, KeyError) as exc:
        return AuthorizationDecision(False, ("scope_invalid:" + str(exc),))

    if str(env.get("ADMISSIONS_RESEARCH_AUTO_AUTHORIZE", "true")).strip().lower() != "true":
        reasons.append("auto_authorization_disabled")
    if str(env.get("ADMISSIONS_RESEARCH_EMERGENCY_STOP", "false")).strip().lower() == "true":
        reasons.append("emergency_stop")
    if str(env.get("ENABLE_OUTBOUND_FETCH", "false")).strip().lower() == "true":
        reasons.append("outbound_fetch_enabled")
    if not owner.startswith("session_"):
        reasons.append("not_a_session_scoped_request")

    dataset_ref = str(env.get("ADMISSIONS_RESEARCH_DATASET_REF", "")).strip()
    if not DATASET.fullmatch(dataset_ref) or spec.get("dataset_ref") != dataset_ref:
        reasons.append("dataset_not_authorized")
    image_id = str(env.get("ADMISSIONS_RESEARCH_IMAGE_ID", "")).strip()
    if not IMAGE.fullmatch(image_id) or spec.get("image_id") != image_id:
        reasons.append("sandbox_image_not_pinned")
    if spec.get("approval_ref") != str(env.get("ADMISSIONS_RESEARCH_APPROVAL_REF", "")).strip():
        reasons.append("approval_policy_mismatch")
    if spec.get("model_id") != str(env.get("ADMISSIONS_RESEARCH_MODEL_ID", "")).strip():
        reasons.append("model_not_approved")
    try:
        identity = _configured_model_identity()
        if "model_identity" in spec and identity != spec["model_identity"]:
            reasons.append("provider_identity_changed")
    except (ValueError, TypeError, OSError):
        reasons.append("provider_identity_unverifiable")
    if scope.year_to - scope.year_from > 4 or len({*scope.school_ids}) != 2:
        reasons.append("scope_exceeds_budget")
    if any(key in spec for key in ("admin", "role", "privilege", "write", "shell")):
        reasons.append("privilege_escalation_marker")

    return AuthorizationDecision(not reasons, tuple(reasons))
