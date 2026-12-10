"""Real-MySQL regression for T-12 vault erasure (structured + semantic rows).

The SQLite test proves the cascade logic; this test proves the same transaction
on MySQL with the real ``semantic_memory_entries.vault_id`` foreign key.

Run locally against a disposable database whose name contains ``test``::

    MYSQL_TEST_URL='mysql+pymysql://root:testroot@127.0.0.1:13306/gaobao_test?charset=utf8mb4' \
      .venv/bin/python -m pytest tests/test_memory_mysql.py -q
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db.database import Base
from db.models import SemanticMemoryEntry, UserMemoryEntry, UserMemoryVault
from server import semantic_memory as semantic
from server import user_memory as user_service
from tests.mysql_guard import ensure_test_database

MYSQL_URL = os.getenv("MYSQL_TEST_URL", "").strip()
pytestmark = [
    pytest.mark.mysql,
    pytest.mark.skipif(not MYSQL_URL, reason="MYSQL_TEST_URL is not set"),
]


@pytest.fixture
def mysql_factory(monkeypatch):
    engine = create_engine(MYSQL_URL, pool_pre_ping=True, pool_recycle=1800)
    ensure_test_database(engine, MYSQL_URL)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    monkeypatch.setattr(user_service, "get_session", factory)
    monkeypatch.setattr(semantic, "get_session", factory)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("USER_MEMORY_ENABLED", "true")
    monkeypatch.setenv("SEMANTIC_MEMORY_ENABLED", "true")
    monkeypatch.setenv("SEMANTIC_MEMORY_EMBEDDING_PROVIDER", "hash")
    try:
        yield factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_vault_erasure_cascades_semantic_rows_on_mysql(mysql_factory):
    token = user_service.create_vault()["memory_token"]
    other = user_service.create_vault()["memory_token"]

    user_service.put_memory(token, "preferred_regions", "希望留在省内就业", expected_version=0)
    semantic.write_memory(token, kind="goal", text="希望从事人工智能相关工作")
    user_service.put_memory(other, "preferred_regions", "希望去北京", expected_version=0)
    semantic.write_memory(other, kind="goal", text="希望从事金融相关工作")

    db = mysql_factory()
    try:
        vault_id = (
            db.query(UserMemoryVault).filter(UserMemoryVault.id == user_service.vault_id_for_token(token)).one().id
        )
        assert db.query(UserMemoryEntry).filter(UserMemoryEntry.vault_id == vault_id).count() == 1
        assert db.query(SemanticMemoryEntry).filter(SemanticMemoryEntry.vault_id == vault_id).count() == 1
    finally:
        db.close()

    result = user_service.erase_vault(token)
    assert result["deleted_entries"] == 1
    assert result["deleted_semantic_entries"] == 1

    db = mysql_factory()
    try:
        assert db.query(UserMemoryVault).filter(UserMemoryVault.id == vault_id).count() == 0
        assert db.query(UserMemoryEntry).filter(UserMemoryEntry.vault_id == vault_id).count() == 0
        assert db.query(SemanticMemoryEntry).filter(SemanticMemoryEntry.vault_id == vault_id).count() == 0
        # The other vault is untouched.
        other_id = user_service.vault_id_for_token(other)
        assert db.query(UserMemoryEntry).filter(UserMemoryEntry.vault_id == other_id).count() == 1
        assert db.query(SemanticMemoryEntry).filter(SemanticMemoryEntry.vault_id == other_id).count() == 1
    finally:
        db.close()

    # A repeated erase of the already-deleted vault is a clean unauthorized
    # failure, not an IntegrityError or partial delete.
    with pytest.raises(user_service.MemoryUnauthorized):
        user_service.erase_vault(token)
