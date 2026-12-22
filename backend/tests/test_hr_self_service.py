"""Linking an employee to a login, and a linked user's own payslips."""

import pytest
from sqlalchemy import text

from tests.factories import add_membership, login, make_user
from tests.hr_helpers import as_user, hr_world
from tests.test_payroll_runs import _emp, _run


@pytest.fixture
def world(owner_engine):
    w = hr_world(owner_engine)
    with owner_engine.begin() as c:
        w["staff_user"] = c.execute(text("select id from users where email = 'staff@acme.co.ke'")).scalar_one()
        w["tenant_user"] = make_user(c, "tenant@acme.co.ke")
        add_membership(c, w["company"], w["tenant_user"], "tenant")
    return w


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


def _link(c, emp, user):
    return c.put(f"/api/hr/employees/{emp}/user", json={"user_id": user})


def _audit(owner_engine, action):
    with owner_engine.begin() as c:
        return c.execute(text("select count(*) from audit_log where action = :a"), {"a": action}).scalar_one()


def test_link_and_unlink(admin, world, owner_engine):
    e = _emp(admin, full_name="Sam Staff")
    users = admin.get("/api/hr/users").json()
    assert {u["email"] for u in users} == {"admin@acme.co.ke", "staff@acme.co.ke"}  # no tenants
    r = _link(admin, e, world["staff_user"])
    assert r.status_code == 200, r.text
    assert r.json()["user_id"] == world["staff_user"]
    assert admin.get(f"/api/hr/employees/{e}").json()["user_id"] == world["staff_user"]
    staff_row = next(u for u in admin.get("/api/hr/users").json() if u["email"] == "staff@acme.co.ke")
    assert staff_row["employee_id"] == e
    assert _audit(owner_engine, "hr.employee.user_linked") == 1
    assert _link(admin, e, None).json()["user_id"] is None
    assert _audit(owner_engine, "hr.employee.user_unlinked") == 1


def test_link_refusals(admin, world):
    a = _emp(admin, full_name="A")
    b = _emp(admin, full_name="B")
    r = _link(admin, a, world["tenant_user"])
    assert r.status_code == 404 and r.json()["detail"] == "user_not_member"
    assert _link(admin, a, 999999).json()["detail"] == "user_not_member"
    assert _link(admin, a, world["staff_user"]).status_code == 200
    r = _link(admin, b, world["staff_user"])
    assert r.status_code == 409 and r.json()["detail"] == "user_already_linked"
    assert _link(admin, a, world["staff_user"]).status_code == 200  # same link again is fine


def test_linking_needs_hr_manage(client, admin, world):
    e = _emp(admin)
    staff = as_user(client, "staff@acme.co.ke")  # default Staff role holds no HR permission
    assert _link(staff, e, world["staff_user"]).status_code == 403


def test_linked_staff_sees_only_own_approved_payslips(client, admin, world):
    mine = _emp(admin, full_name="Sam Staff")
    other = _emp(admin, amount="50000", full_name="Olive Other")
    _link(admin, mine, world["staff_user"])
    staff = as_user(client, "staff@acme.co.ke")
    assert staff.get("/api/my/employee").json()["full_name"] == "Sam Staff"
    draft = _run(admin).json()
    assert staff.get("/api/my/payslips").json() == []  # drafts are not shown
    detail = admin.get(f"/api/payroll/runs/{draft['id']}").json()
    my_line = next(l["id"] for l in detail["lines"] if l["employee_id"] == mine)
    other_line = next(l["id"] for l in detail["lines"] if l["employee_id"] == other)
    assert staff.get(f"/api/my/payslips/{my_line}").status_code == 404
    assert admin.post(f"/api/payroll/runs/{draft['id']}/approve").status_code == 200
    rows = staff.get("/api/my/payslips").json()
    assert len(rows) == 1 and rows[0]["line_id"] == my_line
    assert rows[0]["year"] == 2026 and rows[0]["month"] == 11 and rows[0]["net"]
    pdf = staff.get(f"/api/my/payslips/{my_line}")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    r = staff.get(f"/api/my/payslips/{other_line}")
    assert r.status_code == 404 and r.json()["detail"] == "line_not_found"
    assert staff.get(f"/api/payroll/lines/{other_line}/payslip").status_code == 403  # no payroll.view


def test_unlinked_and_tenant_see_nothing(client, admin, world):
    e = _emp(admin)
    _link(admin, e, world["staff_user"])
    run = _run(admin).json()
    admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert admin.get("/api/my/employee").json() is None
    assert admin.get("/api/my/payslips").json() == []
    tenant = as_user(client, "tenant@acme.co.ke")
    assert tenant.get("/api/my/payslips").json() == []


def test_my_payslips_404_when_hr_off(client, admin, world, owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("update companies set hr_enabled = false"))
    r = admin.get("/api/my/payslips")
    assert r.status_code == 404 and r.json()["detail"] == "hr_not_enabled"
