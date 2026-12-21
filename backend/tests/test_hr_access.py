"""Per-company HR switch, HR permissions and the require_hr gate."""

import pytest
from fastapi import APIRouter, Depends
from sqlalchemy import text

from app.auth.permissions import ALL_PERMISSIONS, DEFAULT_STAFF_PERMISSIONS
from app.hr.deps import require_hr
from app.main import app
from tests.factories import add_membership, login, make_company, make_user

HR_KEYS = ["hr.view", "hr.manage", "payroll.view", "payroll.run", "payroll.approve"]


@pytest.fixture
def probe():
    r = APIRouter()

    @r.get("/api/_probe/hr")
    def hr_probe(ctx=Depends(require_hr("hr.view"))):
        return {"ok": True}

    n = len(app.router.routes)
    app.include_router(r)
    yield
    del app.router.routes[n:]


@pytest.fixture
def world(owner_engine):
    with owner_engine.begin() as c:
        co = make_company(c, "Acme")
        admin = make_user(c, "admin@acme.co.ke")
        staff = make_user(c, "staff@acme.co.ke")
        add_membership(c, co, admin, "company_admin")
        add_membership(c, co, staff, "company_staff")
    return co


def _platform(owner_engine, client):
    with owner_engine.begin() as c:
        make_user(c, "root@tenms.io", is_platform_admin=True)
    login(client, "root@tenms.io")


def _as(client, email):
    other = client.__class__(client.app)
    login(other, email)
    return other


def test_platform_admin_toggles_hr_and_audits(client, owner_engine, world):
    _platform(owner_engine, client)
    r = client.post(f"/api/platform/companies/{world}/hr", json={"enabled": True})
    assert r.status_code == 200, r.text
    assert r.json() == {"id": world, "hr_enabled": True}
    listed = next(x for x in client.get("/api/platform/companies").json() if x["id"] == world)
    assert listed["hr_enabled"] is True
    with owner_engine.begin() as c:
        rows = c.execute(text("select company_id from audit_log "
                              "where action = 'platform.hr_enabled'")).all()
    assert [x[0] for x in rows] == [world]
    assert client.post("/api/platform/companies/999999/hr",
                       json={"enabled": True}).status_code == 404


def test_non_platform_user_cannot_toggle(client, owner_engine, world):
    login(client, "admin@acme.co.ke")
    assert client.post(f"/api/platform/companies/{world}/hr",
                       json={"enabled": True}).status_code == 403


def test_me_exposes_hr_enabled(client, owner_engine, world):
    login(client, "admin@acme.co.ke")
    assert client.get("/api/auth/me").json()["companies"][0]["hr_enabled"] is False
    with owner_engine.begin() as c:
        c.execute(text("update companies set hr_enabled = true where id = :i"), {"i": world})
    assert client.get("/api/auth/me").json()["companies"][0]["hr_enabled"] is True


def test_hr_off_is_404_even_for_admin(client, world, probe):
    login(client, "admin@acme.co.ke")
    r = client.get("/api/_probe/hr")
    assert r.status_code == 404
    assert r.json() == {"detail": "hr_not_enabled"}


def test_hr_on_needs_permission(client, owner_engine, world, probe):
    with owner_engine.begin() as c:
        c.execute(text("update companies set hr_enabled = true where id = :i"), {"i": world})
    login(client, "admin@acme.co.ke")
    assert client.get("/api/_probe/hr").status_code == 200
    staff = _as(client, "staff@acme.co.ke")
    r = staff.get("/api/_probe/hr")
    assert r.status_code == 403
    assert r.json() == {"detail": "forbidden"}


def test_hr_off_checked_before_permission(client, world, probe):
    staff = _as(client, "staff@acme.co.ke")
    assert staff.get("/api/_probe/hr").status_code == 404


def test_catalogue_lists_hr_group_not_in_staff_defaults(client, world):
    login(client, "admin@acme.co.ke")
    perms = client.get("/api/roles").json()["permissions"]
    group = [p["key"] for p in perms if p["group"] == "HR & Payroll"]
    assert group == HR_KEYS
    assert all(p["label"] and p["description"] for p in perms if p["key"] in HR_KEYS)
    assert set(HR_KEYS) <= ALL_PERMISSIONS
    assert not set(HR_KEYS) & DEFAULT_STAFF_PERMISSIONS
    assert "leave.manage" not in ALL_PERMISSIONS
