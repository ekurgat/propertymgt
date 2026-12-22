"""Salary scale, employee register, pay history and recurring items (app.hr)."""

import pytest
from sqlalchemy import text

from tests.factories import login
from tests.hr_helpers import as_user, employee_body, hr_world


@pytest.fixture
def world(owner_engine):
    return hr_world(owner_engine)


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


def _audit(owner_engine, action):
    with owner_engine.begin() as c:
        return c.execute(text("select count(*) from audit_log where action = :a"),
                         {"a": action}).scalar_one()


def _emp(c, **kw):
    r = c.post("/api/hr/employees", json=employee_body(**kw))
    assert r.status_code == 201, r.text
    return r.json()


def test_hr_off_is_404(client, owner_engine, world):
    with owner_engine.begin() as c:
        c.execute(text("update companies set hr_enabled = false"))
    login(client, "admin@acme.co.ke")
    r = client.get("/api/hr/employees")
    assert r.status_code == 404 and r.json()["detail"] == "hr_not_enabled"


def test_grades_crud_and_in_use(admin, owner_engine):
    r = admin.post("/api/hr/grades", json={"name": "Grade A", "code": "A", "min_basic": "20000",
                                           "max_basic": "30000", "steps": ["20000", "25000"]})
    assert r.status_code == 201, r.text
    g = r.json()
    assert g["code"] == "A" and _audit(owner_engine, "hr.grade.created") == 1
    assert admin.post("/api/hr/grades", json={"name": "Bad", "code": "B", "min_basic": "30000",
                                              "max_basic": "20000"}).status_code == 422
    assert admin.patch(f"/api/hr/grades/{g['id']}", json={"name": "Grade A+"}).json()["name"] == "Grade A+"
    assert len(admin.get("/api/hr/grades").json()) == 1
    e = _emp(admin)
    r = admin.post(f"/api/hr/employees/{e['id']}/pay", json={
        "effective_from": "2026-01-01", "pay_basis": "gross", "amount": "25000", "grade_id": g["id"]})
    assert r.status_code == 201, r.text
    r = admin.delete(f"/api/hr/grades/{g['id']}")
    assert r.status_code == 409 and r.json()["detail"] == "grade_in_use"
    g2 = admin.post("/api/hr/grades", json={"name": "Z", "code": "Z"}).json()
    assert admin.delete(f"/api/hr/grades/{g2['id']}").status_code == 204


def test_employee_numbers_and_validation(admin, owner_engine):
    a = _emp(admin)
    b = _emp(admin, full_name="John Otieno")
    assert (a["number"], b["number"]) == ("EMP1001", "EMP1002")
    assert _audit(owner_engine, "hr.employee.created") == 2
    c = _emp(admin, kra_pin="a123456789b", id_number="12345678")
    assert c["kra_pin"] == "A123456789B"
    r = admin.post("/api/hr/employees", json=employee_body(kra_pin="X123"))
    assert r.status_code == 422 and r.json()["detail"] == "invalid_kra_pin"
    r = admin.post("/api/hr/employees", json=employee_body(pay_method="mpesa"))
    assert r.status_code == 422
    r = admin.post("/api/hr/employees", json=employee_body(pay_method="bank", bank_name="KCB"))
    assert r.status_code == 422
    r = admin.post("/api/hr/employees", json=employee_body(kra_pin="A123456789B"))
    assert r.status_code == 409 and r.json()["detail"] == "kra_pin_taken"
    r = admin.post("/api/hr/employees", json=employee_body(id_number="12345678"))
    assert r.status_code == 409 and r.json()["detail"] == "id_number_taken"
    r = admin.post("/api/hr/employees", json=employee_body(property_id=999999))
    assert r.status_code == 404 and r.json()["detail"] == "property_not_found"


@pytest.mark.parametrize("raw,norm", [("0712 345 678", "254712345678"), ("+254712345678", "254712345678"),
                                      ("254112345678", "254112345678"), ("712-345-678", "254712345678"),
                                      ("0112345678", "254112345678")])
def test_msisdn_normalised(admin, raw, norm):
    e = _emp(admin, pay_method="mpesa", mpesa_number=raw)
    assert e["mpesa_number"] == norm and e["mpesa_destination"] == norm


def test_bad_phone_422(admin):
    r = admin.post("/api/hr/employees", json=employee_body(pay_method="mpesa", mpesa_number="12345"))
    assert r.status_code == 422 and r.json()["detail"] == "invalid_phone"


def test_list_filters_patch_and_exit(admin, owner_engine):
    a = _emp(admin)
    b = _emp(admin, full_name="B")
    r = admin.patch(f"/api/hr/employees/{a['id']}", json={"job_title": "Caretaker"})
    assert r.json()["job_title"] == "Caretaker" and _audit(owner_engine, "hr.employee.updated") == 1
    r = admin.post(f"/api/hr/employees/{a['id']}/exit", json={"end_date": "2026-06-30", "reason": "resigned"})
    assert r.status_code == 200 and r.json()["status"] == "exited"
    assert _audit(owner_engine, "hr.employee.exited") == 1
    assert admin.patch(f"/api/hr/employees/{a['id']}", json={"job_title": "x"}).status_code == 409
    assert [e["id"] for e in admin.get("/api/hr/employees?status=active").json()] == [b["id"]]
    assert len(admin.get("/api/hr/employees").json()) == 2
    r = admin.post(f"/api/hr/employees/{b['id']}/exit", json={"end_date": "2025-12-31"})
    assert r.status_code == 422


def test_pay_history_rules(admin, owner_engine):
    g = admin.post("/api/hr/grades", json={"name": "A", "code": "A", "min_basic": "20000",
                                           "max_basic": "30000", "steps": ["20000", "25000"]}).json()
    e = _emp(admin)
    url = f"/api/hr/employees/{e['id']}/pay"
    base = {"pay_basis": "gross", "grade_id": g["id"]}
    r = admin.post(url, json={**base, "effective_from": "2026-01-01", "amount": "35000"})
    assert r.status_code == 422 and r.json()["detail"] == "amount_outside_grade"
    r = admin.post(url, json={**base, "effective_from": "2026-01-15", "amount": "25000"})
    assert r.status_code == 422 and r.json()["detail"] == "effective_from_not_month_start"
    r = admin.post(url, json={**base, "effective_from": "2026-01-01", "amount": "25000", "step": 1})
    assert r.status_code == 422 and r.json()["detail"] == "step_mismatch"
    r = admin.post(url, json={**base, "effective_from": "2026-01-01", "amount": "25000", "step": 2})
    assert r.status_code == 201, r.text
    # net basis ignores grade bounds
    r = admin.post(url, json={"pay_basis": "net", "grade_id": g["id"], "effective_from": "2026-03-01",
                              "amount": "50000"})
    assert r.status_code == 201
    assert len(admin.get(url).json()) == 2
    assert _audit(owner_engine, "hr.pay.added") == 2
    assert admin.get(f"/api/hr/employees/{e['id']}").json()["basic"] == "50000.00"


def test_items_and_current_pay(admin, world):
    from datetime import date

    from app.db import AppSession, set_context
    from app.hr import service

    e = _emp(admin)
    pay = f"/api/hr/employees/{e['id']}/pay"
    for eff, amt in (("2026-01-01", "20000"), ("2026-04-01", "30000")):
        assert admin.post(pay, json={"effective_from": eff, "pay_basis": "gross", "amount": amt}).status_code == 201
    url = f"/api/hr/employees/{e['id']}/items"
    r = admin.post(url, json={"kind": "earning", "name": "Housing", "amount": "5000",
                              "from_month": "2026-02-01", "to_month": "2026-03-01"})
    assert r.status_code == 201, r.text
    item = r.json()
    open_item = admin.post(url, json={"kind": "deduction", "name": "Sacco", "amount": "1000",
                                      "from_month": "2026-01-01"}).json()
    for bad in ({"from_month": "2026-02-10"}, {"to_month": "2026-01-01"}, {"kind": "relief"}):
        body = {"kind": "earning", "name": "x", "amount": "1", "from_month": "2026-02-01", **bad}
        assert admin.post(url, json=body).status_code == 422, bad
    r = admin.post(url, json={"kind": "relief", "relief_type": "insurance", "name": "Ins", "amount": "2000",
                              "from_month": "2026-01-01"})
    assert r.status_code == 201
    assert len(admin.get(url).json()) == 3
    r = admin.patch(f"/api/hr/items/{item['id']}", json={"amount": "6000"})
    assert r.status_code == 200 and r.json()["amount"] == "6000.00"
    assert admin.delete(f"/api/hr/items/{open_item['id']}").status_code == 204
    assert admin.delete(f"/api/hr/items/{open_item['id']}").status_code == 404

    with AppSession() as db:
        set_context(db, company_id=world["company"], user_id=None)
        assert service.current_pay(db, e["id"], 2025, 12) is None
        assert service.current_pay(db, e["id"], 2026, 3).amount == 20000
        assert service.current_pay(db, e["id"], 2026, 4).amount == 30000
        names = lambda m: sorted(i.name for i in service.items_for(db, e["id"], 2026, m))
        assert names(1) == ["Ins"]
        assert names(3) == ["Housing", "Ins"]
        assert names(4) == ["Ins"]
        assert service.items_for(db, e["id"], 2026, 3)[0].from_month <= date(2026, 3, 1)


def test_audit_of_item_and_pay_writes(admin, owner_engine):
    e = _emp(admin)
    r = admin.post(f"/api/hr/employees/{e['id']}/items", json={
        "kind": "earning", "name": "A", "amount": "1", "from_month": "2026-01-01"}).json()
    admin.patch(f"/api/hr/items/{r['id']}", json={"name": "B"})
    admin.delete(f"/api/hr/items/{r['id']}")
    for a in ("hr.item.created", "hr.item.updated", "hr.item.deleted"):
        assert _audit(owner_engine, a) == 1, a


def test_view_only_role_sees_no_pay(client, admin, world):
    e = _emp(admin)
    admin.post(f"/api/hr/employees/{e['id']}/pay", json={
        "effective_from": "2026-01-01", "pay_basis": "gross", "amount": "20000"})
    r = admin.post("/api/roles", json={"name": "Viewer"})
    assert r.status_code == 201, r.text
    role_id = next(x["id"] for x in r.json()["roles"] if x["name"] == "Viewer")
    r = admin.put("/api/roles/permissions", json={"roles": [{"id": role_id, "permissions": ["hr.view"]}]})
    assert r.status_code == 200, r.text
    assert admin.put(f"/api/staff/{world['staff_m']}/role", json={"role_id": role_id}).status_code == 204
    staff = as_user(client, "staff@acme.co.ke")
    rows = staff.get("/api/hr/employees")
    assert rows.status_code == 200
    assert rows.json()[0]["basic"] is None and rows.json()[0]["pay_basis"] is None
    one = staff.get(f"/api/hr/employees/{e['id']}").json()
    assert one["basic"] is None and one["pay_basis"] is None
    g = admin.post("/api/hr/grades", json={"name": "A", "code": "A", "min_basic": "20000",
                                           "max_basic": "30000", "steps": ["20000"]}).json()
    assert g["min_basic"] == "20000.00" and g["steps"] == ["20000.00"]
    grades = staff.get("/api/hr/grades")
    assert grades.status_code == 200
    assert grades.json()[0]["code"] == "A"
    assert all(grades.json()[0][k] is None for k in ("min_basic", "max_basic", "steps"))
    assert admin.get("/api/hr/grades").json()[0]["min_basic"] == "20000.00"
    assert staff.get(f"/api/hr/employees/{e['id']}/pay").status_code == 403
    assert staff.get(f"/api/hr/employees/{e['id']}/items").status_code == 403
    assert staff.post("/api/hr/employees", json=employee_body()).status_code == 403
    assert admin.get("/api/hr/employees").json()[0]["basic"] == "20000.00"


def test_mpesa_destination_follows_phone_and_is_never_copied(admin):
    e = _emp(admin, pay_method="mpesa", phone="0712345678")
    assert e["mpesa_number"] is None and e["mpesa_destination"] == "254712345678"
    r = admin.patch(f"/api/hr/employees/{e['id']}", json={"phone": "0722000111"})
    assert r.json()["mpesa_number"] is None and r.json()["mpesa_destination"] == "254722000111"
    r = admin.patch(f"/api/hr/employees/{e['id']}", json={"mpesa_number": "0733000222"})
    assert r.json()["mpesa_destination"] == "254733000222"
    cash = _emp(admin, full_name="C", phone="0711111111")
    assert cash["mpesa_destination"] is None
    r = admin.patch(f"/api/hr/employees/{cash['id']}", json={"pay_method": "mpesa"})
    assert r.status_code == 200, r.text
    assert r.json()["mpesa_number"] is None and r.json()["mpesa_destination"] == "254711111111"
    nophone = _emp(admin, full_name="D")
    r = admin.patch(f"/api/hr/employees/{nophone['id']}", json={"pay_method": "mpesa"})
    assert r.status_code == 422 and r.json()["detail"] == "mpesa_number_required"


# --- final review fixes: I-2 employment types, I-3 removing a used recurring item ----------------


@pytest.mark.parametrize("kind", ["permanent", "contract", "casual"])
def test_each_offered_employment_type_can_be_created(admin, kind):
    e = _emp(admin, employment_type=kind)
    assert e["employment_type"] == kind
    r = admin.patch(f"/api/hr/employees/{e['id']}", json={"employment_type": kind})
    assert r.status_code == 200, r.text


def test_intern_is_refused_cleanly(admin):
    r = admin.post("/api/hr/employees", json=employee_body(employment_type="intern"))
    assert r.status_code == 422


def _pay_and_item(admin):
    e = _emp(admin)
    assert admin.post(f"/api/hr/employees/{e['id']}/pay", json={
        "effective_from": "2026-01-01", "pay_basis": "gross", "amount": "30000"}).status_code == 201
    item = admin.post(f"/api/hr/employees/{e['id']}/items", json={
        "kind": "earning", "name": "Housing", "amount": "5000", "from_month": "2026-01-01"}).json()
    return e, item


def test_item_on_an_approved_run_cannot_be_removed_but_can_be_ended(admin):
    _, item = _pay_and_item(admin)
    run = admin.post("/api/payroll/runs", json={"year": 2026, "month": 11, "kind": "regular"}).json()
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200
    r = admin.delete(f"/api/hr/items/{item['id']}")
    assert r.status_code == 409 and r.json()["detail"] == "item_in_use"
    r = admin.patch(f"/api/hr/items/{item['id']}", json={"to_month": "2026-11-01"})
    assert r.status_code == 200 and r.json()["to_month"] == "2026-11-01"
    dec = admin.post("/api/payroll/runs", json={"year": 2026, "month": 12, "kind": "regular"}).json()
    line = admin.get(f"/api/payroll/runs/{dec['id']}").json()["lines"][0]
    assert not [i for i in line["items"] if i["source"] == "recurring"]


def test_item_on_a_draft_run_is_removed_from_it(admin, owner_engine):
    _, item = _pay_and_item(admin)
    run = admin.post("/api/payroll/runs", json={"year": 2026, "month": 11, "kind": "regular"}).json()
    before = admin.get(f"/api/payroll/runs/{run['id']}").json()["lines"][0]
    assert before["gross"].startswith("35000")
    assert admin.delete(f"/api/hr/items/{item['id']}").status_code == 204
    after = admin.get(f"/api/payroll/runs/{run['id']}").json()["lines"][0]
    assert not [i for i in after["items"] if i["source"] == "recurring"]
    assert after["gross"].startswith("30000") and after["paye"] == "731.25"
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200
    assert _audit(owner_engine, "hr.item.deleted") == 1


def test_create_with_starting_pay(admin, owner_engine):
    e = _emp(admin, start_date="2026-03-17", starting_pay={"pay_basis": "net", "amount": "25000"})
    assert e["pay_basis"] == "net" and e["basic"] == "25000.00"
    rows = admin.get(f"/api/hr/employees/{e['id']}/pay").json()
    assert len(rows) == 1 and rows[0]["effective_from"] == "2026-03-01"
    assert _audit(owner_engine, "hr.pay.added") == 1
    plain = _emp(admin, full_name="No Pay Yet")
    assert plain["basic"] is None and admin.get(f"/api/hr/employees/{plain['id']}/pay").json() == []


def test_create_with_bad_starting_pay_saves_nothing(admin):
    r = admin.post("/api/hr/employees", json=employee_body(starting_pay={"amount": "0"}))
    assert r.status_code == 422
    assert admin.get("/api/hr/employees").json() == []


def test_starting_pay_needs_payroll_run(client, admin, world):
    r = admin.post("/api/roles", json={"name": "Clerk"})
    role_id = next(x["id"] for x in r.json()["roles"] if x["name"] == "Clerk")
    admin.put("/api/roles/permissions", json={"roles": [{"id": role_id, "permissions": ["hr.view", "hr.manage"]}]})
    assert admin.put(f"/api/staff/{world['staff_m']}/role", json={"role_id": role_id}).status_code == 204
    staff = as_user(client, "staff@acme.co.ke")
    r = staff.post("/api/hr/employees", json=employee_body(starting_pay={"amount": "20000"}))
    assert r.status_code == 403 and r.json()["detail"] == "forbidden"
    assert admin.get("/api/hr/employees").json() == []
    assert staff.post("/api/hr/employees", json=employee_body()).status_code == 201


def test_same_month_pay_change_replaces_the_entry(admin, owner_engine):
    e = _emp(admin, starting_pay={"amount": "20000"})
    r = admin.post(f"/api/hr/employees/{e['id']}/pay", json={
        "effective_from": "2026-01-01", "pay_basis": "net", "amount": "22000", "reason": "Typo fixed"})
    assert r.status_code == 201, r.text
    rows = admin.get(f"/api/hr/employees/{e['id']}/pay").json()
    assert len(rows) == 1
    assert (rows[0]["amount"], rows[0]["pay_basis"], rows[0]["reason"]) == ("22000.00", "net", "Typo fixed")
    assert _audit(owner_engine, "hr.pay.added") == 1 and _audit(owner_engine, "hr.pay.replaced") == 1
    later = admin.post(f"/api/hr/employees/{e['id']}/pay", json={"effective_from": "2026-02-01", "amount": "25000"})
    assert later.status_code == 201
    assert len(admin.get(f"/api/hr/employees/{e['id']}/pay").json()) == 2
