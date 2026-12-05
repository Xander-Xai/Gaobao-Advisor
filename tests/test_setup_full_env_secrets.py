"""CodeQL #30 regression: generated admin password never reaches logs.

``scripts/setup_full_env.py`` used to print the generated admin password. The
plaintext now goes to a 0600 credential file only; stdout/stderr stay clean.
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


def _password_from(credentials_text: str) -> str:
    match = re.search(r"^password=(.+)$", credentials_text, re.MULTILINE)
    assert match is not None
    return match.group(1).strip()


def test_generated_password_is_in_private_file_not_stdout(tmp_path, capsys):
    out = tmp_path / ".env.full"
    assert main(["--out", str(out)]) == 0

    captured = capsys.readouterr()
    credentials = tmp_path / ".env.full.admin-password"
    assert credentials.is_file()
    assert stat.S_IMODE(credentials.stat().st_mode) == 0o600

    password = _password_from(credentials.read_text(encoding="utf-8"))
    assert password not in captured.out
    assert password not in captured.err

    users = _admin_users(out.read_text(encoding="utf-8"))
    assert verify_password(password, users[0]["password_hash"])


def test_custom_credentials_path_is_private(tmp_path):
    out = tmp_path / ".env.full"
    credentials = tmp_path / "admin-credentials.txt"
    assert main(["--out", str(out), "--credentials-out", str(credentials)]) == 0
    assert credentials.is_file()
    assert stat.S_IMODE(credentials.stat().st_mode) == 0o600
    assert _password_from(credentials.read_text(encoding="utf-8"))
