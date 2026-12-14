import pytest
from sqlalchemy import text

from app.config import get_settings
from app.emailer import ConsoleEmailSender, get_email_sender
from app.main import app
from tests.factories import add_membership, login, make_company, make_user


@pytest.fixture
def sender():
    s = ConsoleEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: s
    yield s
    app.dependency_overrides.pop(get_email_sender, None)

SIGNUP = {
    "company_name": "Acme Properties",
    "full_name": "Jane Doe",
    "email": "jane@acme.co.ke",
    "phone": "0700000000",
    "password": "password123",
}


def _company_id(owner_engine, name="Acme Properties"):
    with owner_engine.begin() as c:
        return c.execute(text("select id from companies where name = :n"), {"n": name}).scalar_one()


def _platform_admin(owner_engine, client):
    with owner_engine.begin() as c:
        make_user(c, "root@tenms.io", is_platform_admin=True)
    login(client, "root@tenms.io")


def test_signup_creates_pending_company_and_logs_in(client):
    r = client.post("/api/signup", json=SIGNUP)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["user"]["email"] == "jane@acme.co.ke"
    assert body["companies"][0]["status"] == "pending"
    assert body["companies"][0]["role"] == "company_admin"
    assert body["active_company_id"] == body["companies"][0]["id"]
    assert client.get("/api/auth/me").status_code == 200


def test_pending_company_blocks_company_endpoints(client):
    client.post("/api/signup", json=SIGNUP)
    r = client.get("/api/company")
    assert r.status_code == 403
    assert r.json() == {"detail": "company_pending"}


def test_signup_duplicate_email_409(client):
    assert client.post("/api/signup", json=SIGNUP).status_code == 201
    client.cookies.clear()
    r = client.post("/api/signup", json={**SIGNUP, "email": " JANE@acme.co.ke", "company_name": "B"})
    assert r.status_code == 409
    assert r.json() == {"detail": "email_taken"}


def test_platform_approve_then_company_usable(client, owner_engine):
    client.post("/api/signup", json=SIGNUP)
    cid = _company_id(owner_engine)
    admin = client.__class__(client.app)
    with admin:
        _platform_admin(owner_engine, admin)
        r = admin.post(f"/api/platform/companies/{cid}/approve")
        assert r.status_code == 200, r.text
    r = client.get("/api/company")
    assert r.status_code == 200
    body = r.json()
    assert (body["id"], body["name"], body["status"]) == (cid, "Acme Properties", "active")


def test_suspend_blocks_logged_in_staff_immediately(client, owner_engine):
    with owner_engine.begin() as c:
        cid = make_company(c, "Beta")
        uid = make_user(c, "staff@beta.co")
        add_membership(c, cid, uid, "company_staff")
    login(client, "staff@beta.co")
    assert client.get("/api/company").status_code == 200
    admin = client.__class__(client.app)
    with admin:
        _platform_admin(owner_engine, admin)
        assert admin.post(f"/api/platform/companies/{cid}/suspend").status_code == 200
    r = client.get("/api/company")
    assert r.status_code == 403
    assert r.json() == {"detail": "company_suspended"}


def test_non_platform_user_cannot_list_companies(client, owner_engine):
    with owner_engine.begin() as c:
        make_user(c, "x@y.co")
    login(client, "x@y.co")
    r = client.get("/api/platform/companies")
    assert r.status_code == 403
    assert r.json() == {"detail": "forbidden"}


def test_platform_list_filters_by_status(client, owner_engine):
    client.post("/api/signup", json=SIGNUP)
    with owner_engine.begin() as c:
        make_company(c, "Gamma", "active")
    admin = client.__class__(client.app)
    with admin:
        _platform_admin(owner_engine, admin)
        rows = admin.get("/api/platform/companies?status=pending").json()
        assert [r["name"] for r in rows] == ["Acme Properties"]
        assert rows[0]["admin_email"] == "jane@acme.co.ke"
        assert len(admin.get("/api/platform/companies").json()) == 2


def test_invalid_transition_409(client, owner_engine):
    with owner_engine.begin() as c:
        cid = make_company(c, "Beta", "active")
    _platform_admin(owner_engine, client)
    r = client.post(f"/api/platform/companies/{cid}/approve")
    assert r.status_code == 409
    assert r.json() == {"detail": "invalid_status"}


def test_platform_actions_audited(client, owner_engine):
    with owner_engine.begin() as c:
        cid = make_company(c, "Beta", "pending")
    _platform_admin(owner_engine, client)
    assert client.post(f"/api/platform/companies/{cid}/approve").status_code == 200
    with owner_engine.begin() as c:
        rows = c.execute(
            text("select company_id from audit_log where action = 'platform.company.approve'")
        ).all()
    assert [r[0] for r in rows] == [cid]


def test_platform_dashboard_counts_every_company(client, owner_engine):
    with owner_engine.begin() as c:
        pending_id = make_company(c, "Waiting Ltd", "pending")
        active = make_company(c, "Live Ltd", "active")
        prop = c.execute(text("insert into properties (company_id, name) values (:c, 'Block A') returning id"), {"c": active}).scalar()
        for label in ("1", "2"):
            c.execute(text("insert into units (company_id, property_id, label, unit_type, default_rent) "
                           "values (:c, :p, :l, 'studio', 1000)"), {"c": active, "p": prop, "l": label})
    _platform_admin(owner_engine, client)
    r = client.get("/api/platform/dashboard")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["companies"]["pending"] >= 1 and d["companies"]["active"] >= 1
    assert d["companies"]["total"] == d["companies"]["pending"] + d["companies"]["active"] + d["companies"]["suspended"]
    assert len(d["signups_by_month"]) == 12 and d["signups_by_month"][-1]["signups"] >= 2
    live = next(x for x in d["by_company"] if x["id"] == active)
    assert (live["properties"], live["units"], live["occupied"]) == (1, 2, 0)
    assert live["collected_this_month"] == "0.00"
    assert pending_id in [x["id"] for x in d["pending"]]
    assert d["totals"]["units"] >= 2


def test_platform_dashboard_is_platform_admin_only(client, owner_engine):
    client.post("/api/signup", json=SIGNUP)  # signed in as a company admin, not platform
    assert client.get("/api/platform/dashboard").status_code in (401, 403)

def test_approval_emails_the_company_admins(client, owner_engine, sender):
    client.post("/api/signup", json=SIGNUP)
    cid = _company_id(owner_engine)
    client.cookies.clear()
    _platform_admin(owner_engine, client)
    assert client.post(f"/api/platform/companies/{cid}/approve").status_code == 200
    [mail] = sender.sent
    assert mail.to == "jane@acme.co.ke"
    assert mail.subject == "Acme Properties is approved on TenMS"
    assert "Acme Properties" in mail.body and "approved" in mail.body
    assert f"{get_settings().frontend_base_url}/login" in mail.body

    # only approval sends it: suspending and reactivating do not, nor does a refused approval
    assert client.post(f"/api/platform/companies/{cid}/approve").status_code == 409
    assert client.post(f"/api/platform/companies/{cid}/suspend").status_code == 200
    assert client.post(f"/api/platform/companies/{cid}/reactivate").status_code == 200
    assert len(sender.sent) == 1
