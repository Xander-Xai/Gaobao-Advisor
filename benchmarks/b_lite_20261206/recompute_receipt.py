#!/usr/bin/env python3
"""Recompute B-Lite chat metrics from a raw receipt without re-running models.

Usage:
  python -m benchmarks.b_lite_20261206.recompute_receipt \
    --receipt artifacts/b_lite_20261206/chat_eval_20261205T232231Z-final.json \
    --dataset benchmarks/b_lite_20261206/datasets/chat_cases_candidate.json \
    --out artifacts/b_lite_20261206/metrics_recomputed_232231Z.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from benchmarks.b_lite_20261206.metrics_contract import recompute


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    result = recompute(receipt, dataset)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({k: v for k, v in result.items() if k not in ("classified",)}, ensure_ascii=False, indent=2))
    print("EVIDENCE", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
