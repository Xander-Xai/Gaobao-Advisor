"""CodeQL #30 regression: the admin password is never stored or logged.

``scripts/setup_full_env.py`` only writes the PBKDF2 hash. The operator supplies
the plaintext via ``--admin-password`` / ``GAOBAO_ADMIN_PASSWORD``; it must not
appear on stdout/stderr or be written to any file.
"""

from __future__ import annotations

import json
import re
import stat

from scripts.setup_full_env import main
from server.admin.auth import verify_password


def _admin_users(env_text: str) -> list[dict]:
    match = re.search(r"^ADMIN_USERS_JSON='(.+)'$", env_text, re.MULTILINE)
    assert match is not None
    return json.loads(match.group(1))


def test_password_hash_is_written_but_plaintext_is_not(tmp_path, capsys):
    out = tmp_path / ".env.full"
    password = "Closeout-Admin-Pass-2026!"
    assert main(["--out", str(out), "--admin-password", password]) == 0

    captured = capsys.readouterr()
    assert password not in captured.out
    assert password not in captured.err

    users = _admin_users(out.read_text(encoding="utf-8"))
    assert verify_password(password, users[0]["password_hash"])
    assert password not in out.read_text(encoding="utf-8")

    # No sibling plaintext credential file is created.
    assert not (tmp_path / ".env.full.admin-password").exists()
    assert stat.S_IMODE(out.stat().st_mode) == 0o600


def test_password_can_come_from_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("GAOBAO_ADMIN_PASSWORD", "Env-Admin-Pass-2026!")
    out = tmp_path / ".env.full"
    assert main(["--out", str(out)]) == 0
    users = _admin_users(out.read_text(encoding="utf-8"))
    assert verify_password("Env-Admin-Pass-2026!", users[0]["password_hash"])


def test_missing_password_fails_without_writing_env(tmp_path, monkeypatch):
    monkeypatch.delenv("GAOBAO_ADMIN_PASSWORD", raising=False)
    out = tmp_path / ".env.full"
    assert main(["--out", str(out)]) == 2
    assert not out.exists()


def test_force_rewrite_restores_0600_and_does_not_follow_symlink(tmp_path):
    """A pre-existing symlink target must not be overwritten via the link."""
    target = tmp_path / "outside-secret.txt"
    target.write_text("do-not-touch", encoding="utf-8")
    out = tmp_path / ".env.full"
    out.symlink_to(target)

    assert main(["--out", str(out), "--admin-password", "Force-Rewrite-Pass-2026!", "--force"]) == 0

    assert target.read_text(encoding="utf-8") == "do-not-touch"
    assert not out.is_symlink()
    assert stat.S_IMODE(out.stat().st_mode) == 0o600


def test_existing_group_readable_file_is_rewritten_0600(tmp_path):
    out = tmp_path / ".env.full"
    out.write_text("stale", encoding="utf-8")
    out.chmod(0o644)

    assert main(["--out", str(out), "--admin-password", "Rewrite-Me-2026!", "--force"]) == 0
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
