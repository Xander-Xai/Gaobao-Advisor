"""Operator tool: re-embed semantic memory rows written with the hash fallback.

Rows written while the primary embedding provider was down are tagged
``embedding_model='hash-v1'`` and are intentionally never compared with the
provider's vector space. When the provider recovers, an operator may migrate
those rows explicitly. This command is dry-run by default and refuses to write
anything if the primary embedder still falls back to hashing.

Examples:
    SEMANTIC_MEMORY_ENABLED=true python -m scripts.reembed_semantic_memory --limit 50
    SEMANTIC_MEMORY_ENABLED=true python -m scripts.reembed_semantic_memory --limit 50 --apply
"""

from __future__ import annotations

import argparse

from db.models import SemanticMemoryEntry, _utcnow
from server import semantic_memory


def _hash_model() -> str:
    return semantic_memory.HashingEmbedding.model_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Re-embed hash-fallback semantic memory rows")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--apply", action="store_true", help="write changes (default: dry run)")
    args = parser.parse_args(argv)

    if not semantic_memory.enabled():
        print("semantic_memory=DISABLED (set SEMANTIC_MEMORY_ENABLED=true)")
        return 2

    limit = max(1, args.limit)
    db = semantic_memory.get_session()
    try:
        rows = (
            db.query(SemanticMemoryEntry)
            .filter(SemanticMemoryEntry.embedding_model == _hash_model())
            .order_by(SemanticMemoryEntry.id)
            .limit(limit)
            .all()
        )
        if not rows:
            print("candidates=0")
            return 0

        embedder = semantic_memory.get_embedder()
        vectors = embedder.embed([row.text for row in rows])
        effective = semantic_memory._effective_model_id(embedder)  # noqa: SLF001 - same subsystem
        if effective == _hash_model():
            print(f"candidates={len(rows)} primary=UNAVAILABLE (refusing to write)")
            return 3

        if not args.apply:
            print(f"candidates={len(rows)} primary={effective} apply=no")
            return 0

        for row, vector in zip(rows, vectors, strict=True):
            row.embedding = semantic_memory._pack(vector)  # noqa: SLF001
            row.embedding_dim = int(vector.shape[0])
            row.embedding_model = effective
            row.updated_at = _utcnow()
        db.commit()
        print(f"candidates={len(rows)} reembedded={len(rows)} primary={effective}")
        return 0
    except Exception as exc:  # pragma: no cover - operator boundary
        db.rollback()
        print(f"reembed_failed={type(exc).__name__}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
