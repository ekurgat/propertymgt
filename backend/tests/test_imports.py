"""Portfolio import (spec §8.6): template, preview, commit, rollback."""

import csv
import io
from datetime import date, datetime

import pytest
from openpyxl import Workbook
from sqlalchemy import text

from app import clock
from app.imports.service import COLUMNS
from app.payments import statements
from tests.factories import add_membership, login, make_company, make_user

TODAY = date(2026, 11, 16)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def co(owner_engine, client):
    """Company Acme (water 100/m³) with an admin logged in and an existing property
    'Existing Plaza' with vacant unit B1 and occupied unit B2 (account ACC-1)."""
    with owner_engine.begin() as c:
        cid = make_company(c, "Acme")
        c.execute(text("update companies set water_rate = 100 where id = :c"), {"c": cid})
        u = make_user(c, "admin@acme.co.ke")
        add_membership(c, cid, u, "company_admin")
        s = make_user(c, "staff@acme.co.ke")
        add_membership(c, cid, s, "company_staff")
    login(client, "admin@acme.co.ke")
    pid = client.post("/api/properties", json={"name": "Existing Plaza"}).json()["id"]
    b1 = client.post(f"/api/properties/{pid}/units", json={
        "label": "B1", "unit_type": "studio", "default_rent": "9000"}).json()["id"]
    b2 = client.post(f"/api/properties/{pid}/units", json={
        "label": "B2", "unit_type": "studio", "default_rent": "9000"}).json()["id"]
    r = client.post("/api/tenants/enrol", json={
        "full_name": "Old Tenant", "email": "old@x.com", "unit_id": b2,
        "start_date": "2026-11-01", "account_number": "acc-1"})
    assert r.status_code == 201, r.text
    return {"id": cid, "property": pid, "b1": b1, "b2": b2}


def _row(**kw) -> dict:
    base = {"property": "Elim Springs", "location": "Kilimani", "unit": "A1",
            "unit_type": "two_bedroom", "default_rent": "19000", "tenant_name": "Steve Otieno",
            "email": "steve@x.com", "phone": "0712345678", "start_date": "2025-03-01",
            "monthly_rent": "19,000", "deposit_held": "19000", "opening_balance": "4500",
            "last_reading": "120", "last_reading_date": "2026-11-01",
            "account_number": "OLD-001", "internet": "2000"}
    return {**base, **kw}


ROWS = [
    _row(),
    _row(unit="A2", unit_type="studio", default_rent="8000", tenant_name="Jane Wanjiru",
         email="", phone="", start_date="10/01/2024", monthly_rent="", deposit_held="",
         opening_balance="-500", last_reading="", last_reading_date="", account_number="",
         internet=""),
    _row(property="Mvule Court", location="Westlands", unit="Shop 1", unit_type="shop",
         default_rent="30000", start_date="2026-01-01", monthly_rent="30000", deposit_held="0",
         opening_balance="0", last_reading="", last_reading_date="", account_number="",
         internet="", garbage="300"),
    _row(property="existing plaza", unit="b1", unit_type="", default_rent="",
         tenant_name="Ann Achieng", email="ann@x.com", monthly_rent="", deposit_held="5000",
         opening_balance="", last_reading="", last_reading_date="", account_number="", internet=""),
]


def _csv(rows: list[dict], columns=COLUMNS) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(columns), extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode()


def _upload(client, content: bytes, name: str = "portfolio.csv"):
    return client.post("/api/imports", files={"file": (name, content, "text/csv")})


def _count(owner_engine, table: str, company_id: int, where: str = "true") -> int:
    with owner_engine.connect() as c:
        return c.execute(text(f"select count(*) from {table} where company_id = :c and {where}"),
                         {"c": company_id}).scalar_one()


def _counts(owner_engine, cid):
    return {t: _count(owner_engine, t, cid) for t in (
        "properties", "units", "tenants", "tenancies", "tenancy_charges", "meter_readings",
        "ledger_entries", "invoices", "payments")}


def _errors(imp) -> dict[int, list[tuple[str, str]]]:
    return {r["line"]: [(e["field"], e["code"]) for e in r["errors"]]
            for r in imp["rows"] if r["errors"]}


def _commit_valid(client, rows=ROWS):
    imp = _upload(client, _csv(rows)).json()
    assert imp["summary"]["invalid"] == 0, imp
    r = client.post(f"/api/imports/{imp['id']}/commit")
    assert r.status_code == 200, r.text
    return r.json()


def _tenancy(client, tenancy_id: int) -> dict:
    tenants = client.get("/api/tenants?status=all").json()
    for t in tenants:
        for ty in client.get(f"/api/tenants/{t['id']}").json()["tenancies"]:
            if ty["id"] == tenancy_id:
                return ty
    raise AssertionError(tenancy_id)


def test_template(client, co):
    r = client.get("/api/imports/template.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "tenms-import-template.csv" in r.headers["content-disposition"]
    assert next(csv.reader(io.StringIO(r.text))) == list(COLUMNS)
    # the uploaded template header (no rows) is understood: nothing to import
    r = _upload(client, r.content)
    assert (r.status_code, r.json()) == (422, {"detail": "import_empty"})


def test_admin_only(client, co):
    login(client, "staff@acme.co.ke")
    assert client.get("/api/imports").status_code == 403
    assert client.get("/api/imports/template.csv").status_code == 403
    assert _upload(client, _csv(ROWS)).status_code == 403


def test_preview_then_commit(client, co, owner_engine):
    before = _counts(owner_engine, co["id"])
    r = _upload(client, _csv(ROWS))
    assert r.status_code == 201, r.text
    imp = r.json()
    assert imp["status"] == "preview"
    assert imp["filename"] == "portfolio.csv"
    assert imp["summary"] == {
        "rows": 4, "valid": 4, "invalid": 0, "new_properties": 2, "new_units": 3,
        "new_tenants": 3, "opening_balance": "4000.00", "deposit_held": "24000.00"}
    flags = [(r["line"], r["new_property"], r["new_unit"], r["new_tenant"]) for r in imp["rows"]]
    assert flags == [(2, True, True, True), (3, False, True, True), (4, True, True, False),
                     (5, False, False, True)]
    assert imp["rows"][0]["data"]["monthly_rent"] == "19,000"
    # preview writes nothing but the import record
    assert _counts(owner_engine, co["id"]) == before
    assert client.get("/api/imports").json()[0]["status"] == "preview"

    r = client.post(f"/api/imports/{imp['id']}/commit")
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "committed" and done["committed_at"]
    assert done["rollback_blocked"] is None
    accounts = [r["account_number"] for r in done["rows"]]
    assert accounts == ["OLD-001", "A1001", "A1002", "A1003"]
    after = _counts(owner_engine, co["id"])
    assert {k: after[k] - before[k] for k in after} == {
        "properties": 2, "units": 3, "tenants": 3, "tenancies": 4, "tenancy_charges": 2,
        "meter_readings": 1, "ledger_entries": 3 + 1 + 2, "invoices": 0, "payments": 0}

    steve_a1, jane, steve_shop, ann = (r["tenancy_id"] for r in done["rows"])
    t = _tenancy(client, steve_a1)
    assert (t["property_name"], t["unit_label"], t["start_date"]) == (
        "Elim Springs", "A1", "2025-03-01")
    assert (t["monthly_rent"], t["deposit_amount"], t["status"]) == ("19000.00", "19000.00",
                                                                     "active")
    assert t["balance"] == "4500.00"  # = opening balance: the deposit pair nets to zero
    assert t["deposit_held"] == "19000.00"
    assert [(c["category"], c["amount"]) for c in t["charges"]] == [("internet", "2000.00")]
    assert t["tenant_id"] == _tenancy(client, steve_shop)["tenant_id"]  # matched by email
    j = _tenancy(client, jane)
    assert (j["start_date"], j["monthly_rent"], j["balance"], j["deposit_held"]) == (
        "2024-01-10", "8000.00", "-500.00", "0.00")  # rent defaults to the unit's
    a = _tenancy(client, ann)
    assert (a["unit_id"], a["monthly_rent"], a["balance"], a["deposit_held"]) == (
        co["b1"], "9000.00", "0.00", "5000.00")  # existing unit reused

    ledger = client.get(f"/api/tenancies/{steve_a1}/ledger").json()
    assert [(e["entry_date"], e["entry_type"], e["category"], e["amount"], e["balance"])
            for e in ledger] == [
        ("2026-11-16", "opening_balance", "opening_balance", "4500.00", "4500.00"),
        ("2026-11-16", "deposit_held", "deposit", "19000.00", "23500.00"),
        ("2026-11-16", "deposit_held", "deposit_paid", "-19000.00", "4500.00")]
    readings = client.get(f"/api/tenancies/{steve_a1}/readings").json()
    assert [(x["reading_date"], x["value"]) for x in readings] == [("2026-11-01", "120.00")]
    # arrears age the opening balance from the import; the deposit pair is not a credit
    arrears = {r["tenancy_id"]: r for r in client.get("/api/reports/arrears").json()}
    assert (arrears[steve_a1]["days_0_30"], arrears[steve_a1]["deposit_outstanding"]) == (
        "4500.00", "0.00")
    assert jane not in arrears
    # the unit is occupied now; the property was created with the first row's location
    props = {p["name"]: p for p in client.get("/api/properties").json()}
    assert props["Elim Springs"]["location"] == "Kilimani"
    assert props["Elim Springs"]["occupied_count"] == 2
    with owner_engine.connect() as c:
        audit = c.execute(text("select action from audit_log where entity_type = 'import' "
                               "order by id")).scalars().all()
    assert audit == ["import.uploaded", "import.committed"]

    # committed: cannot commit again
    r = client.post(f"/api/imports/{imp['id']}/commit")
    assert (r.status_code, r.json()) == (409, {"detail": "import_not_preview"})


def test_billing_run_includes_imported_tenancy_with_bf(client, co):
    done = _commit_valid(client)
    steve_a1, jane = done["rows"][0]["tenancy_id"], done["rows"][1]["tenancy_id"]
    unit = _tenancy(client, steve_a1)["unit_id"]
    r = client.post("/api/readings/bulk", json={
        "reading_date": "2026-11-15", "readings": [{"unit_id": unit, "value": "130"}]})
    assert r.status_code == 200, r.text
    run = client.post("/api/billing-runs", json={"period": "2026-12-01"})
    assert run.status_code == 201, run.text
    invoices = {i["tenancy_id"]: i for i in run.json()["invoices"]}
    assert {steve_a1, jane} <= set(invoices)
    lines = {ln["category"]: ln for ln in invoices[steve_a1]["lines"]}
    assert lines["rent"]["amount"] == "19000.00"
    assert lines["internet"]["amount"] == "2000.00"
    assert lines["water"]["amount"] == "1000.00"  # 130 − 120 (imported reading) × 100
    r = client.post(f"/api/billing-runs/{run.json()['id']}/issue")
    assert r.status_code == 200, r.text
    inv = next(i for i in r.json()["invoices"] if i["tenancy_id"] == steve_a1)
    assert inv["balance_bf"] == "4500.00"  # B/F = opening balance
    assert inv["total"] == "26500.00"
    inv_j = next(i for i in r.json()["invoices"] if i["tenancy_id"] == jane)
    assert (inv_j["balance_bf"], inv_j["total"]) == ("-500.00", "7500.00")
    # the deposit held is not billed again
    assert "deposit" not in lines


def test_invalid_rows_block_commit(client, co, owner_engine):
    rows = [
        _row(tenant_name="", start_date="2025-13-01"),
        _row(unit="A2", start_date="2026-12-01", monthly_rent="abc", deposit_held="-1",
             unit_type="castle", email="not-an-email", account_number=""),
        _row(unit="a1", tenant_name="Other", email="", account_number=""),  # repeated unit
        _row(unit="A3", last_reading_date="", account_number="", email="steve@x.com",
             tenant_name="Somebody Else"),
        _row(property="", unit="", account_number="", email=""),
        _row(property="New Block", unit="N1", unit_type="", default_rent="", monthly_rent="",
             account_number="", email=""),
        _row(property="Existing Plaza", unit="B1", start_date="2025-01-01", account_number="",
             email="", last_reading="", last_reading_date=""),  # valid
    ]
    before = _counts(owner_engine, co["id"])
    imp = _upload(client, _csv(rows)).json()
    assert imp["summary"]["valid"] == 1 and imp["summary"]["invalid"] == 6
    assert _errors(imp) == {
        2: [("tenant_name", "required"), ("start_date", "invalid_date")],
        3: [("start_date", "date_in_future"), ("unit_type", "invalid_unit_type"),
            ("monthly_rent", "invalid_amount"), ("deposit_held", "negative_amount"),
            ("email", "invalid_email")],
        4: [("unit", "unit_repeated_in_file")],
        5: [("last_reading_date", "required"), ("tenant_name", "email_name_mismatch")],
        6: [("property", "required"), ("unit", "required")],
        7: [("unit_type", "required"), ("monthly_rent", "required")],
    }
    r = client.post(f"/api/imports/{imp['id']}/commit")
    assert (r.status_code, r.json()) == (422, {"detail": "import_invalid"})
    assert _counts(owner_engine, co["id"]) == before
    assert client.get(f"/api/imports/{imp['id']}").json()["status"] == "preview"


def test_account_numbers_unique_in_file_and_company(client, co):
    rows = [
        _row(account_number="acc-1"),  # taken in the company (stored ACC-1)
        _row(unit="A2", account_number="X-9", email=""),
        _row(unit="A3", account_number="x-9 ", email=""),  # repeats X-9, any case
        _row(property="Existing Plaza", unit="B2", account_number="", email=""),  # occupied
    ]
    imp = _upload(client, _csv(rows)).json()
    assert _errors(imp) == {
        2: [("account_number", "duplicate_account_number")],
        4: [("account_number", "account_repeated_in_file")],
        5: [("unit", "unit_occupied")],
    }


def test_allocated_numbers_skip_kept_ones_later_in_the_file(client, co):
    done = _commit_valid(client, [_row(account_number="", email=""),
                                  _row(unit="A2", account_number="a1001", email="")])
    assert [r["account_number"] for r in done["rows"]] == ["A1002", "A1001"]


def test_move_out_applies_the_imported_deposit(client, co):
    done = _commit_valid(client)
    steve_a1 = done["rows"][0]["tenancy_id"]
    r = client.post(f"/api/tenancies/{steve_a1}/end", json={"end_date": "2026-11-16",
                                                             "apply_deposit": True})
    assert r.status_code == 200, r.text
    assert r.json()["deposit_applied"] == "19000.00"
    assert r.json()["tenancy"]["balance"] == "-14500.00"  # 4500 owed − 19000 deposit
    assert r.json()["tenancy"]["deposit_held"] == "0.00"


def test_existing_unit_reading_rules(client, co):
    r = client.post("/api/readings/bulk", json={
        "reading_date": "2026-10-01", "readings": [{"unit_id": co["b1"], "value": "50"}]})
    assert r.status_code == 200, r.text
    base = {"property": "Existing Plaza", "unit": "B1", "account_number": "", "email": ""}
    for reading, on, err in (("40", "2026-11-01", "reading_below_previous"),
                             ("60", "2026-09-01", "reading_above_next"),
                             ("55", "2026-10-01", "reading_exists")):
        imp = _upload(client, _csv([_row(**base, last_reading=reading,
                                         last_reading_date=on)])).json()
        assert _errors(imp) == {2: [("last_reading", err)]}
    # the same reading again is fine (nothing new to record)
    done = _commit_valid(client, [_row(**base, last_reading="50", last_reading_date="2026-10-01")])
    assert done["status"] == "committed"


def test_commit_revalidates(client, co):
    imp = _upload(client, _csv([_row(property="Existing Plaza", unit="B1",
                                     account_number="")])).json()
    assert imp["summary"]["invalid"] == 0
    r = client.post("/api/tenants/enrol", json={
        "full_name": "Quick", "unit_id": co["b1"], "start_date": "2026-11-10"})
    assert r.status_code == 201
    # the preview now shows the unit as occupied, and commit refuses
    again = client.get(f"/api/imports/{imp['id']}").json()
    assert _errors(again) == {2: [("unit", "unit_occupied")]}
    r = client.post(f"/api/imports/{imp['id']}/commit")
    assert (r.status_code, r.json()) == (422, {"detail": "import_invalid"})


def test_rollback_removes_everything(client, co, owner_engine):
    before = _counts(owner_engine, co["id"])
    done = _commit_valid(client)
    r = client.post(f"/api/imports/{done['id']}/rollback")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "rolled_back" and r.json()["rolled_back_at"]
    assert _counts(owner_engine, co["id"]) == before  # existing property and unit B1 kept
    assert _count(owner_engine, "units", co["id"], f"id = {co['b1']}") == 1
    r = client.post(f"/api/imports/{done['id']}/rollback")
    assert (r.status_code, r.json()) == (409, {"detail": "import_not_committed"})
    assert [i["status"] for i in client.get("/api/imports").json()] == ["rolled_back"]
    # the same file imports again (names, units and account numbers are free again)
    again = _commit_valid(client)
    assert again["rows"][0]["account_number"] == "OLD-001"


def test_rollback_refused_after_invoice_or_payment(client, co, owner_engine):
    done = _commit_valid(client)
    steve_a1 = done["rows"][0]["tenancy_id"]
    r = client.post("/api/payments", json={"tenancy_id": steve_a1, "amount": "1000",
                                           "paid_at": "2026-11-16T10:00:00", "method": "cash"})
    assert r.status_code == 201, r.text
    listed = client.get("/api/imports").json()[0]
    assert listed["rollback_blocked"] == "import_has_activity"
    before = _counts(owner_engine, co["id"])
    r = client.post(f"/api/imports/{done['id']}/rollback")
    assert (r.status_code, r.json()) == (409, {"detail": "import_has_activity"})
    assert _counts(owner_engine, co["id"]) == before

    other = _commit_valid(client, [_row(property="Second Court", email="", account_number="")])
    run = client.post("/api/billing-runs", json={"period": "2026-12-01"})
    assert run.status_code == 201  # a draft invoice is enough
    r = client.post(f"/api/imports/{other['id']}/rollback")
    assert (r.status_code, r.json()) == (409, {"detail": "import_has_activity"})


def test_rollback_refused_when_rows_in_use(client, co, sender_override):
    done = _commit_valid(client)
    tenant_id = _tenancy(client, done["rows"][0]["tenancy_id"])["tenant_id"]
    assert client.post(f"/api/tenants/{tenant_id}/invite").status_code == 201
    r = client.post(f"/api/imports/{done['id']}/rollback")
    assert (r.status_code, r.json()) == (409, {"detail": "import_in_use"})

    # a unit added later to an imported property: the foreign key refuses
    other = _commit_valid(client, [_row(property="Fresh Court", email="", account_number="")])
    pid = next(p["id"] for p in client.get("/api/properties").json()
               if p["name"] == "Fresh Court")
    client.post(f"/api/properties/{pid}/units", json={
        "label": "Z9", "unit_type": "studio", "default_rent": "1"})
    r = client.post(f"/api/imports/{other['id']}/rollback")
    assert (r.status_code, r.json()) == (409, {"detail": "import_in_use"})
    assert client.get(f"/api/imports/{other['id']}").json()["status"] == "committed"


@pytest.fixture
def sender_override():
    from app.emailer import ConsoleEmailSender, get_email_sender
    from app.main import app

    app.dependency_overrides[get_email_sender] = lambda: ConsoleEmailSender()
    yield
    app.dependency_overrides.pop(get_email_sender, None)


def test_xlsx_upload(client, co):
    wb = Workbook()
    ws = wb.active
    ws.append(["Property", "Unit", "Unit Type", "Tenant Name", "Start Date", "Monthly Rent",
                "Opening Balance", "Account Number"])
    ws.append(["Elim Springs", 101, "studio", "Steve", datetime(2025, 3, 1), 9000.0, 1250.5,
                1001])
    buf = io.BytesIO()
    wb.save(buf)
    r = _upload(client, buf.getvalue(), name="p.xlsx")
    assert r.status_code == 201, r.text
    row = r.json()["rows"][0]
    assert row["errors"] == []
    assert (row["data"]["unit"], row["data"]["start_date"], row["data"]["opening_balance"],
            row["data"]["account_number"]) == ("101", "2025-03-01", "1250.5", "1001")
    done = client.post(f"/api/imports/{r.json()['id']}/commit").json()
    t = _tenancy(client, done["rows"][0]["tenancy_id"])
    assert (t["account_number"], t["balance"]) == ("1001", "1250.50")


def test_upload_errors(client, co, monkeypatch):
    r = _upload(client, _csv([_row()], columns=("property", "unit", "email")))
    assert (r.status_code, r.json()) == (
        422, {"detail": "import_columns_missing", "columns": ["tenant_name", "start_date"]})
    r = _upload(client, b"\x00\x01binary", name="x.pdf")
    assert (r.status_code, r.json()) == (415, {"detail": "unsupported_file"})
    # Content-Length over the limit is refused before the body reaches the endpoint
    monkeypatch.setattr(statements, "MAX_BYTES", 1000)
    r = _upload(client, b"x" * (70 * 1024))
    assert (r.status_code, r.json()) == (413, {"detail": "file_too_large"})


def test_other_company_names_are_not_matched(client, co, owner_engine):
    """Company B's 'Elim Springs' / A1 (occupied) and account OLD-001 do not affect A."""
    with owner_engine.begin() as c:
        b = make_company(c, "Bravo")
        p = c.execute(text("insert into properties (company_id, name) values (:c, "
                           "'Elim Springs') returning id"), {"c": b}).scalar_one()
        u = c.execute(text("insert into units (company_id, property_id, label, unit_type, "
                           "default_rent) values (:c, :p, 'A1', 'studio', 1) returning id"),
                      {"c": b, "p": p}).scalar_one()
        t = c.execute(text("insert into tenants (company_id, full_name, email) values "
                           "(:c, 'B', 'steve@x.com') returning id"), {"c": b}).scalar_one()
        c.execute(text("insert into tenancies (company_id, tenant_id, unit_id, start_date, "
                       "monthly_rent, account_number) values (:c, :t, :u, '2026-01-01', 1, "
                       "'OLD-001')"), {"c": b, "t": t, "u": u})
        c.execute(text("insert into imports (company_id, filename) values (:c, 'b.csv')"),
                  {"c": b})
    imp = _upload(client, _csv([_row()])).json()
    assert imp["summary"]["invalid"] == 0
    assert imp["rows"][0]["new_property"] and imp["rows"][0]["new_tenant"]
    assert [i["filename"] for i in client.get("/api/imports").json()] == ["portfolio.csv"]
    done = client.post(f"/api/imports/{imp['id']}/commit").json()
    assert done["rows"][0]["account_number"] == "OLD-001"
    assert _count(owner_engine, "properties", b) == 1


def test_periods_billed_before_the_import_are_not_billed_again(client, co):
    """A run for P was issued before the import: P never bills the imported tenancy (its
    opening balance covers P); P+1 does, with B/F = the opening balance."""
    run = client.post("/api/billing-runs", json={"period": "2026-12-01"}).json()
    assert client.post(f"/api/billing-runs/{run['id']}/issue").status_code == 200
    done = _commit_valid(client)
    imported = {r["tenancy_id"] for r in done["rows"]}
    r = client.post(f"/api/billing-runs/{run['id']}/refresh")
    assert r.status_code == 200, r.text
    assert not imported & {i["tenancy_id"] for i in r.json()["invoices"]}
    r = client.post("/api/billing-runs", json={"period": "2027-01-01"})
    assert r.status_code == 201, r.text
    assert imported <= {i["tenancy_id"] for i in r.json()["invoices"]}
    issued = client.post(f"/api/billing-runs/{r.json()['id']}/issue").json()
    steve = next(i for i in issued["invoices"] if i["tenancy_id"] == done["rows"][0]["tenancy_id"])
    assert steve["balance_bf"] == "4500.00"


def test_no_issued_run_leaves_imported_tenancies_billable(client, co):
    done = _commit_valid(client)
    run = client.post("/api/billing-runs", json={"period": "2026-12-01"}).json()
    assert {r["tenancy_id"] for r in done["rows"]} <= {i["tenancy_id"] for i in run["invoices"]}


def test_email_of_existing_tenant_with_another_name(client, co):
    imp = _upload(client, _csv([_row(email="old@x.com", tenant_name="Someone Else",
                                     account_number="")])).json()
    assert _errors(imp) == {2: [("tenant_name", "email_name_mismatch")]}
    imp = _upload(client, _csv([_row(email="OLD@x.com", tenant_name=" old  tenant ",
                                     account_number="")])).json()
    assert _errors(imp) == {}
    assert imp["rows"][0]["new_tenant"] is False  # same person: the company's record is reused


def test_account_number_format(client, co):
    rows = [_row(account_number="A/1"), _row(unit="A2", email="", account_number="X" * 21),
            _row(unit="A3", email="", account_number=" ab-12 ")]
    imp = _upload(client, _csv(rows)).json()
    assert _errors(imp) == {2: [("account_number", "invalid_account_number")],
                            3: [("account_number", "invalid_account_number")]}


@pytest.mark.parametrize("missing", ["tenant", "unit"])
def test_tenancy_for_a_deleted_tenant_or_unit_is_409(owner_engine, missing):
    """Enrolment racing an import rollback: the tenant or unit is gone when the tenancy is
    flushed."""
    from sqlalchemy.orm import Session

    from app.db import app_engine, set_context
    from app.errors import DomainError
    from app.models import Tenancy
    from app.tenants.service import flush_tenancy

    with owner_engine.begin() as c:
        cid = make_company(c, "Race")
        p = c.execute(text("insert into properties (company_id, name) values (:c, 'P') "
                           "returning id"), {"c": cid}).scalar_one()
        u = c.execute(text("insert into units (company_id, property_id, label, unit_type, "
                           "default_rent) values (:c, :p, 'U', 'shop', 1) returning id"),
                      {"c": cid, "p": p}).scalar_one()
        t = c.execute(text("insert into tenants (company_id, full_name) values (:c, 'T') "
                           "returning id"), {"c": cid}).scalar_one()
    with Session(app_engine) as db:
        set_context(db, company_id=cid, user_id=None)
        db.add(Tenancy(company_id=cid, tenant_id=999999 if missing == "tenant" else t,
                       unit_id=999999 if missing == "unit" else u, start_date=TODAY,
                       monthly_rent=1, account_number="R1", status="active"))
        with pytest.raises(DomainError) as ei:
            flush_tenancy(db)
        assert (ei.value.status, ei.value.code) == (409, f"{missing}_not_found")


def test_issue_refused_until_import_during_draft_run_is_refreshed(client, co):
    """Imported while the December run is a draft: billed_through is the last *issued* run
    (none), so December must bill the imported tenancies; issue waits for a refresh."""
    run = client.post("/api/billing-runs", json={"period": "2026-12-01"}).json()
    done = _commit_valid(client)
    imported = {r["tenancy_id"] for r in done["rows"]}
    assert client.get(f"/api/billing-runs/{run['id']}").json()["missing_count"] == len(imported)
    r = client.post(f"/api/billing-runs/{run['id']}/issue")
    assert (r.status_code, r.json()) == (409, {"detail": "run_needs_refresh"})
    r = client.post(f"/api/billing-runs/{run['id']}/refresh")
    assert r.status_code == 200, r.text
    r = client.post(f"/api/billing-runs/{run['id']}/issue")
    assert r.status_code == 200, r.text
    billed = {i["tenancy_id"]: i for i in r.json()["invoices"] if i["status"] == "open"}
    assert imported <= set(billed)
    steve = billed[done["rows"][0]["tenancy_id"]]
    assert (steve["balance_bf"], steve["charges"]) == ("4500.00", "21000.00")


def test_rollback_refused_after_move_out_charge_or_agreement(client, co, owner_engine, tmp_path,
                                                             monkeypatch):
    from app.config import get_settings
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        done = _commit_valid(client)
        tid = done["rows"][0]["tenancy_id"]
        assert client.get("/api/imports").json()[0]["rollback_blocked"] is None
        r = client.post(f"/api/tenancies/{tid}/move-out-charges",
                        json={"category": "damages", "description": "Window", "amount": "500"})
        assert r.status_code == 201, r.text
        assert client.get("/api/imports").json()[0]["rollback_blocked"] == "import_has_activity"
        r = client.post(f"/api/imports/{done['id']}/rollback")
        assert (r.status_code, r.json()) == (409, {"detail": "import_has_activity"})

        other = _commit_valid(client, [_row(property="Second Court", email="", account_number="")])
        tid2 = other["rows"][0]["tenancy_id"]
        assert client.get("/api/imports").json()[0]["rollback_blocked"] is None
        r = client.put(f"/api/tenancies/{tid2}/agreement",
                       files={"file": ("lease.pdf", b"%PDF-1.7\nx", "application/pdf")})
        assert r.status_code == 200, r.text
        assert client.get("/api/imports").json()[0]["rollback_blocked"] == "import_has_activity"
        r = client.post(f"/api/imports/{other['id']}/rollback")
        assert (r.status_code, r.json()) == (409, {"detail": "import_has_activity"})
    finally:
        get_settings.cache_clear()
