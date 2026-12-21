import pytest

from tests.factories import add_membership, login, make_company, make_user

EMAIL = "jane@acme.co.ke"


@pytest.fixture
def seeded(owner_engine):
    with owner_engine.begin() as db:
        a = make_company(db, "Acme")
        u = make_user(db, EMAIL)
        add_membership(db, a, u, "company_admin")
    return {"company": a, "user": u}


def _creds(pw="password123", email=EMAIL):
    return {"email": email, "password": pw}


def test_login_sets_cookies_and_returns_me(client, seeded):
    r = client.post("/api/auth/login", json=_creds())
    assert r.status_code == 200
    for name in ("tenms_access", "tenms_refresh", "tenms_csrf"):
        assert name in client.cookies
    body = r.json()
    a = seeded["company"]
    assert body["companies"] == [
        {"id": a, "name": "Acme", "role": "company_admin", "roles": ["company_admin"],
         "status": "active", "hr_enabled": False}
    ]
    assert body["active_company_id"] == a
    assert client.get("/api/auth/me").json()["active_company_id"] == a


def test_login_email_is_case_and_space_insensitive(client, seeded):
    r = client.post("/api/auth/login", json=_creds(email="  Jane@Acme.co.ke "))
    assert r.status_code == 200


def test_wrong_password_401(client, seeded):
    r = client.post("/api/auth/login", json=_creds("nope-nope"))
    assert r.status_code == 401
    assert r.json() == {"detail": "invalid_credentials"}


def test_rate_limit_after_five_failures(client, seeded):
    for _ in range(5):
        assert client.post("/api/auth/login", json=_creds("bad-password")).status_code == 401
    r = client.post("/api/auth/login", json=_creds())
    assert r.status_code == 429
    assert r.json() == {"detail": "too_many_attempts"}


def test_refresh_rotates_and_reuse_revokes_all(client, seeded):
    login(client, EMAIL)
    old = client.cookies.get("tenms_refresh")
    r = client.post("/api/auth/refresh")
    assert r.status_code == 200
    new = client.cookies.get("tenms_refresh")
    assert new and new != old
    client.cookies.set("tenms_refresh", old, path="/api")
    assert client.post("/api/auth/refresh").status_code == 401
    client.cookies.set("tenms_refresh", new, path="/api")
    assert client.post("/api/auth/refresh").status_code == 401


def test_logout_then_me_is_401(client, seeded):
    login(client, EMAIL)
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_post_without_csrf_header_403(client, seeded):
    login(client, EMAIL)
    del client.headers["X-CSRF-Token"]
    r = client.post("/api/auth/switch-company", json={"company_id": seeded["company"]})
    assert r.status_code == 403
    assert r.json() == {"detail": "csrf_failed"}


def test_switch_company_to_non_member_403(client, seeded, owner_engine):
    with owner_engine.begin() as db:
        other = make_company(db, "Other")
    login(client, EMAIL)
    r = client.post("/api/auth/switch-company", json={"company_id": other})
    assert r.status_code == 403
    assert r.json() == {"detail": "not_a_member"}


def test_company_context_checks_status_every_request(client, seeded, owner_engine):
    from fastapi import Depends
    from sqlalchemy import text

    from app.auth.deps import CompanyContext, get_company_context, require_role
    from app.main import app

    @app.get("/api/_t/ctx")
    def ctx_route(ctx: CompanyContext = Depends(get_company_context)):  # noqa: B008
        return {"role": ctx.role}

    @app.get("/api/_t/tenant")
    def tenant_route(ctx: CompanyContext = Depends(require_role("tenant"))):  # noqa: B008
        return {}

    try:
        login(client, EMAIL)
        assert client.get("/api/_t/ctx").json() == {"role": "company_admin"}
        assert client.get("/api/_t/tenant").json() == {"detail": "forbidden"}
        with owner_engine.begin() as db:
            db.execute(text("update companies set status='suspended'"))
        r = client.get("/api/_t/ctx")
        assert (r.status_code, r.json()) == (403, {"detail": "company_suspended"})
    finally:
        app.router.routes[:] = [
            r for r in app.router.routes if not getattr(r, "path", "").startswith("/api/_t/")
        ]


@pytest.fixture
def two_companies(owner_engine, seeded):
    with owner_engine.begin() as db:
        b = make_company(db, "Beta")
        mid = add_membership(db, b, seeded["user"], "company_admin")
    return {"a": seeded["company"], "b": b, "membership_b": mid}


def test_refresh_keeps_switched_company(client, two_companies):
    login(client, EMAIL)
    assert client.get("/api/auth/me").json()["active_company_id"] == two_companies["a"]
    assert client.post(
        "/api/auth/switch-company", json={"company_id": two_companies["b"]}
    ).status_code == 200
    assert client.post("/api/auth/refresh").status_code == 200
    assert client.get("/api/auth/me").json()["active_company_id"] == two_companies["b"]


def test_refresh_falls_back_when_membership_removed(client, two_companies, owner_engine):
    from sqlalchemy import text

    login(client, EMAIL)
    client.post("/api/auth/switch-company", json={"company_id": two_companies["b"]})
    with owner_engine.begin() as db:
        db.execute(
            text("update memberships set is_active=false where id=:i"),
            {"i": two_companies["membership_b"]},
        )
    assert client.post("/api/auth/refresh").status_code == 200
    assert client.get("/api/auth/me").json()["active_company_id"] == two_companies["a"]


def test_refresh_renews_csrf_cookie_keeping_value(client, seeded):
    client.post("/api/auth/login", json=_creds())
    csrf = client.cookies["tenms_csrf"]
    r = client.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    header = next(h for h in r.headers.get_list("set-cookie") if h.startswith("tenms_csrf="))
    assert f"tenms_csrf={csrf}" in header
    assert f"Max-Age={30 * 24 * 3600}" in header
    assert client.cookies["tenms_csrf"] == csrf
