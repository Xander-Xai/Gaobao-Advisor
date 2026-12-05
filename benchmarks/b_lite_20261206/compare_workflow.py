"""Paired comparison: deterministic SQL workflow vs dynamic LLM graph path.

Same tasks, same synthetic data, same deterministic oracle. Arm A runs with no
model key (the deterministic LangGraph template/SQL path). Arm B reuses the
most recent real-model chat-eval receipt for the identical case_ids.

Scope note: this is the structured/personalized query class. It is deliberately
NOT the sandboxed Deep Agents research harness (that requires the full research
runtime: approved dataset, sandbox image, provider quota). The result informs
WHEN dynamic planning is unnecessary; see docs/evaluation.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from pathlib import Path

from benchmarks.b_lite_20261206.eval_chat import (
    ROOT,
    _parse_sse,
    _payload,
    _result_of,
    _score_case,
    build_cases,
)

TARGET_SCENARIOS = {"sql_fact", "multi_turn_followup"}


async def _arm_a(cases: list[dict], db: str) -> dict[str, dict]:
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
            result = _result_of(_parse_sse(resp.text))
            elapsed = round(time.time() - t0, 3)
            scored = _score_case(case, result)
            out[case["case_id"]] = {
                "case_id": case["case_id"],
                "scenario": case["scenario"],
                "route": result.get("route"),
                "task_success": scored["task_success"],
                "degraded": result.get("degraded"),
                "elapsed_s": elapsed,
                "model_calls": 0,
            }
            if group:
                bucket = group_state.setdefault(group, {"session_id": session_id})
                if result.get("server_session_id"):
                    bucket["server_session_id"] = result["server_session_id"]
                if result.get("session_token"):
                    bucket["token"] = result["session_token"]
    return out


def _latest_eval() -> Path:
    files = sorted((ROOT / "artifacts/b_lite_20261206").glob("chat_eval_*.json"), key=lambda p: p.stat().st_mtime)
    if not files:
        raise SystemExit("no chat eval receipt found")
    return files[-1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="/tmp/gb_eval.db")
    parser.add_argument("--payload", default="/tmp/gb_eval_payload.json")
    parser.add_argument("--eval", default=None)
    args = parser.parse_args(argv)

    payload = _payload(args.payload)
    cases = build_cases(payload)
    arm_a = asyncio.run(_arm_a(cases, args.db))

    arm_b_path = Path(args.eval) if args.eval else _latest_eval()
    arm_b_raw = json.load(open(arm_b_path, encoding="utf-8"))
    arm_b = {r["case_id"]: r for r in arm_b_raw["records"]}

    pairs = []
    for cid, a in arm_a.items():
        b = arm_b.get(cid)
        if not b:
            continue
        pairs.append(
            {
                "case_id": cid,
                "scenario": a["scenario"],
                "A_success": a["task_success"],
                "B_final_success": b["task_success"],
                "B_first_pass": bool(b["task_success"] and not b["degraded"]),
                "A_elapsed_s": a["elapsed_s"],
                "B_elapsed_s": b["elapsed_s"],
                "B_degraded": b["degraded"],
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
    summary = {
        "meta": {
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "n_pairs": n,
            "arm_A": "deterministic SQL/template graph, no model key",
            "arm_B": f"real-model graph (final answers); receipt={arm_b_path.name}",
            "scope": "structured/personalized query class only; not the sandboxed Deep Agents research harness",
        },
        "aggregate": {
            "A_success_rate": round(a_success / n, 4) if n else None,
            "B_final_success_rate": round(b_final / n, 4) if n else None,
            "B_first_pass_rate": round(b_first / n, 4) if n else None,
            "A_mean_elapsed_s": round(sum(p["A_elapsed_s"] for p in pairs) / n, 3) if n else None,
            "B_mean_elapsed_s": round(sum(p["B_elapsed_s"] for p in pairs) / n, 2) if n else None,
            "A_model_calls": 0,
            "B_model_calls_min_per_task": ">=1 (draft; plus diagnostic judge when available)",
            "quadrants": quad,
        },
        "pairs": pairs,
    }
    out = ROOT / "artifacts/b_lite_20261206"
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    (out / f"workflow_vs_agent_{stamp}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# Workflow vs dynamic LLM graph (structured-query subset)",
        "",
        f"- N paired: {n}",
        f"- Arm A (deterministic, no model): {a_success}/{n} success",
        f"- Arm B (real model) final: {b_final}/{n} success; first-pass: {b_first}/{n}",
        f"- quadrants: {quad}",
        f"- mean latency A: {summary['aggregate']['A_mean_elapsed_s']}s vs B: {summary['aggregate']['B_mean_elapsed_s']}s",
        "",
        "| case | scenario | A | B final | B first-pass | A s | B s |",
        "|---|---|:--:|:--:|:--:|---:|---:|",
    ]
    for p in pairs:
        lines.append(
            f"| {p['case_id']} | {p['scenario']} | {'Y' if p['A_success'] else 'N'} | "
            f"{'Y' if p['B_final_success'] else 'N'} | {'Y' if p['B_first_pass'] else 'N'} | "
            f"{p['A_elapsed_s']} | {p['B_elapsed_s']} |"
        )
    (out / f"workflow_vs_agent_{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary["aggregate"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
