"""Re-embed operator tool: dry-run, apply, idempotency and fail-closed."""

from __future__ import annotations

import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db.database import Base
from db.models import SemanticMemoryEntry
from scripts import reembed_semantic_memory as cli
from server import semantic_memory
from server import user_memory as user_service


class _FailingPrimary:
    model_id = "minimax-embo-01"
    dim = 1536

    def embed(self, texts, *, query=False):
        raise RuntimeError("provider down")


class _HealthyPrimary:
    model_id = "minimax-embo-01"
    dim = 1536

    def embed(self, texts, *, query=False):
        return [np.full(1536, 0.1, dtype="float32") for _ in texts]


@pytest.fixture
def sem(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "reembed.sqlite"))
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(user_service, "get_session", factory)
    monkeypatch.setattr(semantic_memory, "get_session", factory)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("USER_MEMORY_ENABLED", "true")
    monkeypatch.setenv("SEMANTIC_MEMORY_ENABLED", "true")
    token = user_service.create_vault()["memory_token"]
    yield token, factory
    engine.dispose()


def _write_hash_row(token: str, monkeypatch) -> None:
    fallback = semantic_memory._FallbackEmbedding(_FailingPrimary(), semantic_memory.HashingEmbedding())
    monkeypatch.setattr(semantic_memory, "get_embedder", lambda: fallback)
    semantic_memory.write_memory(token, kind="goal", text="希望在省内就业")


def test_dry_run_does_not_write(sem, monkeypatch, capsys):
    token, factory = sem
    _write_hash_row(token, monkeypatch)
    monkeypatch.setattr(semantic_memory, "get_embedder", lambda: _HealthyPrimary())

    assert cli.main(["--limit", "10"]) == 0
    assert "apply=no" in capsys.readouterr().out

    db = factory()
    try:
        assert db.query(SemanticMemoryEntry).one().embedding_model == "hash-v1"
    finally:
        db.close()


def test_apply_reembeds_and_is_idempotent(sem, monkeypatch, capsys):
    token, factory = sem
    _write_hash_row(token, monkeypatch)
    monkeypatch.setattr(semantic_memory, "get_embedder", lambda: _HealthyPrimary())

    assert cli.main(["--apply"]) == 0

    db = factory()
    try:
        row = db.query(SemanticMemoryEntry).one()
        assert row.embedding_model == "minimax-embo-01"
        assert row.embedding_dim == 1536
    finally:
        db.close()

    capsys.readouterr()
    assert cli.main(["--apply"]) == 0
    assert "candidates=0" in capsys.readouterr().out


def test_refuses_to_write_when_primary_is_still_down(sem, monkeypatch, capsys):
    token, factory = sem
    _write_hash_row(token, monkeypatch)
    fallback = semantic_memory._FallbackEmbedding(_FailingPrimary(), semantic_memory.HashingEmbedding())
    monkeypatch.setattr(semantic_memory, "get_embedder", lambda: fallback)

    assert cli.main(["--apply"]) == 3
    assert "primary=UNAVAILABLE" in capsys.readouterr().out

    db = factory()
    try:
        assert db.query(SemanticMemoryEntry).one().embedding_model == "hash-v1"
    finally:
        db.close()
