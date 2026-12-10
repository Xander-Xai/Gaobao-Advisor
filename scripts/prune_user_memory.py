"""Trusted operator CLI: physically prune expired user preferences.

Example:
    USER_MEMORY_ENABLED=true python -m scripts.prune_user_memory --limit 200
    USER_MEMORY_ENABLED=true SEMANTIC_MEMORY_ENABLED=true \
      python -m scripts.prune_user_memory --limit 200 --include-semantic

Structured preferences are always pruned. Semantic rows are opt-in because
that subsystem has its own enable flag; when it is disabled the command reports
``SKIPPED_DISABLED`` instead of pretending to have pruned anything.
"""

from __future__ import annotations

import argparse

from server.user_memory import prune_expired


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Remove expired cross-task user memory entries")
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument(
        "--include-semantic",
        action="store_true",
        help="also physically prune expired semantic memory rows when that subsystem is enabled",
    )
    args = parser.parse_args(argv)
    result = prune_expired(limit=args.limit)
    print("expired_entries_deleted=" + str(result["expired_entries_deleted"]))
    if args.include_semantic:
        from server import semantic_memory

        if semantic_memory.enabled():
            print("expired_semantic_entries_deleted=" + str(semantic_memory.prune_expired()))
        else:
            print("expired_semantic_entries_deleted=SKIPPED_DISABLED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
