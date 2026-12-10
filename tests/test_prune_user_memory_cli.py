"""Operator prune CLI: structured rows always; semantic rows only when enabled."""

from __future__ import annotations

from scripts import prune_user_memory as cli
from server import semantic_memory


def test_semantic_prune_is_opt_in(monkeypatch, capsys):
    monkeypatch.setattr(cli, "prune_expired", lambda limit: {"expired_entries_deleted": 2})
    monkeypatch.setattr(semantic_memory, "enabled", lambda: True)
    monkeypatch.setattr(semantic_memory, "prune_expired", lambda: 3)

    assert cli.main(["--limit", "10", "--include-semantic"]) == 0

    out = capsys.readouterr().out
    assert "expired_entries_deleted=2" in out
    assert "expired_semantic_entries_deleted=3" in out


def test_semantic_prune_reports_skipped_when_disabled(monkeypatch, capsys):
    monkeypatch.setattr(cli, "prune_expired", lambda limit: {"expired_entries_deleted": 1})
    monkeypatch.setattr(semantic_memory, "enabled", lambda: False)

    assert cli.main(["--include-semantic"]) == 0

    out = capsys.readouterr().out
    assert "expired_entries_deleted=1" in out
    assert "expired_semantic_entries_deleted=SKIPPED_DISABLED" in out


def test_semantic_prune_is_not_called_without_flag(monkeypatch, capsys):
    monkeypatch.setattr(cli, "prune_expired", lambda limit: {"expired_entries_deleted": 0})
    called = {"value": False}
    monkeypatch.setattr(semantic_memory, "prune_expired", lambda: called.__setitem__("value", True))

    assert cli.main([]) == 0

    assert called["value"] is False
    assert "expired_semantic_entries_deleted" not in capsys.readouterr().out
