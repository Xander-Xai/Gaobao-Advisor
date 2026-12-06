"""Paired comparison: deterministic SQL workflow vs dynamic LLM graph path.

Scope note: this is the structured/personalized query class. It is deliberately
NOT the sandboxed Deep Agents research harness. The result informs WHEN dynamic
planning is unnecessary.

Fairness hardening (R06):
* the baseline witness (Arm B receipt) must be passed explicitly with --eval;
* dataset SHA, code SHA, oracle version and model must match the current run;
* the paired case set must equal the expected target set (no silent denominator
  shrinkage from missing/duplicate cases);
* Arm B is re-scored with the *current* oracle from its stored full reply.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from benchmarks.b_lite_20261206.eval_chat import (
    DATASET_REL,
    ORACLE_VERSION,
    RECEIPT_SCHEMA,
    ROOT,
    _parse_sse,
    _payload,
    _result_of,
    _score_case,
    _sha256_file,
    build_cases,
)

TARGET_SCENARIOS = {"sql_fact", "multi_turn_followup"}


def _git(*args: str) -> str | None:
    try:
        return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return None


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def _arm_a(cases: list[dict], db: str, payload: dict | None = None) -> dict[str, dict]:
    os.environ["DATABASE_URL"] = f"sqlite:///{db}"
    os.environ.setdefault("APP_ENV", "test")
    os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:16379/0")
    os.environ.pop("LLM_API_KEY", None)
    os.environ.pop("LLM_BASE_URL", None)

    from httpx import ASGITransport, AsyncClient

    from server.main import app

    out: dict[str, dict] = {}
    group_state: dict[str, dict] = {}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://wf", timeout=60) as client:
        for case in cases:
            if case["scenario"] not in TARGET_SCENARIOS:
                continue
            group = case.get("multi_turn_group")
            prior = group_state.get(group) if group else None
            session_id = (
                prior.get("server_session_id") or prior.get("session_id")
                if prior and case.get("multi_turn_turn") == 2
                else f"wf-{case['case_id'].lower()}"
            )
            headers = (
                {"Authorization": f"Bearer {prior['token']}"}
                if prior and prior.get("token") and case.get("multi_turn_turn") == 2
                else {}
            )
            t0 = time.time()
            resp = await client.post(
                "/api/v1/chat",
                json={"session_id": session_id, "scene": "gaokao", "message": case["input"]},
                headers=headers,
            )
            result = _result_of(_parse_sse(resp.text), http_status=resp.status_code)
            elapsed = round(time.time() - t0, 3)
            scored = _score_case(case, result, payload)
            out[case["case_id"]] = {
                "case_id": case["case_id"],
                "scenario": case["scenario"],
                "route": result.get("route"),
                "task_success": scored["task_success"],
                "failure_codes": scored["failure_codes"],
                "degraded": result.get("degraded"),
                "elapsed_s": elapsed,
                "model_calls": 0,
                "tokens": 0,
            }
            if group:
                bucket = group_state.setdefault(group, {"session_id": session_id})
                if result.get("server_session_id"):
                    bucket["server_session_id"] = result["server_session_id"]
                if result.get("session_token"):
                    bucket["token"] = result["session_token"]
    return out


def _latest_eval() -> Path:
    files = sorted((ROOT / "artifacts/b_lite_20261206").glob("chat_eval_*.json"))
    if not files:
        raise SystemExit("no chat eval receipt found")
    return files[-1]


def _validate_receipt(receipt: dict, expected_ids: set[str], dataset_sha: str, *, allow_legacy: bool) -> dict:
    meta = receipt.get("meta") or {}
    problems: list[str] = []
    if meta.get("schema") != RECEIPT_SCHEMA:
        if not allow_legacy:
            problems.append(f"receipt schema {meta.get('schema')!r} != {RECEIPT_SCHEMA!r} (use --allow-legacy)")
    else:
        if meta.get("dataset_sha256") != dataset_sha:
            problems.append("dataset_sha256 mismatch between receipt and current dataset")
        if meta.get("oracle_version") != ORACLE_VERSION:
            problems.append(f"oracle_version {meta.get('oracle_version')!r} != {ORACLE_VERSION!r}")
        current_git = _git("rev-parse", "HEAD")
        if meta.get("git_sha") and current_git and meta["git_sha"] != current_git:
            if not allow_legacy:
                problems.append("git_sha mismatch: receipt was produced from different code")
        current_model = os.environ.get("LLM_MODEL")
        if meta.get("model_id") and current_model and meta["model_id"] != current_model:
            problems.append("model_id mismatch between receipt and current environment")
    return {"problems": problems, "meta": meta}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="/tmp/gb_eval.db")
    parser.add_argument("--payload", default="/tmp/gb_eval_payload.json")
    parser.add_argument("--eval", default=None, help="explicit Arm B chat-eval receipt (required)")
    parser.add_argument("--allow-latest", action="store_true", help="select newest receipt (legacy only)")
    parser.add_argument("--allow-legacy", action="store_true", help="permit v1 receipts / code-sha mismatch")
    parser.add_argument("--allow-partial", action="store_true", help="permit missing/extra paired cases")
    parser.add_argument("--out", default="artifacts/b_lite_20261206")
    args = parser.parse_args(argv)

    payload = _payload(args.payload)
    cases = build_cases(payload)
    dataset_sha = _sha256_file(ROOT / DATASET_REL) or _sha256_text(json.dumps(cases, ensure_ascii=False, indent=2))
    expected_ids = {c["case_id"] for c in cases if c["scenario"] in TARGET_SCENARIOS}

    if args.eval:
        arm_b_path = Path(args.eval)
    elif args.allow_latest:
        arm_b_path = _latest_eval()
    else:
        raise SystemExit("--eval <receipt.json> is required; refusing mtime-based selection")

    receipt = json.loads(arm_b_path.read_text(encoding="utf-8"))
    validation = _validate_receipt(receipt, expected_ids, dataset_sha, allow_legacy=args.allow_legacy)
    if validation["problems"]:
        raise SystemExit("receipt validation failed:\n- " + "\n- ".join(validation["problems"]))

    records = receipt.get("records") or []
    arm_b_list = [r for r in records if r.get("case_id") in expected_ids]
    if len(arm_b_list) != len({r["case_id"] for r in arm_b_list}):
        raise SystemExit("duplicate case_id in Arm B receipt")
    arm_b = {r["case_id"]: r for r in arm_b_list}
    missing = sorted(expected_ids - set(arm_b))
    extra = sorted(set(arm_b) - expected_ids)
    if (missing or extra) and not args.allow_partial:
        raise SystemExit(f"paired case set mismatch: missing={missing} extra={extra}")

    arm_a = asyncio.run(_arm_a(cases, args.db, payload))

    pairs = []
    for cid in sorted(expected_ids & set(arm_a)):
        a = arm_a[cid]
        b = arm_b.get(cid)
        if not b:
            continue
        reply_full = b.get("reply_full")
        if reply_full is not None:
            b_scored = _score_case(
                next(c for c in cases if c["case_id"] == cid), {"reply": reply_full, "route": b.get("route")}
            )
            b_success = b_scored["task_success"]
            b_failure = b_scored["failure_codes"]
            b_rescored = True
        else:
            b_success = bool(b.get("task_success"))
            b_failure = b.get("failure_codes") or []
            b_rescored = False
        b_llm = b.get("llm") or {}
        pairs.append(
            {
                "case_id": cid,
                "scenario": a["scenario"],
                "A_success": a["task_success"],
                "B_final_success": b_success,
                "B_first_pass": bool(b_success and not b.get("degraded")),
                "A_failure_codes": a["failure_codes"],
                "B_failure_codes": b_failure,
                "B_rescored": b_rescored,
                "A_elapsed_s": a["elapsed_s"],
                "B_elapsed_s": b.get("elapsed_s"),
                "B_degraded": b.get("degraded"),
                "A_model_calls": a["model_calls"],
                "B_model_calls": b_llm.get("model_calls"),
                "A_tokens": a["tokens"],
                "B_tokens": b_llm.get("tokens"),
            }
        )

    n = len(pairs)
    a_success = sum(p["A_success"] for p in pairs)
    b_final = sum(p["B_final_success"] for p in pairs)
    b_first = sum(p["B_first_pass"] for p in pairs)
    quad = {
        "A_ok_B_ok": sum(1 for p in pairs if p["A_success"] and p["B_final_success"]),
        "A_ok_B_fail": sum(1 for p in pairs if p["A_success"] and not p["B_final_success"]),
        "A_fail_B_ok": sum(1 for p in pairs if not p["A_success"] and p["B_final_success"]),
        "A_fail_B_fail": sum(1 for p in pairs if not p["A_success"] and not p["B_final_success"]),
    }
    receipt_sha = hashlib.sha256(arm_b_path.read_bytes()).hexdigest()
    summary = {
        "meta": {
            "schema": "b-lite-workflow-vs-graph/v2",
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "git_sha": _git("rev-parse", "HEAD"),
            "dataset_sha256": dataset_sha,
            "oracle_version": ORACLE_VERSION,
            "n_pairs": n,
            "expected_n": len(expected_ids),
            "missing_case_ids": missing,
            "extra_case_ids": extra,
            "arm_A": "deterministic SQL/template graph, no model key",
            "arm_B": f"real-model graph; receipt={arm_b_path.name}; sha256={receipt_sha}",
            "arm_B_receipt_meta": validation["meta"],
            "scope": "structured/personalized query class only; not the sandboxed Deep Agents research harness",
        },
        "aggregate": {
            "A_success_rate": round(a_success / n, 4) if n else None,
            "B_final_success_rate": round(b_final / n, 4) if n else None,
            "B_first_pass_rate": round(b_first / n, 4) if n else None,
            "A_mean_elapsed_s": round(sum(p["A_elapsed_s"] for p in pairs) / n, 3) if n else None,
            "B_mean_elapsed_s": round(sum(p["B_elapsed_s"] or 0 for p in pairs) / n, 2) if n else None,
            "A_model_calls": sum(p["A_model_calls"] or 0 for p in pairs),
            "B_model_calls": sum(p["B_model_calls"] or 0 for p in pairs),
            "A_tokens": sum(p["A_tokens"] or 0 for p in pairs),
            "B_tokens": sum(p["B_tokens"] or 0 for p in pairs),
            "quadrants": quad,
        },
        "pairs": pairs,
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    (out / f"workflow_vs_agent_v2_{stamp}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# Deterministic SQL workflow vs dynamic LLM graph (structured-query subset)",
        "",
        f"- git_sha: `{summary['meta']['git_sha']}`",
        f"- dataset_sha256: `{dataset_sha}`",
        f"- oracle: `{ORACLE_VERSION}`",
        f"- N paired: {n} / expected {len(expected_ids)} (missing={missing}, extra={extra})",
        f"- Arm A (deterministic, no model): {a_success}/{n} success",
        f"- Arm B (real model) final: {b_final}/{n}; first-pass: {b_first}/{n}",
        f"- model calls A/B: {summary['aggregate']['A_model_calls']}/{summary['aggregate']['B_model_calls']}",
        f"- tokens A/B: {summary['aggregate']['A_tokens']}/{summary['aggregate']['B_tokens']}",
        f"- quadrants: {quad}",
        "",
        "| case | scenario | A | B final | B first-pass | A s | B s | B rescored |",
        "|---|---|:--:|:--:|:--:|---:|---:|:--:|",
    ]
    for p in pairs:
        lines.append(
            f"| {p['case_id']} | {p['scenario']} | {'Y' if p['A_success'] else 'N'} | "
            f"{'Y' if p['B_final_success'] else 'N'} | {'Y' if p['B_first_pass'] else 'N'} | "
            f"{p['A_elapsed_s']} | {p['B_elapsed_s']} | {'Y' if p['B_rescored'] else 'N'} |"
        )
    (out / f"workflow_vs_agent_v2_{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary["aggregate"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
