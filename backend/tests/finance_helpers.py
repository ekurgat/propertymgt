"""Shared world-building helpers for the financial report tests (fixtures: tests/conftest.py)."""

from datetime import date

from sqlalchemy import text

CLOCK = {"today": date(2026, 11, 5)}
NOV = "date_from=2026-11-01&date_to=2026-11-30"
DEC = "date_from=2026-12-01&date_to=2026-12-31"


def set_hr(owner_engine, company, on):
    with owner_engine.begin() as c:
        c.execute(text("update companies set hr_enabled = :v where id = :c"),
                  {"v": on, "c": company})


def make_property(admin, name="Elim Springs", units=("508",)):
    pid = admin.post("/api/properties", json={"name": name}).json()["id"]
    uids = [admin.post(f"/api/properties/{pid}/units", json={
        "label": label, "unit_type": "studio", "default_rent": "20000"}).json()["id"]
        for label in units]
    return pid, uids


def enrol(admin, unit_id, **kw):
    body = {"full_name": "Stephen Kosgey", "email": "steve@x.com", "phone": "0722685065",
            "unit_id": unit_id, "start_date": "2026-11-01", "deposit_amount": "20000", **kw}
    r = admin.post("/api/tenants/enrol", json=body)
    assert r.status_code == 201, r.text
    return r.json()


STAFF_HIDDEN = "Staff costs are not shown for a single property without payroll access."


def staff_with(admin, client, world, permissions, name="Custom"):
    """staff@acme.co.ke, logged in, holding exactly `permissions` through a new role."""
    from tests.hr_helpers import as_user

    r = admin.post("/api/roles", json={"name": name})
    role_id = next(x["id"] for x in r.json()["roles"] if x["name"] == name)
    assert admin.put("/api/roles/permissions", json={"roles": [
        {"id": role_id, "permissions": list(permissions)}]}).status_code == 200
    assert admin.put(f"/api/staff/{world['staff_m']}/role", json={"role_id": role_id}
                     ).status_code == 204
    return as_user(client, "staff@acme.co.ke")


def by_code(lines):
    return {x["code"]: x["amount"] for x in lines}
