from sqlalchemy import text

from app.auth.passwords import hash_password


def make_company(owner_db, name: str, status: str = "active") -> int:
    return owner_db.execute(
        text("insert into companies (name, status) values (:n, :s) returning id"),
        {"n": name, "s": status},
    ).scalar_one()


def make_user(owner_db, email: str, password: str = "password123", **kw) -> int:
    return owner_db.execute(
        text(
            "insert into users (email, full_name, password_hash, is_platform_admin, is_active) "
            "values (:e, :n, :h, :a, :i) returning id"
        ),
        {
            "e": email.strip().lower(),
            "n": kw.get("full_name", "Test User"),
            "h": hash_password(password),
            "a": kw.get("is_platform_admin", False),
            "i": kw.get("is_active", True),
        },
    ).scalar_one()


def add_membership(owner_db, company_id: int, user_id: int, role: str) -> int:
    return owner_db.execute(
        text(
            "insert into memberships (company_id, user_id, role) values (:c, :u, :r) returning id"
        ),
        {"c": company_id, "u": user_id, "r": role},
    ).scalar_one()


def login(client, email: str, password: str = "password123") -> None:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    client.headers["X-CSRF-Token"] = client.cookies.get("tenms_csrf")
