"""Idempotently create TenMS roles and databases.

Usage: python scripts/bootstrap_db.py --superuser-url postgresql://postgres:PW@localhost:5433/postgres

Role passwords come from TENMS_OWNER_PASSWORD / TENMS_APP_PASSWORD / TENMS_PLATFORM_PASSWORD;
missing ones are generated, printed once, and (if backend/.env does not exist) written to it.
"""

import argparse
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit

import psycopg
from psycopg import sql

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROLES = {
    # role: (env var, extra attributes)
    "tenms_owner": ("TENMS_OWNER_PASSWORD", "LOGIN"),
    "tenms_app": ("TENMS_APP_PASSWORD", "LOGIN NOBYPASSRLS"),
    "tenms_platform": ("TENMS_PLATFORM_PASSWORD", "LOGIN BYPASSRLS"),
}
DATABASES = ["tenms", "tenms_test"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--superuser-url", required=True)
    args = ap.parse_args()

    parts = urlsplit(args.superuser_url)
    host, port = parts.hostname or "localhost", parts.port or 5432
    passwords: dict[str, str] = {}
    generated: set[str] = set()

    with psycopg.connect(args.superuser_url, autocommit=True) as conn:
        for role, (var, attrs) in ROLES.items():
            exists = conn.execute("select 1 from pg_roles where rolname = %s", (role,)).fetchone()
            if exists:
                print(f"role {role}: already exists")
                passwords[role] = os.environ.get(var, "")
                continue
            pw = os.environ.get(var)
            if not pw:
                pw = secrets.token_urlsafe(24)
                generated.add(role)
            passwords[role] = pw
            conn.execute(
                sql.SQL("CREATE ROLE {} {} PASSWORD {}").format(
                    sql.Identifier(role), sql.SQL(attrs), sql.Literal(pw)
                )
            )
            print(f"role {role}: created")

        for db in DATABASES:
            exists = conn.execute("select 1 from pg_database where datname = %s", (db,)).fetchone()
            if exists:
                print(f"database {db}: already exists")
            else:
                conn.execute(
                    sql.SQL("CREATE DATABASE {} OWNER {}").format(
                        sql.Identifier(db), sql.Identifier("tenms_owner")
                    )
                )
                print(f"database {db}: created")
            for role in ("tenms_app", "tenms_platform"):
                conn.execute(
                    sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                        sql.Identifier(db), sql.Identifier(role)
                    )
                )

    if generated:
        print("Generated passwords (shown once):")
        for role in sorted(generated):
            print(f"  {ROLES[role][0]}={passwords[role]}")

    env_path = BACKEND_DIR / ".env"
    if env_path.exists():
        print(f"{env_path} already exists; not overwritten")
    elif all(passwords.values()):
        def url(role: str, db: str) -> str:
            return f"postgresql+psycopg://{role}:{quote(passwords[role], safe='')}@{host}:{port}/{db}"

        lines = ["ENV=dev"]
        for prefix, db in (("", "tenms"), ("TEST_", "tenms_test")):
            lines += [
                f"{prefix}DATABASE_URL={url('tenms_app', db)}",
                f"{prefix}OWNER_DATABASE_URL={url('tenms_owner', db)}",
                f"{prefix}PLATFORM_DATABASE_URL={url('tenms_platform', db)}",
            ]
        lines += [
            f"JWT_SECRET={secrets.token_urlsafe(48)}",
            "FRONTEND_BASE_URL=http://localhost:5173",
            "EMAIL_BACKEND=console",
        ]
        env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"wrote {env_path}")
    else:
        print("roles existed without known passwords; create backend/.env manually", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
