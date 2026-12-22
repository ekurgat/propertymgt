"""Expenses: record, pay, void, filter and attach receipts (app.expenses)."""

from datetime import timedelta

import pytest
from sqlalchemy import text

from app import clock
from tests.expense_helpers import expense_body, make_expense
from tests.factories import add_membership, login, make_company, make_user
from tests.hr_helpers import as_user

PDF = b"%PDF-1.7 receipt"


@pytest.fixture
def world(owner_engine):
    with owner_engine.begin() as c:
        co = make_company(c, "Acme")
        admin = make_user(c, "admin@acme.co.ke")
        staff = make_user(c, "staff@acme.co.ke")
        add_membership(c, co, admin, "company_admin")
        staff_m = add_membership(c, co, staff, "company_staff")
    return {"company": co, "staff_m": staff_m}


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


@pytest.fixture
def estate(admin):
    """Two properties, a unit in the first, and a maintenance request on that unit."""
    p1 = admin.post("/api/properties", json={"name": "Elim Springs"}).json()["id"]
    p2 = admin.post("/api/properties", json={"name": "Amani Court"}).json()["id"]
    unit = admin.post(f"/api/properties/{p1}/units", json={
        "label": "508", "unit_type": "studio", "default_rent": "9000"}).json()["id"]
    r = admin.post("/api/maintenance", json={
        "property_id": p1, "unit_id": unit, "kind": "maintenance", "category": "plumbing",
        "title": "Leaking tap"})
    assert r.status_code == 201, r.text
    return {"p1": p1, "p2": p2, "unit": unit, "request": r.json()["id"]}


def _audit(owner_engine, action):
    with owner_engine.begin() as c:
        return c.execute(text("select count(*) from audit_log where action = :a"),
                         {"a": action}).scalar_one()


def _set_hr(owner_engine, company, on):
    with owner_engine.begin() as c:
        c.execute(text("update companies set hr_enabled = :v where id = :c"),
                  {"v": on, "c": company})


def test_create_list_and_totals(admin, owner_engine):
    make_expense(admin, amount="2000", status="paid", paid_on="2026-11-12", pay_method="mpesa")
    make_expense(admin, amount="1500")
    body = admin.get("/api/expenses").json()
    assert len(body["rows"]) == 2
    assert (body["total"], body["paid_total"], body["unpaid_total"]) == (
        "3500.00", "2000.00", "1500.00")
    assert _audit(owner_engine, "expense.created") == 2


def test_filters(admin, estate):
    a = make_expense(admin, expense_date="2026-10-05", category="supplies",
                     property_id=estate["p1"], status="paid", paid_on="2026-10-06",
                     pay_method="cash")
    b = make_expense(admin, expense_date="2026-11-20", category="repairs",
                     property_id=estate["p2"])
    c = make_expense(admin, expense_date="2026-11-25", category="repairs")
    assert admin.post(f"/api/expenses/{c['id']}/void", json={"reason": "dup"}).status_code == 200

    def ids(qs):
        return {r["id"] for r in admin.get(f"/api/expenses?{qs}").json()["rows"]}

    assert ids("") == {a["id"], b["id"]}
    assert ids("date_from=2026-11-01&date_to=2026-11-30") == {b["id"]}
    assert ids("date_to=2026-10-31") == {a["id"]}
    assert ids("category=supplies") == {a["id"]}
    assert ids(f"property_id={estate['p2']}") == {b["id"]}
    assert ids("state=paid") == {a["id"]}
    assert ids("state=unpaid") == {b["id"]}
    assert ids("state=voided") == {c["id"]}
    voided = admin.get("/api/expenses?state=voided").json()
    assert voided["total"] == "0.00"  # totals exclude voided


def _err(r, status, code):
    assert (r.status_code, r.json()["detail"]) == (status, code), r.text


def test_paid_rules(admin):
    _err(admin.post("/api/expenses", json=expense_body(status="paid")), 422, "paid_on_required")
    tomorrow = (clock.today() + timedelta(days=1)).isoformat()
    _err(admin.post("/api/expenses", json=expense_body(status="paid", paid_on=tomorrow)),
         422, "paid_on_in_future")
    _err(admin.post("/api/expenses", json=expense_body(pay_method="cash")),
         422, "paid_fields_when_unpaid")
    # marking unpaid clears the paid fields
    e = make_expense(admin, status="paid", paid_on="2026-11-12", pay_method="bank",
                     reference="TX1")
    r = admin.patch(f"/api/expenses/{e['id']}", json={"status": "unpaid"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["status"], out["paid_on"], out["pay_method"], out["reference"]) == (
        "unpaid", None, None, None)
    _err(admin.patch(f"/api/expenses/{e['id']}", json={"status": "paid"}), 422, "paid_on_required")


def test_pay_then_void(admin, owner_engine):
    e = make_expense(admin)
    r = admin.post(f"/api/expenses/{e['id']}/pay", json={
        "paid_on": "2026-11-15", "pay_method": "mpesa", "reference": "QWE123"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["status"], out["paid_on"], out["pay_method"], out["reference"]) == (
        "paid", "2026-11-15", "mpesa", "QWE123")
    _err(admin.post(f"/api/expenses/{e['id']}/pay", json={
        "paid_on": "2026-11-16", "pay_method": "cash"}), 409, "already_paid")
    r = admin.post(f"/api/expenses/{e['id']}/void", json={"reason": "Entered twice"})
    assert r.status_code == 200 and r.json()["voided"] is True
    assert admin.get("/api/expenses").json()["rows"] == []
    assert [x["id"] for x in admin.get("/api/expenses?state=voided").json()["rows"]] == [e["id"]]
    _err(admin.patch(f"/api/expenses/{e['id']}", json={"description": "x"}), 409, "expense_voided")
    _err(admin.post(f"/api/expenses/{e['id']}/void", json={"reason": "again"}), 409,
         "expense_voided")

    assert _audit(owner_engine, "expense.paid") == 1
    assert _audit(owner_engine, "expense.voided") == 1
    _err(admin.get("/api/expenses/999999/receipt"), 404, "expense_not_found")


def test_update_audited(admin, owner_engine):
    e = make_expense(admin)
    r = admin.patch(f"/api/expenses/{e['id']}", json={"description": "Fix main gate",
                                                      "amount": "1,800".replace(",", "")})
    assert r.status_code == 200 and r.json()["amount"] == "1800.00"
    assert _audit(owner_engine, "expense.updated") == 1


def test_from_request_copies_property_and_unit(admin, estate):
    e = make_expense(admin, maintenance_request_id=estate["request"])
    assert (e["property_id"], e["unit_id"]) == (estate["p1"], estate["unit"])
    assert (e["property_name"], e["unit_label"], e["request_title"]) == (
        "Elim Springs", "508", "Leaking tap")
    # property or unit may still be changed afterwards
    r = admin.patch(f"/api/expenses/{e['id']}", json={"property_id": estate["p2"],
                                                      "unit_id": None})
    assert r.status_code == 200 and r.json()["property_id"] == estate["p2"]
    only = admin.get(f"/api/expenses?maintenance_request_id={estate['request']}").json()
    assert [x["id"] for x in only["rows"]] == [e["id"]]
    _err(admin.post("/api/expenses", json=expense_body(maintenance_request_id=999999)),
         404, "request_not_found")
    _err(admin.post("/api/expenses", json=expense_body(property_id=999999)),
         404, "property_not_found")


def test_unit_must_belong_to_property(admin, estate):
    _err(admin.post("/api/expenses", json=expense_body(property_id=estate["p2"],
                                                      unit_id=estate["unit"])),
         422, "unit_not_in_property")
    e = make_expense(admin, property_id=estate["p1"], unit_id=estate["unit"])
    _err(admin.patch(f"/api/expenses/{e['id']}", json={"property_id": estate["p2"]}),
         422, "unit_not_in_property")


def test_staff_costs_only_when_hr_off(admin, world, owner_engine):
    _set_hr(owner_engine, world["company"], True)
    _err(admin.post("/api/expenses", json=expense_body(category="staff_costs")),
         422, "category_not_available")
    codes = {c["code"] for c in admin.get("/api/expenses/categories").json()}
    assert "staff_costs" not in codes and "repairs" in codes
    _set_hr(owner_engine, world["company"], False)
    make_expense(admin, category="staff_costs")
    cats = admin.get("/api/expenses/categories").json()
    assert "staff_costs" in {c["code"] for c in cats}
    assert [c for c in cats if c["code"] == "statutory_remittance"][0]["cash_only"] is True
    assert [c for c in cats if c["code"] == "repairs"][0]["cash_only"] is False
    assert cats[0]["code"] == "repairs"


def test_receipt_upload_view_replace_delete(admin, owner_engine, monkeypatch):
    from app import storage
    deleted = []
    real = storage.delete
    monkeypatch.setattr(storage, "delete", lambda k: (deleted.append(k), real(k))[1])
    e = make_expense(admin)
    url = f"/api/expenses/{e['id']}/receipt"
    _err(admin.get(url), 404, "no_receipt")
    r = admin.put(url, files={"file": ("slip.pdf", PDF, "application/pdf")})
    assert r.status_code == 200 and r.json()["has_receipt"] is True, r.text
    got = admin.get(url)
    assert got.status_code == 200 and got.content == PDF
    assert got.headers["content-type"] == "application/pdf"
    assert got.headers["content-disposition"].startswith("inline")
    assert _audit(owner_engine, "expense.receipt_added") == 1
    with owner_engine.begin() as c:
        old_key = c.execute(text("select receipt_key from expenses")).scalar_one()
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 10
    r = admin.put(url, files={"file": ("p.png", png, "image/png")})
    assert r.status_code == 200
    assert deleted == [old_key]
    assert admin.get(url).headers["content-type"] == "image/png"
    _err(admin.put(url, files={"file": ("n.txt", b"hello", "text/plain")}), 415, "receipt_type")
    big = PDF + b"0" * (4 * 1024 * 1024 + 1 - len(PDF))
    _err(admin.put(url, files={"file": ("b.pdf", big, "application/pdf")}), 413,
         "receipt_too_large")
    e2 = make_expense(admin)
    _err(admin.put(f"/api/expenses/{e2['id']}/receipt",
                   files={"file": ("b.pdf", big, "application/pdf")}), 413, "receipt_too_large")
    assert admin.get("/api/expenses").json()["rows"][0]["has_receipt"] is False
    assert admin.delete(url).status_code == 200
    assert len(deleted) == 2
    _err(admin.get(url), 404, "no_receipt")
    assert _audit(owner_engine, "expense.receipt_removed") == 1


def test_void_keeps_receipt_and_blocks_changes(admin, monkeypatch):
    from app import storage
    deleted = []
    monkeypatch.setattr(storage, "delete", lambda k: deleted.append(k))
    e = make_expense(admin)
    url = f"/api/expenses/{e['id']}/receipt"
    admin.put(url, files={"file": ("slip.pdf", PDF, "application/pdf")})
    admin.post(f"/api/expenses/{e['id']}/void", json={"reason": "x"})
    assert deleted == []
    assert admin.get(url).status_code == 200
    _err(admin.put(url, files={"file": ("slip.pdf", PDF, "application/pdf")}), 409,
         "expense_voided")
    _err(admin.delete(url), 409, "expense_voided")


def test_archived_property_still_lists(admin, estate):
    e = make_expense(admin, property_id=estate["p2"])
    assert admin.post(f"/api/properties/{estate['p2']}/archive").status_code == 200
    rows = admin.get("/api/expenses").json()["rows"]
    assert rows[0]["property_name"] == "Amani Court"
    r = admin.patch(f"/api/expenses/{e['id']}", json={"description": "Still editable"})
    assert r.status_code == 200 and r.json()["description"] == "Still editable"


def test_permissions(admin, world, client):
    r = admin.post("/api/roles", json={"name": "Viewer"})
    assert r.status_code == 201, r.text
    role_id = next(x["id"] for x in r.json()["roles"] if x["name"] == "Viewer")
    r = admin.put("/api/roles/permissions", json={"roles": [
        {"id": role_id, "permissions": ["expenses.view"]}]})
    assert r.status_code == 200, r.text
    # default Staff role: no expenses access
    staff = as_user(client, "staff@acme.co.ke")
    assert staff.get("/api/expenses").status_code == 403
    assert admin.put(f"/api/staff/{world['staff_m']}/role", json={"role_id": role_id}
                     ).status_code == 204
    staff = as_user(client, "staff@acme.co.ke")
    assert staff.get("/api/expenses").status_code == 200
    assert staff.get("/api/expenses/categories").status_code == 200
    assert staff.post("/api/expenses", json=expense_body()).status_code == 403


def test_paid_needs_pay_method(admin):
    _err(admin.post("/api/expenses", json=expense_body(status="paid", paid_on="2026-11-12")),
         422, "pay_method_required")
    e = make_expense(admin)
    _err(admin.patch(f"/api/expenses/{e['id']}", json={"status": "paid", "paid_on": "2026-11-12"}),
         422, "pay_method_required")
    r = admin.patch(f"/api/expenses/{e['id']}", json={
        "status": "paid", "paid_on": "2026-11-12", "pay_method": "cash"})
    assert r.status_code == 200 and r.json()["pay_method"] == "cash"


def test_patch_request_keeps_chosen_property(admin, estate):
    e = make_expense(admin, property_id=estate["p2"])
    r = admin.patch(f"/api/expenses/{e['id']}", json={"maintenance_request_id": estate["request"]})
    assert r.status_code == 200, r.text
    assert (r.json()["property_id"], r.json()["unit_id"]) == (estate["p2"], None)
    bare = make_expense(admin)
    r = admin.patch(f"/api/expenses/{bare['id']}",
                    json={"maintenance_request_id": estate["request"]})
    assert (r.json()["property_id"], r.json()["unit_id"]) == (estate["p1"], estate["unit"])
