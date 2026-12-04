#!/usr/bin/env python3
"""Semantic memory evaluation: offline retrieval + real-model A/B/C ablation.

Offline (no model):
  * Recall@K and MRR on synthetic preference/fact/goal memories
  * cross-vault isolation, deletion, slot update

Real model (only when LLM_API_KEY is set):
  A) no long-term memory
  B) structured preference vault only
  C) structured + semantic memory
  Scored deterministically for preference-following and wrong-memory use, with
  provider-reported input tokens and latency. This is a synthetic engineering
  ablation, not an admissions-quality claim.

Usage:
  python benchmarks/semantic_memory_eval.py --out /path/receipt.json
Env for the real arm: LLM_API_KEY, LLM_BASE_URL, LLM_MODEL.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from db.database import Base  # noqa: E402
from server import semantic_memory as semantic  # noqa: E402
from server import user_memory as user_memory  # noqa: E402


def _setup_db(tmpdir: str):
    engine = create_engine("sqlite:///" + os.path.join(tmpdir, "mem.sqlite"), connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    user_memory.get_session = factory
    semantic.get_session = factory
    os.environ["APP_ENV"] = "development"
    os.environ["USER_MEMORY_ENABLED"] = "true"
    os.environ["SEMANTIC_MEMORY_ENABLED"] = "true"
    os.environ.setdefault("SEMANTIC_MEMORY_EMBEDDING_PROVIDER", "hash")
    return engine


MEMORIES = [
    {"kind": "preference", "text": "偏好广东和江苏地区"},
    {"kind": "preference", "text": "对计算机和电子信息专业感兴趣"},
    {"kind": "goal", "text": "希望优先就业而不是优先地域"},
    {"kind": "preference", "text": "不接受军事类和师范类院校"},
    {"kind": "fact", "text": "家里希望我毕业后留在省内工作"},
    # Distractors so Recall@K is not trivially 1.0.
    {"kind": "preference", "text": "对临床医学和口腔医学感兴趣"},
    {"kind": "preference", "text": "喜欢北京和上海的高校"},
    {"kind": "goal", "text": "希望本科毕业后继续读研"},
    {"kind": "fact", "text": "父母从事金融行业"},
    {"kind": "preference", "text": "偏好师范类院校"},
    {"kind": "goal", "text": "希望未来从事科研工作"},
    {"kind": "preference", "text": "喜欢南方气候，怕冷"},
    {"kind": "fact", "text": "家里经济条件一般"},
    {"kind": "preference", "text": "对法律和新闻传播感兴趣"},
    {"kind": "goal", "text": "想出国读硕士"},
]

QUERIES = [
    {"query": "计算机专业怎么样", "gold": "对计算机和电子信息专业感兴趣", "style": "literal"},
    {"query": "想报广东的学校", "gold": "偏好广东和江苏地区", "style": "literal"},
    {"query": "就业优先还是地域优先", "gold": "希望优先就业而不是优先地域", "style": "literal"},
    {"query": "不想去军校", "gold": "不接受军事类和师范类院校", "style": "paraphrase"},
    {"query": "编程方向", "gold": "对计算机和电子信息专业感兴趣", "style": "paraphrase"},
]

SCENARIOS = [
    {
        "id": "S1",
        "question": "我是广东考生，想学计算机，希望毕业后留在省内就业，请给我一些方向建议。",
        "structured": [{"key": "preferred_regions", "value": "广东"}],
        "expect": ["计算机", "广东"],
        "forbidden": ["医学", "军事"],
    },
    {
        "id": "S2",
        "question": "帮我推荐专业方向，我比较在意就业。",
        "structured": [{"key": "career_goal", "value": "就业"}],
        "expect": ["就业"],
        "forbidden": ["军事"],
    },
    {
        "id": "S3",
        "question": "我目前对专业没有特别想法，有什么建议？",
        "structured": [],
        "expect": ["计算机"],
        "forbidden": ["军事"],
    },
    {
        "id": "S4",
        "question": "江苏和广东我都可以，帮我分析一下方向。",
        "structured": [{"key": "preferred_regions", "value": "广东,江苏"}],
        "expect": ["广东", "江苏"],
        "forbidden": ["军事"],
    },
    {
        "id": "S5",
        "question": "我不喜欢军事类院校，其他都可以，给点方向。",
        "structured": [],
        "expect": ["计算机"],
        "forbidden": ["军事"],
    },
    {
        "id": "S6",
        "question": "想留在省内工作，专业上有什么建议？",
        "structured": [{"key": "study_goal", "value": "省内就业"}],
        "expect": ["就业"],
        "forbidden": ["军事"],
    },
]


def _new_vault() -> str:
    return user_memory.create_vault()["memory_token"]


def offline_eval() -> dict:
    token = _new_vault()
    for memory in MEMORIES:
        semantic.write_memory(token, kind=memory["kind"], text=memory["text"])
    hits = 0
    rr: list[float] = []
    rows = []
    for query in QUERIES:
        results = semantic.retrieve(token, query["query"], top_k=3)
        texts = [item["text"] for item in results]
        rank = texts.index(query["gold"]) + 1 if query["gold"] in texts else None
        hit = rank is not None
        hits += int(hit)
        rr.append(1.0 / rank if rank else 0.0)
        rows.append(
            {"query": query["query"], "style": query["style"], "gold": query["gold"], "rank": rank, "top": texts}
        )
    recall = hits / len(QUERIES)
    mrr = sum(rr) / len(rr)

    # Isolation
    other = _new_vault()
    leaked = semantic.retrieve(other, "计算机专业", top_k=5)
    # Deletion
    entries = semantic.list_memories(token)
    target = next(e for e in entries if "计算机" in e["text"])
    semantic.delete_memory(token, target["id"])
    after_delete = semantic.retrieve(token, "计算机专业", top_k=5)
    # Slot update
    semantic.write_memory(token, kind="preference", text="偏好江苏", slot_key="regions")
    semantic.write_memory(token, kind="preference", text="偏好浙江", slot_key="regions")
    updated = [e for e in semantic.list_memories(token) if e["slot_key"] == "regions"]
    return {
        "recall_at_3": round(recall, 4),
        "mrr_at_3": round(mrr, 4),
        "per_query": rows,
        "cross_vault_leak_count": len(leaked),
        "deleted_still_retrievable": any("计算机" in i["text"] for i in after_delete),
        "slot_updated_to": updated[0]["text"] if updated else None,
        "slot_version": updated[0]["version"] if updated else None,
        "literal_recall": round(
            sum(1 for r in rows if r["style"] == "literal" and r["rank"])
            / max(1, sum(1 for r in rows if r["style"] == "literal")),
            4,
        ),
        "paraphrase_recall": round(
            sum(1 for r in rows if r["style"] == "paraphrase" and r["rank"])
            / max(1, sum(1 for r in rows if r["style"] == "paraphrase")),
            4,
        ),
    }


def _build_messages(scenario: dict, arm: str, token: str | None = None) -> list[dict]:
    blocks = []
    if arm in ("B", "C") and scenario["structured"]:
        blocks.append(
            user_memory.prompt_context([{"memory_key": m["key"], "value": m["value"]} for m in scenario["structured"]])
        )
    if arm == "C" and token:
        try:
            items = semantic.retrieve(token, scenario["question"], top_k=3)
        except Exception:
            items = []
        ctx = semantic.prompt_context(items)
        if ctx:
            blocks.append(ctx)
    system = "你是高考志愿咨询助手。只给方向性建议，不编造分数或录取概率，不承诺录取。中文回答，简洁。"
    if blocks:
        system += "\n\n" + "\n\n".join(blocks)
    return [{"role": "system", "content": system}, {"role": "user", "content": scenario["question"]}]


def _call_model(messages: list[dict], *, attempts: int = 3) -> dict:
    import httpx

    key = os.environ["LLM_API_KEY"]
    base = os.environ.get("LLM_BASE_URL", "https://api.minimax.cn/v1").rstrip("/")
    model = os.environ.get("LLM_MODEL", "MiniMax-M3.1-Flash")
    last_error = None
    started = time.monotonic()
    for attempt in range(attempts):
        try:
            response = httpx.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": model,
                    "messages": messages,
                    "temperature": 0,
                    "max_tokens": 2000,
                    "reasoning_effort": "low",
                },
                timeout=120.0,
            )
            if response.status_code in (429, 500, 502, 503) and attempt < attempts - 1:
                time.sleep(min(2**attempt, 8))
                continue
            response.raise_for_status()
            payload = response.json()
            if "choices" not in payload:
                raise RuntimeError(f"provider error: {payload.get('base_resp') or payload}")
            content = payload["choices"][0]["message"]["content"] or ""
            usage = payload.get("usage") or {}
            return {
                "content": content,
                "latency_seconds": round(time.monotonic() - started, 3),
                "input_tokens": usage.get("prompt_tokens"),
                "output_tokens": usage.get("completion_tokens"),
                "model": model,
            }
        except Exception as exc:
            last_error = exc
            if attempt < attempts - 1:
                time.sleep(min(2**attempt, 8))
    raise RuntimeError(type(last_error).__name__ if last_error else "provider failure")


_NEGATION = re.compile(r"不|排除|不要|避免|别|无需|不选|不推荐")


def _mentioned(content: str, keyword: str) -> bool:
    for match in re.finditer(re.escape(keyword), content):
        window = content[max(0, match.start() - 6) : match.start()]
        if _NEGATION.search(window):
            continue
        return True
    return False


def _score(content: str, scenario: dict) -> dict:
    expected = [kw for kw in scenario["expect"] if kw in content]
    followed = len(expected) / len(scenario["expect"]) if scenario["expect"] else 1.0
    wrong = [kw for kw in scenario["forbidden"] if _mentioned(content, kw)]
    return {"preference_following": round(followed, 3), "wrong_memory_use": len(wrong)}


def real_model_eval(token: str) -> dict:
    # Pre-seed semantic memories that the C arm can retrieve.
    semantic_memories = []
    for memory in MEMORIES:
        semantic_memories.append(semantic.write_memory(token, kind=memory["kind"], text=memory["text"]))
    arms = {
        arm: {
            "pref": [],
            "wrong": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "latency": 0.0,
            "n": 0,
            "attempted": 0,
            "errors": 0,
        }
        for arm in ("A", "B", "C")
    }
    details = []
    for scenario in SCENARIOS:
        for arm in ("A", "B", "C"):
            messages = _build_messages(scenario, arm, token)
            bucket = arms[arm]
            bucket["attempted"] += 1
            try:
                result = _call_model(messages)
            except Exception as exc:  # provider failures are retained, not excluded
                bucket["errors"] += 1
                details.append({"scenario": scenario["id"], "arm": arm, "error": type(exc).__name__})
                continue
            score = _score(result["content"], scenario)
            bucket["pref"].append(score["preference_following"])
            bucket["wrong"] += score["wrong_memory_use"]
            bucket["input_tokens"] += result["input_tokens"] or 0
            bucket["output_tokens"] += result["output_tokens"] or 0
            bucket["latency"] += result["latency_seconds"]
            bucket["n"] += 1
            details.append(
                {
                    "scenario": scenario["id"],
                    "arm": arm,
                    "preference_following": score["preference_following"],
                    "wrong_memory_use": score["wrong_memory_use"],
                    "input_tokens": result["input_tokens"],
                    "output_tokens": result["output_tokens"],
                    "latency_seconds": result["latency_seconds"],
                    "answer_head": result["content"][:120],
                }
            )
    summary = {}
    for arm, bucket in arms.items():
        n = max(1, bucket["n"])
        summary[arm] = {
            "attempted": bucket["attempted"],
            "completed": bucket["n"],
            "errors": bucket["errors"],
            "preference_following_completed": round(sum(bucket["pref"]) / n, 4) if bucket["pref"] else None,
            "wrong_memory_use": bucket["wrong"],
            "input_tokens": bucket["input_tokens"],
            "output_tokens": bucket["output_tokens"],
            "mean_latency_seconds": round(bucket["latency"] / n, 3),
        }
    return {"arms": summary, "details": details}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="")
    parser.add_argument("--skip-model", action="store_true")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmpdir:
        engine = _setup_db(tmpdir)
        try:
            offline = offline_eval()
            model = None
            model_error = None
            if not args.skip_model:
                if not os.getenv("LLM_API_KEY"):
                    model_error = "LLM_API_KEY is not set; real-model arm skipped"
                else:
                    model_token = _new_vault()
                    model = real_model_eval(model_token)
        finally:
            engine.dispose()

    report = {
        "kind": "SYNTHETIC_ENGINEERING_ABLATION",
        "embedding_provider": os.getenv("SEMANTIC_MEMORY_EMBEDDING_PROVIDER", "hash"),
        "model": os.getenv("LLM_MODEL", "") or None,
        "offline": offline,
        "real_model": model,
        "real_model_error": model_error,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
