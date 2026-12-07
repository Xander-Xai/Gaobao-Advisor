"""Create and restore verified, compressed MySQL backups.

The industrial Compose profile uses managed MySQL. ``scripts/backup_db.sh``
only copies the legacy SQLite file and must not be treated as a MySQL backup.
This tool streams through the native MySQL clients, never materializes an SQL
dump in plaintext on disk, verifies gzip integrity, and atomically publishes
the backup with mode 0600.

Examples::

    DATABASE_URL='mysql+pymysql://user:pass@db.example/gaobao' \
      python -m scripts.mysql_backup backup --directory /secure/backups

    DATABASE_URL='mysql+pymysql://user:pass@test-db/gaobao_restore_test' \
      python -m scripts.mysql_backup restore /secure/backups/gaobao_....sql.gz \
      --confirm-database gaobao_restore_test

The restore command requires the target database name to be typed explicitly.
It refuses to restore to names that do not look like isolated test databases
unless ``--allow-non-test-database`` is explicitly supplied.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import hmac
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
from pathlib import Path
from urllib.parse import unquote, urlsplit

_TEST_DATABASE = re.compile(r"(?:^|[_-])test(?:$|[_-])", re.IGNORECASE)
_CHUNK = 1024 * 1024


@dataclass(frozen=True)
class MySQLTarget:
    host: str
    port: int
    username: str
    password: str
    database: str

    @classmethod
    def from_environment(cls) -> MySQLTarget:
        raw = os.getenv("DATABASE_URL", "").strip()
        parsed = urlsplit(raw)
        if parsed.scheme not in {"mysql", "mysql+pymysql"}:
            raise ValueError("DATABASE_URL must explicitly select MySQL")
        if not parsed.hostname or not parsed.username or parsed.password is None:
            raise ValueError("DATABASE_URL must include host and credentials")
        database = unquote(parsed.path.lstrip("/"))
        if not database or "/" in database:
            raise ValueError("DATABASE_URL must select exactly one database")
        return cls(
            host=parsed.hostname,
            port=parsed.port or 3306,
            username=unquote(parsed.username),
            password=unquote(parsed.password),
            database=database,
        )


def _client_environment(target: MySQLTarget) -> dict[str, str]:
    env = os.environ.copy()
    # MYSQL_PWD avoids placing the password in argv. This env is inherited only
    # by the child process and is never printed or written to the backup.
    env["MYSQL_PWD"] = target.password
    return env


def _client_args(binary: str, target: MySQLTarget) -> list[str]:
    if not shutil.which(binary):
        raise RuntimeError(f"Required MySQL client '{binary}' is not installed")
    return [
        binary,
        f"--host={target.host}",
        f"--port={target.port}",
        f"--user={target.username}",
        "--default-character-set=utf8mb4",
    ]


def _gtid_compatibility_args() -> list[str]:
    """Avoid a MySQL-only flag when the host provides MariaDB's client tools."""
    binary = shutil.which("mysqldump")
    if not binary:
        raise RuntimeError("Required MySQL client 'mysqldump' is not installed")
    version = subprocess.run([binary, "--version"], capture_output=True, text=True, check=False)
    if version.returncode:
        raise RuntimeError("Could not identify the installed mysqldump client")
    return [] if "mariadb" in version.stdout.lower() else ["--set-gtid-purged=OFF"]


def _private_directory(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("Backup directory must be a non-symlink directory")
    path.chmod(0o700)
    return path


def _verify_gzip(path: Path) -> None:
    with gzip.open(path, "rb") as stream:
        while stream.read(_CHUNK):
            pass


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_checksum(path: Path) -> None:
    checksum_path = path.with_suffix(path.suffix + ".sha256")
    if checksum_path.is_symlink() or not checksum_path.is_file():
        raise ValueError("Backup checksum file is missing")
    if checksum_path.stat().st_size > 256:
        raise ValueError("Backup checksum file is malformed")
    fields = checksum_path.read_text(encoding="ascii").strip().split()
    if len(fields) != 2 or fields[1] != path.name or not re.fullmatch(r"[0-9a-f]{64}", fields[0]):
        raise ValueError("Backup checksum file is malformed")
    if not hmac.compare_digest(fields[0], _sha256_file(path)):
        raise ValueError("Backup checksum verification failed")


def _backup(target: MySQLTarget, directory: Path, keep_days: int) -> Path:
    directory = _private_directory(directory)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    final_path = directory / f"gaobao_mysql_{timestamp}.sql.gz"
    if final_path.exists() or final_path.is_symlink():
        raise FileExistsError("Backup destination already exists")
    fd, temporary_name = tempfile.mkstemp(prefix=".gaobao-mysql-", suffix=".tmp", dir=directory)
    temporary_path = Path(temporary_name)
    checksum_tmp: Path | None = None
    try:
        os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, "wb") as raw_output, gzip.GzipFile(fileobj=raw_output, mode="wb", mtime=0) as output:
            command = _client_args("mysqldump", target) + [
                "--single-transaction",
                "--quick",
                "--hex-blob",
                "--routines",
                "--events",
                "--triggers",
                "--no-tablespaces",
                *_gtid_compatibility_args(),
                target.database,
            ]
            with tempfile.TemporaryFile() as error_log:
                process = subprocess.Popen(
                    command, stdout=subprocess.PIPE, stderr=error_log, env=_client_environment(target)
                )
                assert process.stdout is not None
                for chunk in iter(lambda: process.stdout.read(_CHUNK), b""):
                    output.write(chunk)
                process.stdout.close()
                return_code = process.wait()
                if return_code:
                    raise RuntimeError("mysqldump failed; see local MySQL client diagnostics")
            raw_output.flush()
            os.fsync(raw_output.fileno())
        _verify_gzip(temporary_path)
        os.replace(temporary_path, final_path)
        final_path.chmod(0o600)
        digest = _sha256_file(final_path)
        checksum_path = final_path.with_suffix(final_path.suffix + ".sha256")
        if checksum_path.exists() or checksum_path.is_symlink():
            raise FileExistsError("Backup checksum destination already exists")
        checksum_fd, checksum_tmp_name = tempfile.mkstemp(prefix=".gaobao-checksum-", suffix=".tmp", dir=directory)
        checksum_tmp = Path(checksum_tmp_name)
        os.fchmod(checksum_fd, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(checksum_fd, "w", encoding="ascii") as checksum_stream:
            checksum_stream.write(f"{digest}  {final_path.name}\n")
            checksum_stream.flush()
            os.fsync(checksum_stream.fileno())
        os.replace(checksum_tmp, checksum_path)
        _prune(directory, keep_days, final_path)
        return final_path
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        if checksum_tmp is not None:
            checksum_tmp.unlink(missing_ok=True)
        final_path.unlink(missing_ok=True)
        raise


def _prune(directory: Path, keep_days: int, newest: Path) -> None:
    if keep_days < 1:
        raise ValueError("Retention must be at least one day")
    cutoff = datetime.now(UTC) - timedelta(days=keep_days)
    for candidate in directory.glob("gaobao_mysql_*.sql.gz"):
        if candidate == newest or candidate.is_symlink() or not candidate.is_file():
            continue
        modified = datetime.fromtimestamp(candidate.stat().st_mtime, UTC)
        if modified < cutoff:
            candidate.unlink()
            candidate.with_suffix(candidate.suffix + ".sha256").unlink(missing_ok=True)


def _restore(target: MySQLTarget, backup: Path, confirmation: str, allow_non_test: bool) -> None:
    if backup.is_symlink() or not backup.is_file():
        raise ValueError("Backup must be a regular, non-symlink file")
    if confirmation != target.database:
        raise ValueError("Confirmation must exactly match the target database name")
    if not allow_non_test and not _TEST_DATABASE.search(target.database):
        raise ValueError("Refusing non-test restore target without --allow-non-test-database")
    _verify_gzip(backup)
    _verify_checksum(backup)
    command = _client_args("mysql", target) + [target.database]
    with gzip.open(backup, "rb") as source, tempfile.TemporaryFile() as error_log:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=error_log, env=_client_environment(target))
        assert process.stdin is not None
        try:
            for chunk in iter(lambda: source.read(_CHUNK), b""):
                process.stdin.write(chunk)
            process.stdin.close()
            return_code = process.wait()
        except BaseException:
            process.kill()
            process.wait()
            raise
        if return_code:
            raise RuntimeError("mysql restore failed; target may be partially restored")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup", help="stream a verified MySQL dump to gzip")
    backup.add_argument("--directory", type=Path, default=Path(os.getenv("MYSQL_BACKUP_DIR", "backups/mysql")))
    backup.add_argument("--keep-days", type=int, default=7)
    restore = commands.add_parser("restore", help="restore a verified gzip dump to an explicit target")
    restore.add_argument("backup", type=Path)
    restore.add_argument("--confirm-database", required=True)
    restore.add_argument("--allow-non-test-database", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        target = MySQLTarget.from_environment()
        if args.command == "backup":
            path = _backup(target, args.directory, args.keep_days)
            print(f"MySQL backup verified: {path} ({path.stat().st_size} bytes)")
        else:
            _restore(target, args.backup, args.confirm_database, args.allow_non_test_database)
            print(f"MySQL restore completed for explicitly confirmed target: {target.database}")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        # Never include DATABASE_URL, MYSQL_PWD, command arguments or stderr in
        # output: connection strings may contain production credentials.
        print(f"MySQL backup/restore failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
