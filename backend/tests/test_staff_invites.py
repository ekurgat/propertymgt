from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.emailer import ConsoleEmailSender, get_email_sender
from app.main import app
from tests.factories import add_membership, login, make_company, make_user


@pytest.fixture
def sender():
    s = ConsoleEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: s
    yield s
    app.dependency_overrides.pop(get_email_sender, None)


def _admin_setup(owner_engine, client):
    with owner_engine.begin() as c:
        a = make_company(c, "Acme")
        admin = make_user(c, "admin@acme.co.ke")
        add_membership(c, a, admin, "company_admin")
    login(client, "admin@acme.co.ke")
    return a, admin


def _invite(client, email="tom@acme.co.ke", role="company_staff"):
    return client.post(
        "/api/staff/invitations", json={"email": email, "full_name": "Tom", "role": role}
    )


def _token(sender) -> str:
    body = sender.sent[-1].body
    return body.split("/invite/")[1].split()[0].strip()


def _invited(owner_engine, client, sender, **kw):
    a, admin = _admin_setup(owner_engine, client)
    assert _invite(client, **kw).status_code == 201
    anon = client.__class__(client.app)
    return a, admin, _token(sender), anon


def test_admin_invites_staff_and_email_sent(client, owner_engine, sender):
    _admin_setup(owner_engine, client)
    r = _invite(client, " Tom@Acme.co.ke")
    assert r.status_code == 201, r.text
    assert "invitation_id" in r.json()
    assert sender.sent[-1].to == "tom@acme.co.ke"
    assert "/invite/" in sender.sent[-1].body
    members = client.get("/api/staff").json()
    assert members["invitations"][0]["email"] == "tom@acme.co.ke"
    assert members["members"][0]["role"] == "company_admin"


def test_staff_role_cannot_invite(client, owner_engine, sender):
    with owner_engine.begin() as c:
        a = make_company(c, "Acme")
        u = make_user(c, "s@acme.co.ke")
        add_membership(c, a, u, "company_staff")
    login(client, "s@acme.co.ke")
    r = _invite(client)
    assert r.status_code == 403
    assert r.json() == {"detail": "forbidden"}
    assert client.get("/api/staff").status_code == 200


def test_invite_existing_active_member_409(client, owner_engine, sender):
    _a, _ = _admin_setup(owner_engine, client)
    r = _invite(client, "admin@acme.co.ke")
    assert r.status_code == 409
    assert r.json() == {"detail": "already_member"}


def test_accept_new_account(client, owner_engine, sender):
    a, _, token, anon = _invited(owner_engine, client, sender)
    with anon:
        info = anon.get(f"/api/invitations/{token}")
        assert info.status_code == 200
        assert info.json() == {
            "company_name": "Acme", "email": "tom@acme.co.ke", "full_name": "Tom",
            "role": "company_staff", "account_exists": False,
        }
        r = anon.post(f"/api/invitations/{token}/accept", json={"password": "newpass123"})
        assert r.status_code == 200, r.text
        assert r.json()["active_company_id"] == a
        assert r.json()["companies"][0]["role"] == "company_staff"
        assert anon.get("/api/auth/me").status_code == 200
    fresh = client.__class__(client.app)
    with fresh:
        login(fresh, "tom@acme.co.ke", "newpass123")


def test_accept_existing_account_requires_its_password_and_keeps_it(client, owner_engine, sender):
    with owner_engine.begin() as c:
        b = make_company(c, "Beta")
        tom = make_user(c, "tom@acme.co.ke", "oldpass123", full_name="Old Tom")
        add_membership(c, b, tom, "company_staff")
        old_hash = c.execute(text("select password_hash from users where id=:i"),
                             {"i": tom}).scalar_one()
    a, _, token, anon = _invited(owner_engine, client, sender)
    with anon:
        assert anon.get(f"/api/invitations/{token}").json()["account_exists"] is True
        r = anon.post(f"/api/invitations/{token}/accept", json={"password": "wrongpass1"})
        assert r.status_code == 401
        assert r.json() == {"detail": "invalid_credentials"}
        r = anon.post(f"/api/invitations/{token}/accept", json={"password": "oldpass123"})
        assert r.status_code == 200, r.text
        assert r.json()["active_company_id"] == a
        anon.headers["X-CSRF-Token"] = anon.cookies.get("tenms_csrf")
        assert anon.post("/api/auth/switch-company", json={"company_id": b}).status_code == 200
        assert anon.post("/api/auth/switch-company", json={"company_id": a}).status_code == 200
    with owner_engine.connect() as c:
        row = c.execute(text("select password_hash, full_name from users where id=:i"),
                        {"i": tom}).one()
    assert row[0] == old_hash
    assert row[1] == "Old Tom"


def test_accept_reactivates_inactive_membership(client, owner_engine, sender):
    with owner_engine.begin() as c:
        a = make_company(c, "Acme")
        admin = make_user(c, "admin@acme.co.ke")
        add_membership(c, a, admin, "company_admin")
        tom = make_user(c, "tom@acme.co.ke", "oldpass123")
        mid = add_membership(c, a, tom, "company_staff")
        c.execute(text("update memberships set is_active=false where id=:i"), {"i": mid})
    login(client, "admin@acme.co.ke")
    assert _invite(client).status_code == 201
    anon = client.__class__(client.app)
    with anon:
        r = anon.post(f"/api/invitations/{_token(sender)}/accept", json={"password": "oldpass123"})
        assert r.status_code == 200, r.text
    with owner_engine.connect() as c:
        rows = c.execute(text("select id, is_active from memberships where user_id=:u"),
                         {"u": tom}).all()
    assert rows == [(mid, True)]


def test_invite_token_cannot_be_reused(client, owner_engine, sender):
    _, _, token, anon = _invited(owner_engine, client, sender)
    with anon:
        assert anon.post(f"/api/invitations/{token}/accept",
                         json={"password": "newpass123"}).status_code == 200
        r = anon.post(f"/api/invitations/{token}/accept", json={"password": "newpass123"})
        assert r.status_code == 410
        assert r.json() == {"detail": "invitation_used"}
        assert anon.get(f"/api/invitations/{token}").json() == {"detail": "invitation_used"}


def test_expired_invite_410(client, owner_engine, sender):
    _, _, token, anon = _invited(owner_engine, client, sender)
    with owner_engine.begin() as c:
        c.execute(text("update invitations set expires_at=:t"),
                  {"t": datetime.now(UTC) - timedelta(days=1)})
    with anon:
        r = anon.post(f"/api/invitations/{token}/accept", json={"password": "newpass123"})
        assert r.status_code == 410
        assert r.json() == {"detail": "invitation_expired"}


def test_unknown_invite_404(client):
    r = client.get("/api/invitations/nope")
    assert r.status_code == 404
    assert r.json() == {"detail": "invitation_not_found"}


def test_cannot_deactivate_last_admin(client, owner_engine, sender):
    _a, _admin = _admin_setup(owner_engine, client)
    mid = client.get("/api/staff").json()["members"][0]["membership_id"]
    r = client.post(f"/api/staff/{mid}/deactivate")
    assert r.status_code == 409
    assert r.json() == {"detail": "last_admin"}


def test_deactivate_staff_ok(client, owner_engine, sender):
    a, _ = _admin_setup(owner_engine, client)
    with owner_engine.begin() as c:
        s = make_user(c, "s@acme.co.ke")
        mid = add_membership(c, a, s, "company_staff")
    assert client.post(f"/api/staff/{mid}/deactivate").status_code == 204
    with owner_engine.connect() as c:
        assert c.execute(text("select is_active from memberships where id=:i"),
                         {"i": mid}).scalar_one() is False


def test_cannot_deactivate_other_companys_membership(client, owner_engine, sender):
    with owner_engine.begin() as c:
        a = make_company(c, "Acme")
        b = make_company(c, "Beta")
        u = make_user(c, "admin@acme.co.ke")
        add_membership(c, a, u, "company_admin")
        mb = add_membership(c, b, u, "company_staff")
    login(client, "admin@acme.co.ke")
    r = client.post(f"/api/staff/{mb}/deactivate")
    assert r.status_code == 404
    with owner_engine.connect() as c:
        assert c.execute(text("select is_active from memberships where id=:i"),
                         {"i": mb}).scalar_one() is True


def test_password_reset_flow(client, owner_engine, sender):
    with owner_engine.begin() as c:
        u = make_user(c, "tom@acme.co.ke", "oldpass123")
        c_id = make_company(c, "Acme")
        add_membership(c, c_id, u, "company_staff")
    anon = client.__class__(client.app)
    with anon:
        login(anon, "tom@acme.co.ke", "oldpass123")  # creates a refresh token
        r = client.post("/api/auth/password-reset/request", json={"email": " Tom@Acme.co.ke"})
        assert r.status_code == 204
        assert sender.sent[-1].to == "tom@acme.co.ke"
        token = sender.sent[-1].body.split("/reset-password/")[1].split()[0].strip()
        r = client.post("/api/auth/password-reset/confirm",
                        json={"token": token, "new_password": "brandnew123"})
        assert r.status_code == 204, r.text
        assert anon.post("/api/auth/refresh").status_code == 401  # sessions revoked
    bad = client.post("/api/auth/login", json={"email": "tom@acme.co.ke", "password": "oldpass123"})
    assert bad.status_code == 401
    login(client, "tom@acme.co.ke", "brandnew123")
    r = client.post("/api/auth/password-reset/confirm",
                    json={"token": token, "new_password": "another1234"})
    assert r.status_code == 400
    assert r.json() == {"detail": "invalid_token"}


def test_password_reset_unknown_email_still_204_and_no_email(client, sender):
    r = client.post("/api/auth/password-reset/request", json={"email": "ghost@x.co"})
    assert r.status_code == 204
    assert sender.sent == []


def test_password_reset_short_password_rejected(client, sender):
    r = client.post("/api/auth/password-reset/confirm",
                    json={"token": "x", "new_password": "short"})
    assert r.status_code == 422


def test_concurrent_admin_deactivations_keep_one_admin(client, owner_engine, sender):
    import threading

    with owner_engine.begin() as c:
        a = make_company(c, "Acme")
        x = make_user(c, "x@acme.co.ke")
        y = make_user(c, "y@acme.co.ke")
        mx = add_membership(c, a, x, "company_admin")
        my = add_membership(c, a, y, "company_admin")
    clients = []
    for email in ("x@acme.co.ke", "y@acme.co.ke"):
        cl = client.__class__(client.app)
        cl.__enter__()
        login(cl, email)
        clients.append(cl)
    barrier = threading.Barrier(2)
    results = [None, None]

    def go(i, mid):
        barrier.wait()
        results[i] = clients[i].post(f"/api/staff/{mid}/deactivate")

    threads = [threading.Thread(target=go, args=(0, mx)), threading.Thread(target=go, args=(1, my))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for cl in clients:
        cl.__exit__(None, None, None)
    codes = sorted(r.status_code for r in results)
    assert codes == [204, 409]
    loser = next(r for r in results if r.status_code == 409)
    assert loser.json() == {"detail": "last_admin"}
    with owner_engine.connect() as c:
        assert c.execute(text("select count(*) from memberships where role='company_admin' "
                              "and is_active")).scalar_one() == 1


def test_password_reset_email_is_sent_after_commit(client, owner_engine):
    """The link is only mailed once its token row is committed (a rolled-back request sends
    nothing)."""
    with owner_engine.begin() as c:
        make_user(c, "tom@acme.co.ke")
    seen = []

    class CheckingSender(ConsoleEmailSender):
        def send(self, to, subject, body):
            with owner_engine.connect() as c:  # another connection: committed rows only
                seen.append(c.execute(text("select count(*) from password_reset_tokens"))
                            .scalar())
            super().send(to, subject, body)

    s = CheckingSender()
    app.dependency_overrides[get_email_sender] = lambda: s
    try:
        r = client.post("/api/auth/password-reset/request", json={"email": "tom@acme.co.ke"})
    finally:
        app.dependency_overrides.pop(get_email_sender, None)
    assert r.status_code == 204
    assert seen == [1]
