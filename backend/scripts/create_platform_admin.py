"""Create or promote a platform admin.

Usage (from backend/): .venv/Scripts/python scripts/create_platform_admin.py --email E --full-name N
Password is prompted via getpass, or read as one line from stdin with --password-stdin.
Uses OWNER_DATABASE_URL.
"""

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine, text

from app.auth.passwords import hash_password
from app.config import get_settings


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--full-name", required=True)
    ap.add_argument("--password-stdin", action="store_true")
    args = ap.parse_args()

    email = args.email.strip().lower()
    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Confirm: ") != password:
            print("Passwords do not match", file=sys.stderr)
            return 1
    if len(password) < 8:
        print("Password must be at least 8 characters", file=sys.stderr)
        return 1

    engine = create_engine(get_settings().owner_database_url)
    with engine.begin() as conn:
        existing = conn.execute(
            text("select id from users where email = :e"), {"e": email}
        ).scalar()
        if existing is None:
            conn.execute(
                text(
                    "insert into users (email, full_name, password_hash, is_platform_admin) "
                    "values (:e, :n, :h, true)"
                ),
                {"e": email, "n": args.full_name.strip(), "h": hash_password(password)},
            )
            print(f"Created platform admin {email}")
        else:
            conn.execute(
                text("update users set is_platform_admin = true, password_hash = :h where id = :i"),
                {"h": hash_password(password), "i": existing},
            )
            print(f"Promoted existing user {email} to platform admin (password updated)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
