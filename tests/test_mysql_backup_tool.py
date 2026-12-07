"""Safety and format tests for the industrial MySQL backup/restore CLI."""

from __future__ import annotations

import gzip
import hashlib
import io
from pathlib import Path

import pytest

from scripts import mysql_backup


def _target(monkeypatch, database="gaobao_test"):
    monkeypatch.setenv("DATABASE_URL", f"mysql+pymysql://backup_user:p%40ss@127.0.0.1:3306/{database}?charset=utf8mb4")
    return mysql_backup.MySQLTarget.from_environment()


def _write_backup(path: Path, contents=b"CREATE TABLE smoke (id INT);\n"):
    with gzip.open(path, "wb") as stream:
        stream.write(contents)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(path.suffix + ".sha256").write_text(f"{digest}  {path.name}\n", encoding="ascii")
    path.chmod(0o600)
    path.with_suffix(path.suffix + ".sha256").chmod(0o600)


def test_mysql_target_decodes_url_credentials_without_logging(monkeypatch):
    target = _target(monkeypatch)
    assert target.password == "p@ss"
    assert target.host == "127.0.0.1"
    assert target.database == "gaobao_test"


@pytest.mark.parametrize("url", ["sqlite:///tmp/demo.db", "postgresql://user:pass@db/gaobao"])
def test_non_mysql_database_url_is_rejected(monkeypatch, url):
    monkeypatch.setenv("DATABASE_URL", url)
    with pytest.raises(ValueError, match="explicitly select MySQL"):
        mysql_backup.MySQLTarget.from_environment()


def test_restore_requires_exact_confirmation_before_opening_mysql(tmp_path, monkeypatch):
    target = _target(monkeypatch)
    backup = tmp_path / "backup.sql.gz"
    _write_backup(backup)
    monkeypatch.setattr(mysql_backup.subprocess, "Popen", lambda *args, **kwargs: pytest.fail("must not connect"))
    with pytest.raises(ValueError, match="exactly match"):
        mysql_backup._restore(target, backup, "wrong_name", False)


def test_restore_refuses_non_test_database_without_explicit_override(tmp_path, monkeypatch):
    target = _target(monkeypatch, "gaobao_live")
    backup = tmp_path / "backup.sql.gz"
    _write_backup(backup)
    monkeypatch.setattr(mysql_backup.subprocess, "Popen", lambda *args, **kwargs: pytest.fail("must not connect"))
    with pytest.raises(ValueError, match="non-test restore target"):
        mysql_backup._restore(target, backup, "gaobao_live", False)


def test_restore_rejects_modified_backup_before_mysql_is_started(tmp_path, monkeypatch):
    target = _target(monkeypatch)
    backup = tmp_path / "backup.sql.gz"
    _write_backup(backup)
    backup.write_bytes(backup.read_bytes() + b"tamper")
    monkeypatch.setattr(mysql_backup.subprocess, "Popen", lambda *args, **kwargs: pytest.fail("must not connect"))
    with pytest.raises((OSError, ValueError)):
        mysql_backup._restore(target, backup, "gaobao_test", False)


def test_restore_requires_checksum_sidecar(tmp_path, monkeypatch):
    target = _target(monkeypatch)
    backup = tmp_path / "backup.sql.gz"
    with gzip.open(backup, "wb") as stream:
        stream.write(b"CREATE TABLE smoke (id INT);\n")
    monkeypatch.setattr(mysql_backup.subprocess, "Popen", lambda *args, **kwargs: pytest.fail("must not connect"))
    with pytest.raises(ValueError, match="checksum file is missing"):
        mysql_backup._restore(target, backup, "gaobao_test", False)


def test_client_password_is_passed_via_child_environment_not_argv(monkeypatch):
    target = _target(monkeypatch)
    command = mysql_backup._client_args
    monkeypatch.setattr(mysql_backup.shutil, "which", lambda binary: f"/usr/bin/{binary}")
    args = command("mysqldump", target)
    env = mysql_backup._client_environment(target)
    assert target.password not in " ".join(args)
    assert env["MYSQL_PWD"] == target.password


def test_mariadb_dump_client_does_not_receive_mysql_only_gtid_flag(monkeypatch):
    monkeypatch.setattr(mysql_backup.shutil, "which", lambda binary: "/usr/bin/mysqldump")

    class Result:
        returncode = 0
        stdout = "mariadb-dump  Ver 10.11."

    monkeypatch.setattr(mysql_backup.subprocess, "run", lambda *args, **kwargs: Result())
    assert mysql_backup._gtid_compatibility_args() == []


def test_mysql_dump_client_disables_gtid_mutation(monkeypatch):
    monkeypatch.setattr(mysql_backup.shutil, "which", lambda binary: "/usr/bin/mysqldump")

    class Result:
        returncode = 0
        stdout = "mysqldump  Ver 8.4."

    monkeypatch.setattr(mysql_backup.subprocess, "run", lambda *args, **kwargs: Result())
    assert mysql_backup._gtid_compatibility_args() == ["--set-gtid-purged=OFF"]


def test_backup_directory_is_private_and_symlinks_are_rejected(tmp_path):
    directory = tmp_path / "backup"
    mysql_backup._private_directory(directory)
    assert directory.stat().st_mode & 0o777 == 0o700
    target = tmp_path / "actual"
    target.mkdir()
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError, match="non-symlink"):
        mysql_backup._private_directory(link)


def test_backup_streams_gzip_and_writes_checksum_with_private_modes(tmp_path, monkeypatch):
    target = _target(monkeypatch)
    monkeypatch.setattr(mysql_backup.shutil, "which", lambda binary: f"/usr/bin/{binary}")

    class Version:
        returncode = 0
        stdout = "mysqldump Ver 8.4"

    class DumpProcess:
        def __init__(self):
            self.stdout = io.BytesIO(b"CREATE TABLE smoke (id INT);\n")

        def wait(self):
            return 0

    monkeypatch.setattr(mysql_backup.subprocess, "run", lambda *args, **kwargs: Version())
    monkeypatch.setattr(mysql_backup.subprocess, "Popen", lambda *args, **kwargs: DumpProcess())

    path = mysql_backup._backup(target, tmp_path / "backups", keep_days=7)
    checksum = path.with_suffix(path.suffix + ".sha256")
    assert path.is_file() and checksum.is_file()
    assert path.stat().st_mode & 0o777 == 0o600
    assert checksum.stat().st_mode & 0o777 == 0o600
    mysql_backup._verify_gzip(path)
    mysql_backup._verify_checksum(path)
