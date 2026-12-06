"""Generate .env.full for the standard Java/MySQL/Redis local stack.

    python scripts/setup_full_env.py
    python scripts/compose_standard.py up --build -d

The standard entry loads .env.full and adds docker-compose.yml,
docker-compose.full.yml and docker-compose.java.yml with the full and java
profiles. The equivalent explicit command is:
    docker compose --env-file .env.full \
      -f docker-compose.yml -f docker-compose.full.yml -f docker-compose.java.yml \
      --profile full --profile java up --build -d

The file is local-only (gitignored), mode 0600. The admin password is supplied by
the operator (`--admin-password` or `GAOBAO_ADMIN_PASSWORD`) and only its PBKDF2
hash is written; the plaintext never reaches disk, stdout, stderr or CI logs.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import stat
import sys
from pathlib import Path

from server.admin.auth import hash_password


def _read_private_nofollow(path: Path) -> str:
    """Read a private file without following a pre-existing symlink."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f"{path} is not a regular file")
        with os.fdopen(fd, "r", encoding="utf-8") as handle:
            fd = -1  # ownership transferred to the file object
            return handle.read()
    finally:
        if fd != -1:
            os.close(fd)


def _atomic_private_write(path: Path, content: str) -> None:
    """Create ``path`` atomically with mode 0600 from creation.

    Writing the credentials file and calling ``chmod`` afterwards leaves a
    window where the file exists with default (possibly group/world-readable)
    permissions. A same-directory temp file created with ``O_EXCL``/0600 and an
    atomic ``os.replace`` closes that window and avoids following a pre-existing
    symlink at the destination.
    """
    tmp = path.with_name(f".{path.name}.tmp.{secrets.token_hex(6)}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate .env.full for the full docker profile")
    parser.add_argument("--out", default=".env.full")
    parser.add_argument(
        "--admin-password",
        default=os.getenv("GAOBAO_ADMIN_PASSWORD", ""),
        help="Admin password (or set GAOBAO_ADMIN_PASSWORD). Only its hash is written; it is never logged or stored in clear text.",
    )
    parser.add_argument("--username", default="operator")
    parser.add_argument("--role", default="operator", choices=["viewer", "operator", "admin"])
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--add-java-reader", action="store_true", help="Safely extend an existing .env.full")
    args = parser.parse_args(argv)

    out = Path(args.out)
    if args.add_java_reader:
        try:
            original = _read_private_nofollow(out)
        except FileNotFoundError:
            print(f"{out} missing; generate it first", file=sys.stderr)
            return 2
        except OSError as exc:
            print(f"refusing to read {out} (symlink or non-regular file?): {exc}", file=sys.stderr)
            return 2
        existing = {
            line.split("=", 1)[0] for line in original.splitlines() if "=" in line and not line.lstrip().startswith("#")
        }
        admin_token = secrets.token_hex(32)
        admin_tokens = {admin_token: {"actor": args.username, "role": "admin"}}
        defaults = (
            ("CATALOG_READ_PASSWORD", secrets.token_hex(24)),
            ("CATALOG_WRITE_PASSWORD", secrets.token_hex(24)),
            ("CATALOG_WRITE_USER", "gaobao_writer"),
            (
                "CATALOG_WRITE_JDBC_URL",
                "jdbc:mysql://mysql:3306/gaobao?useUnicode=true&characterEncoding=utf8&serverTimezone=UTC",
            ),
            ("CATALOG_ADMIN_TOKENS", "'" + json.dumps(admin_tokens, separators=(",", ":")) + "'"),
            ("GAOBAO_CHAT_SNAPSHOT_KEY", secrets.token_hex(32)),
        )
        additions = [f"{name}={value}" for name, value in defaults if name not in existing]
        content = original
        if additions:
            if content and not content.endswith("\n"):
                content += "\n"
            content += "\n".join(additions) + "\n"
        # Always replace atomically with 0600; never append through a symlink.
        _atomic_private_write(out, content)
        print(f"checked {out} for Catalog reader/writer, admin token and snapshot secrets (mode 0600)")
        return 0

    if out.exists() and not args.force:
        print(f"{out} already exists; use --force to overwrite", file=sys.stderr)
        return 2

    admin_password = args.admin_password.strip()
    if not admin_password:
        print(
            "provide an admin password via --admin-password or GAOBAO_ADMIN_PASSWORD "
            "(only its hash is stored; the plaintext is never written or logged)",
            file=sys.stderr,
        )
        return 2
    admin_hash = hash_password(admin_password)
    token_secret = secrets.token_hex(32)
    session_secret = secrets.token_hex(32)
    mysql_password = secrets.token_urlsafe(24)
    mysql_root = secrets.token_urlsafe(24)
    catalog_password = secrets.token_hex(24)
    catalog_write_password = secrets.token_hex(24)
    catalog_admin_tokens = {secrets.token_hex(32): {"actor": args.username, "role": "admin"}}
    users = [{"username": args.username, "password_hash": admin_hash, "role": args.role}]

    lines = [
        "# generated by scripts/setup_full_env.py — local full-profile only",
        "MYSQL_DATABASE=gaobao",
        "MYSQL_USER=gaobao",
        f"MYSQL_PASSWORD={mysql_password}",
        f"MYSQL_ROOT_PASSWORD={mysql_root}",
        f"CATALOG_READ_PASSWORD={catalog_password}",
        f"CATALOG_WRITE_PASSWORD={catalog_write_password}",
        "CATALOG_WRITE_USER=gaobao_writer",
        "CATALOG_WRITE_JDBC_URL=jdbc:mysql://mysql:3306/gaobao?useUnicode=true&characterEncoding=utf8&serverTimezone=UTC",
        f"CATALOG_ADMIN_TOKENS='{json.dumps(catalog_admin_tokens, separators=(',', ':'))}'",
        f"GAOBAO_CHAT_SNAPSHOT_KEY={secrets.token_hex(32)}",
        f"DATABASE_URL=mysql+pymysql://gaobao:{mysql_password}@mysql:3306/gaobao?charset=utf8mb4",
        "REDIS_URL=redis://redis:6379/0",
        "AUTO_MIGRATE=true",
        "AUTO_SEED_DEMO=true",
        "QUALITY_TASK_MODE=async",
        "ADMIN_RATE_LIMIT_BACKEND=redis",
        f"ADMIN_USERS_JSON='{json.dumps(users, separators=(',', ':'))}'",
        f"ADMIN_TOKEN_SECRET={token_secret}",
        f"SESSION_SECRET={session_secret}",
        "APP_ENV=development",
    ]
    # Atomic create-with-0600: never expose the KDF hash or generated secrets
    # through a default-permission file or a follow-up chmod window.
    _atomic_private_write(out, "\n".join(lines) + "\n")

    # Only the PBKDF2 hash is persisted. The plaintext password is supplied by
    # the operator and is never written to disk or stdout/stderr/CI logs.
    print(f"wrote {out} (mode 0600)")
    print(f"admin username: {args.username} (password supplied by operator; not logged)")
    print("start: python scripts/compose_standard.py up --build -d")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
