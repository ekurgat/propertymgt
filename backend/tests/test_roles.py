"""Staff roles and permissions (app.roles, app.auth.permissions)."""

import pytest
from sqlalchemy import text

from app.auth.permissions import ALL_PERMISSIONS, DEFAULT_STAFF_PERMISSIONS
from app.emailer import ConsoleEmailSender, get_email_sender
from app.main import app
from tests.factories import add_membership, login, make_company, make_user


@pytest.fixture
def sender():
    s = ConsoleEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: s
    yield s
    app.dependency_overrides.pop(get_email_sender, None)


@pytest.fixture
def world(owner_engine):
    with owner_engine.begin() as c:
        co = make_company(c, "Acme")
        admin = make_user(c, "admin@acme.co.ke")
        staff = make_user(c, "staff@acme.co.ke")
        add_membership(c, co, admin, "company_admin")
        staff_m = add_membership(c, co, staff, "company_staff")
    return {"company": co, "staff_m": staff_m}


def _as(client, email):
    other = client.__class__(client.app)
    login(other, email)
    return other


def _roles(client) -> dict[str, dict]:
    r = client.get("/api/roles")
    assert r.status_code == 200, r.text
    return {role["name"]: role for role in r.json()["roles"]}


def _new_role(client, name, permissions=(), **kw) -> int:
    r = client.post("/api/roles", json={"name": name, **kw})
    assert r.status_code == 201, r.text
    role_id = next(x["id"] for x in r.json()["roles"] if x["name"] == " ".join(name.split()))
    if permissions:
        r = client.put("/api/roles/permissions",
                       json={"roles": [{"id": role_id, "permissions": list(permissions)}]})
        assert r.status_code == 200, r.text
    return role_id


def _assign(client, membership_id, role_id):
    return client.put(f"/api/staff/{membership_id}/role", json={"role_id": role_id})


def test_admin_holds_everything_and_staff_the_defaults(client, world):
    login(client, "admin@acme.co.ke")
    assert set(client.get("/api/roles/mine").json()["permissions"]) == ALL_PERMISSIONS
    staff = _as(client, "staff@acme.co.ke")
    # no default role row yet: the built-in defaults apply
    assert set(staff.get("/api/roles/mine").json()["permissions"]) == DEFAULT_STAFF_PERMISSIONS
    assert staff.get("/api/payments").status_code == 200
    assert staff.get("/api/company/mpesa").status_code == 403
    assert staff.get("/api/roles").status_code == 403


def test_listing_creates_the_default_role_once(client, world, owner_engine):
    login(client, "admin@acme.co.ke")
    for _ in range(2):
        roles = _roles(client)
    assert list(roles) == ["Staff"]
    assert roles["Staff"]["is_default"] and roles["Staff"]["members"] == 1
    assert set(roles["Staff"]["permissions"]) == DEFAULT_STAFF_PERMISSIONS
    body = client.get("/api/roles").json()
    assert {p["key"] for p in body["permissions"]} == ALL_PERMISSIONS


def test_changing_the_default_role_changes_what_unassigned_staff_can_do(client, world):
    login(client, "admin@acme.co.ke")
    staff_role = _roles(client)["Staff"]
    keep = [p for p in staff_role["permissions"] if p != "payments.view"]
    r = client.put("/api/roles/permissions",
                   json={"roles": [{"id": staff_role["id"], "permissions": keep}]})
    assert r.status_code == 200, r.text
    staff = _as(client, "staff@acme.co.ke")
    assert staff.get("/api/payments").status_code == 403
    assert staff.get("/api/properties").status_code == 200


def test_custom_role_limits_staff_to_its_permissions(client, world):
    login(client, "admin@acme.co.ke")
    caretaker = _new_role(client, "Caretaker", ["maintenance.view", "maintenance.manage",
                                                "readings.view"])
    assert _assign(client, world["staff_m"], caretaker).status_code == 204
    assert _roles(client)["Caretaker"]["members"] == 1
    members = {m["email"]: m for m in client.get("/api/staff").json()["members"]}
    assert members["staff@acme.co.ke"]["role_name"] == "Caretaker"

    staff = _as(client, "staff@acme.co.ke")
    assert staff.get("/api/roles/mine").json()["permissions"] == [
        "readings.view", "maintenance.view", "maintenance.manage"]
    assert staff.get("/api/maintenance").status_code == 200
    assert staff.get("/api/properties").status_code == 200  # lookups stay open
    for path in ("/api/tenants", "/api/payments", "/api/invoices", "/api/dashboard",
                 "/api/reports/arrears"):
        assert staff.get(path).status_code == 403, path
    r = staff.post("/api/properties", json={"name": "Nope"})
    assert (r.status_code, r.json()) == (403, {"detail": "forbidden"})
    assert staff.get("/api/search?q=acme").json() == {"results": []}

    # back to the default role
    assert _assign(client, world["staff_m"], None).status_code == 204
    assert staff.get("/api/tenants").status_code == 200


def test_tenant_picker_is_open_to_those_who_record_payments(client, world):
    login(client, "admin@acme.co.ke")
    cashier = _new_role(client, "Cashier", ["payments.view", "payments.record"])
    _assign(client, world["staff_m"], cashier)
    staff = _as(client, "staff@acme.co.ke")
    assert staff.get("/api/tenants").status_code == 200
    assert staff.get("/api/tenants/1").status_code == 403


def test_role_names_are_unique_and_trimmed(client, world):
    login(client, "admin@acme.co.ke")
    _new_role(client, "  Front   Desk ")
    assert "Front Desk" in _roles(client)
    r = client.post("/api/roles", json={"name": "front desk"})
    assert (r.status_code, r.json()["detail"]) == (409, "role_name_taken")
    assert client.post("/api/roles", json={"name": "  "}).status_code == 422


def test_copy_rename_and_delete(client, world):
    login(client, "admin@acme.co.ke")
    staff_role = _roles(client)["Staff"]
    copy = _new_role(client, "Senior", copy_from_id=staff_role["id"])
    assert _roles(client)["Senior"]["permissions"] == staff_role["permissions"]
    assert client.patch(f"/api/roles/{copy}", json={"name": "Lead"}).status_code == 200
    assert "Lead" in _roles(client)

    r = client.delete(f"/api/roles/{staff_role['id']}")
    assert (r.status_code, r.json()["detail"]) == (409, "role_is_default")
    _assign(client, world["staff_m"], copy)
    r = client.delete(f"/api/roles/{copy}")
    assert (r.status_code, r.json()["detail"]) == (409, "role_in_use")
    _assign(client, world["staff_m"], None)
    assert client.delete(f"/api/roles/{copy}").status_code == 204
    assert "Lead" not in _roles(client)


def test_unknown_permission_is_rejected(client, world):
    login(client, "admin@acme.co.ke")
    role = _new_role(client, "Clerk")
    r = client.put("/api/roles/permissions",
                   json={"roles": [{"id": role, "permissions": ["payments.fly"]}]})
    assert r.status_code == 422


def test_role_manager_cannot_hand_out_what_they_lack(client, world):
    login(client, "admin@acme.co.ke")
    manager = _new_role(client, "Manager", ["settings.roles", "settings.staff",
                                            "payments.view"])
    clerk = _new_role(client, "Clerk", ["payments.view"])
    _assign(client, world["staff_m"], manager)
    staff = _as(client, "staff@acme.co.ke")

    def save(role_id, permissions):
        return staff.put("/api/roles/permissions",
                         json={"roles": [{"id": role_id, "permissions": permissions}]})

    r = save(manager, ["settings.roles", "settings.staff", "payments.view", "settings.mpesa"])
    assert (r.status_code, r.json()["detail"]) == (403, "cannot_grant")
    assert save(clerk, []).status_code == 200  # may take away what they hold
    assert save(clerk, ["payments.view"]).status_code == 200
    # the default role holds things the manager lacks: cannot copy it or assign it
    default = _roles(client)["Staff"]["id"]
    r = staff.post("/api/roles", json={"name": "Copy", "copy_from_id": default})
    assert (r.status_code, r.json()["detail"]) == (403, "cannot_grant")
    r = staff.post("/api/staff/invitations",
                   json={"email": "x@acme.co.ke", "full_name": "X", "role": "company_admin"})
    assert (r.status_code, r.json()["detail"]) == (403, "cannot_grant")
    r = staff.post("/api/staff/invitations",
                   json={"email": "x@acme.co.ke", "full_name": "X", "role": "company_staff"})
    assert (r.status_code, r.json()["detail"]) == (403, "cannot_grant")


def test_invitation_carries_the_staff_role(client, world, sender, owner_engine):
    login(client, "admin@acme.co.ke")
    clerk = _new_role(client, "Clerk", ["payments.view"])
    r = client.post("/api/staff/invitations", json={
        "email": "new@acme.co.ke", "full_name": "New", "role": "company_staff",
        "role_id": clerk})
    assert r.status_code == 201, r.text
    r = client.delete(f"/api/roles/{clerk}")
    assert (r.status_code, r.json()["detail"]) == (409, "role_in_use")
    token = sender.sent[-1].body.split("/invite/")[1].split()[0].strip()
    anon = client.__class__(client.app)
    r = anon.post(f"/api/invitations/{token}/accept", json={"password": "password123"})
    assert r.status_code == 200, r.text
    anon.headers["X-CSRF-Token"] = anon.cookies.get("tenms_csrf")
    assert anon.get("/api/roles/mine").json()["permissions"] == ["payments.view"]
    with owner_engine.connect() as c:
        assert c.execute(text("select count(*) from memberships where role_id = :r"),
                         {"r": clerk}).scalar() == 1

    r = client.post("/api/staff/invitations", json={
        "email": "boss@acme.co.ke", "full_name": "Boss", "role": "company_admin",
        "role_id": clerk})
    assert (r.status_code, r.json()["detail"]) == (422, "role_not_allowed")


def test_only_staff_memberships_take_a_role(client, world, owner_engine):
    login(client, "admin@acme.co.ke")
    clerk = _new_role(client, "Clerk")
    with owner_engine.connect() as c:
        admin_m = c.execute(text(
            "select id from memberships where role = 'company_admin'")).scalar_one()
    r = _assign(client, admin_m, clerk)
    assert (r.status_code, r.json()["detail"]) == (409, "not_staff")
    assert _assign(client, world["staff_m"], 999999).status_code == 404


def test_admin_adds_a_user_with_a_starting_password(client, world):
    login(client, "admin@acme.co.ke")
    clerk = _new_role(client, "Clerk", ["payments.view"])
    r = client.post("/api/staff", json={
        "email": " New@Acme.co.ke ", "full_name": "New Person", "role": "company_staff",
        "role_id": clerk, "password": "starting-pass"})
    assert r.status_code == 201, r.text
    members = {m["email"]: m for m in client.get("/api/staff").json()["members"]}
    assert members["new@acme.co.ke"]["role_name"] == "Clerk"
    assert members["new@acme.co.ke"]["is_active"]

    new = client.__class__(client.app)
    login(new, "new@acme.co.ke", "starting-pass")
    assert new.get("/api/roles/mine").json()["permissions"] == ["payments.view"]

    # an email that already has an account is invited instead
    r = client.post("/api/staff", json={
        "email": "new@acme.co.ke", "full_name": "Again", "role": "company_staff",
        "password": "starting-pass"})
    assert (r.status_code, r.json()["detail"]) == (409, "account_exists")
    r = client.post("/api/staff", json={
        "email": "short@acme.co.ke", "full_name": "Short", "role": "company_staff",
        "password": "short"})
    assert (r.status_code, r.json()["detail"]) == (422, "password_too_short")


def test_adding_users_needs_the_staff_permission_and_cannot_exceed_it(client, world):
    staff = _as(client, "staff@acme.co.ke")
    body = {"email": "x@acme.co.ke", "full_name": "X", "role": "company_staff",
            "password": "starting-pass"}
    assert staff.post("/api/staff", json=body).status_code == 403
    login(client, "admin@acme.co.ke")
    manager = _new_role(client, "Manager", ["settings.staff", "payments.view"])
    _assign(client, world["staff_m"], manager)
    r = staff.post("/api/staff", json={**body, "role": "company_admin"})
    assert (r.status_code, r.json()["detail"]) == (403, "cannot_grant")
    assert staff.post("/api/staff", json={**body, "role_id": manager}).status_code == 201
