"""Employee import with opening balances (HR stage 1, task 10)."""

import csv
import io
from datetime import date

import pytest
from sqlalchemy import text

from app import clock
from app.hr.imports import TEMPLATE_COLUMNS
from tests.factories import login
from tests.hr_helpers import as_user, hr_world

TODAY = date(2026, 7, 15)
EXPECTED = (
    "Full name,ID number,KRA PIN,NSSF number,SHA number,Phone,Email,Job title,Department,"
    "Property,Employment type,Start date,Pay method,M-Pesa number,Bank,Branch,Account number,"
    "Account name,Pay basis,Amount,Grade,Disabled,Disability cert no,Secondary employment,"
    "YTD year,YTD gross,YTD taxable,YTD PAYE,YTD NSSF,YTD SHIF,YTD levy,Loan principal,"
    "Loan instalment,Loan recovered,Advance outstanding"
)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def world(owner_engine):
    return hr_world(owner_engine)


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


@pytest.fixture
def prop(owner_engine, world):
    with owner_engine.begin() as c:
        return c.execute(text("insert into properties (company_id, name) values (:c, 'Sunrise') "
                              "returning id"), {"c": world["company"]}).scalar_one()


def _csv(*rows: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(TEMPLATE_COLUMNS)
    for r in rows:
        w.writerow([r.get(c, "") for c in TEMPLATE_COLUMNS])
    return buf.getvalue().encode()


def _row(**kw) -> dict:
    base = {"Full name": "Jane Wanjiru", "Start date": "2025-03-01", "Pay method": "cash",
            "Pay basis": "gross", "Amount": "50,000"}
    return {**base, **kw}


def _upload(c, *rows, name="staff.csv"):
    return c.post("/api/hr/import/preview", files={"file": (name, _csv(*rows), "text/csv")})


def _errors(body, line=2):
    return {e["field"]: e["code"] for e in next(r for r in body["rows"] if r["line"] == line)["errors"]}


def test_template_header(admin):
    r = admin.get("/api/hr/import/template")
    assert r.status_code == 200
    assert r.text.splitlines()[0] == EXPECTED


def test_preview_flags_bad_pin_unknown_property_and_grade(admin, prop):
    r = _upload(admin,
                _row(**{"KRA PIN": "BAD", "Property": "Nowhere", "Grade": "ZZ"}),
                _row(**{"Full name": "Peter Otieno", "Property": "sunrise"}))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "preview"
    assert body["summary"]["rows"] == 2 and body["summary"]["invalid"] == 1
    assert _errors(body) == {"kra_pin": "invalid_kra_pin", "property": "unknown_property",
                             "grade": "unknown_grade"}
    assert _errors(body, 3) == {}


def test_preview_required_fields_and_formats(admin):
    r = _upload(admin, {"Full name": "", "Start date": "31/02/2025", "Pay method": "cheque",
                        "Pay basis": "", "Amount": "x", "Disabled": "maybe",
                        "Loan principal": "1000"})
    errs = _errors(r.json())
    assert errs["full_name"] == "required"
    assert errs["start_date"] == "invalid_date"
    assert errs["pay_method"] == "invalid_pay_method"
    assert errs["pay_basis"] == "required"
    assert errs["amount"] == "invalid_amount"
    assert errs["disabled"] == "invalid_boolean"
    assert errs["loan_instalment"] == "required"


def test_preview_ytd_year_required_with_amounts_and_loan_rules(admin):
    r = _upload(admin,
                _row(**{"YTD gross": "100"}),
                _row(**{"Full name": "B", "Loan principal": "1000", "Loan instalment": "100",
                        "Loan recovered": "1000"}),
                _row(**{"Full name": "C", "Start date": "01/03/2025", "Disabled": "Yes"}))
    body = r.json()
    assert _errors(body, 2) == {"ytd_year": "required"}
    assert _errors(body, 3) == {"loan_recovered": "opening_recovered_exceeds_principal"}
    assert _errors(body, 4) == {}


def test_duplicates_in_file_and_against_existing(admin):
    admin.post("/api/hr/employees", json={"full_name": "Old", "start_date": "2025-01-01",
                                          "pay_method": "cash", "id_number": "11111111"})
    r = _upload(admin,
                _row(**{"ID number": "22222222", "KRA PIN": "A001234567B"}),
                _row(**{"Full name": "Dup", "ID number": "22222222", "KRA PIN": "A001234567B"}),
                _row(**{"Full name": "Taken", "ID number": "11111111"}))
    body = r.json()
    assert _errors(body, 2) == {}
    assert _errors(body, 3) == {"id_number": "duplicate_in_file", "kra_pin": "duplicate_in_file"}
    assert _errors(body, 4) == {"id_number": "id_number_taken"}


def test_commit_creates_everything(admin, prop, owner_engine, world):
    r = _upload(admin,
                _row(**{"Property": "Sunrise", "YTD year": "2026", "YTD gross": "300,000",
                        "YTD taxable": "280000", "YTD PAYE": "40000", "YTD NSSF": "12000",
                        "Loan principal": "60000", "Loan instalment": "5000",
                        "Loan recovered": "15000", "Advance outstanding": "8000"}),
                _row(**{"Full name": "New Joiner", "Start date": "2026-09-10",
                        "Pay method": "mpesa", "Phone": "0712345678"}))
    iid = r.json()["id"]
    c = admin.post(f"/api/hr/import/{iid}/commit")
    assert c.status_code == 200, c.text
    body = c.json()
    assert body["status"] == "committed"
    assert [x["employee_number"] for x in body["rows"]] == ["EMP1001", "EMP1002"]
    with owner_engine.connect() as db:
        co = world["company"]
        emp = db.execute(text("select id, property_id from employees where company_id = :c "
                              "order by id"), {"c": co}).all()
        assert len(emp) == 2 and emp[0][1] == prop and emp[1][1] is None
        pay = db.execute(text("select effective_from, amount from employee_pay_history "
                              "where company_id = :c order by employee_id"), {"c": co}).all()
        assert [p[0] for p in pay] == [date(2025, 3, 1), date(2026, 9, 1)]  # start months
        assert str(pay[0][1]) == "50000.00"
        ytd = db.execute(text("select tax_year, gross, paye, nssf, shif from employee_opening_ytd "
                              "where company_id = :c"), {"c": co}).all()
        assert len(ytd) == 1 and ytd[0][0] == 2026 and str(ytd[0][1]) == "300000.00"
        assert str(ytd[0][3]) == "12000.00" and str(ytd[0][4]) == "0.00"
        loans = db.execute(text("select kind, principal, instalment, opening_recovered, start_month "
                                "from employee_loans where company_id = :c order by id"),
                           {"c": co}).all()
        assert [(l[0], str(l[1]), str(l[2]), str(l[3])) for l in loans] == [
            ("loan", "60000.00", "5000.00", "15000.00"), ("advance", "8000.00", "8000.00", "0.00")]
        assert all(l[4] == date(2026, 7, 1) for l in loans)
        ids = db.execute(text("select created_ids from employee_imports where id = :i"),
                         {"i": iid}).scalar_one()
        assert len(ids["employees"]) == 2 and len(ids["loans"]) == 2
    emp_id = emp[0][0]
    loans = admin.get(f"/api/hr/employees/{emp_id}/loans").json()
    assert [l["balance"] for l in loans] == ["45000.00", "8000.00"]


def test_commit_refused_with_errors_or_twice(admin, owner_engine, world):
    bad = _upload(admin, _row(**{"KRA PIN": "BAD"})).json()["id"]
    r = admin.post(f"/api/hr/import/{bad}/commit")
    assert r.status_code == 409 and r.json()["detail"] == "import_has_errors"
    good = _upload(admin, _row()).json()["id"]
    assert admin.post(f"/api/hr/import/{good}/commit").status_code == 200
    r = admin.post(f"/api/hr/import/{good}/commit")
    assert r.status_code == 409 and r.json()["detail"] == "import_committed"
    with owner_engine.connect() as db:
        assert db.execute(text("select count(*) from employees where company_id = :c"),
                          {"c": world["company"]}).scalar() == 1


def test_commit_revalidates_against_current_data(admin, owner_engine):
    iid = _upload(admin, _row(**{"ID number": "33333333"})).json()["id"]
    admin.post("/api/hr/employees", json={"full_name": "Meanwhile", "start_date": "2025-01-01",
                                          "pay_method": "cash", "id_number": "33333333"})
    r = admin.post(f"/api/hr/import/{iid}/commit")
    assert r.status_code == 409 and r.json()["detail"] == "import_has_errors"


def test_xlsx_upload(admin):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(list(TEMPLATE_COLUMNS))
    ws.append(["Xl Person", None, None, None, None, None, None, None, None, None, None,
               date(2025, 5, 1), "cash", None, None, None, None, None, "gross", 40000])
    buf = io.BytesIO()
    wb.save(buf)
    r = admin.post("/api/hr/import/preview", files={"file": ("s.xlsx", buf.getvalue(), "application/octet-stream")})
    assert r.status_code == 201, r.text
    assert r.json()["summary"]["invalid"] == 0


def test_missing_columns_and_audit_and_permissions(admin, client, world, owner_engine):
    r = admin.post("/api/hr/import/preview",
                   files={"file": ("a.csv", b"Full name\nX\n", "text/csv")})
    assert r.status_code == 422 and r.json()["detail"] == "import_columns_missing"
    iid = _upload(admin, _row()).json()["id"]
    admin.post(f"/api/hr/import/{iid}/commit")
    with owner_engine.connect() as db:
        acts = {a for (a,) in db.execute(text("select action from audit_log"))}
    assert {"hr.import.previewed", "hr.import.committed"} <= acts
    staff = as_user(client, "staff@acme.co.ke")
    assert staff.get("/api/hr/import/template").status_code == 403
    assert _upload(staff, _row()).status_code == 403


# --- final review fixes: I-2 employment types, I-7 effective months -----------------------------


def test_intern_is_not_an_employment_type(admin):
    r = _upload(admin, _row(**{"Employment type": "Intern"}),
                _row(**{"Full name": "Cas", "Employment type": "casual"}))
    body = r.json()
    assert _errors(body, 2) == {"employment_type": "invalid_employment_type"}
    assert _errors(body, 3) == {}


def test_pay_from_start_month_so_last_month_is_paid(admin, owner_engine, world, monkeypatch):
    """Imported on 2 January: the December run pays the imported staff their basic."""
    monkeypatch.setattr(clock, "today", lambda: date(2027, 1, 2))
    r = _upload(admin, _row(**{"Start date": "2024-05-20", "Amount": "30000"}),
                _row(**{"Full name": "Dec Joiner", "Start date": "2026-12-01",
                        "Amount": "40000"}))
    assert r.json()["summary"]["invalid"] == 0, r.text
    assert admin.post(f"/api/hr/import/{r.json()['id']}/commit").status_code == 200
    run = admin.post("/api/payroll/runs", json={"year": 2026, "month": 12, "kind": "regular"})
    assert run.status_code == 201, run.text
    d = admin.get(f"/api/payroll/runs/{run.json()['id']}").json()
    assert sorted(l["basic"] for l in d["lines"]) == ["30000.00", "40000.00"]
    assert all(l["warnings"] == [] for l in d["lines"])


def test_loans_start_in_the_chosen_first_payroll_month(admin, owner_engine, world, monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2027, 1, 2))
    r = _upload(admin, _row(**{"Loan principal": "6000", "Loan instalment": "2000",
                               "Advance outstanding": "1000"}))
    iid = r.json()["id"]
    c = admin.post(f"/api/hr/import/{iid}/commit", json={"first_payroll_month": "2026-12-01"})
    assert c.status_code == 200, c.text
    with owner_engine.connect() as db:
        months = db.execute(text("select start_month from employee_loans where company_id = :c"),
                            {"c": world["company"]}).scalars().all()
    assert months == [date(2026, 12, 1), date(2026, 12, 1)]
    run = admin.post("/api/payroll/runs", json={"year": 2026, "month": 12, "kind": "regular"})
    line = admin.get(f"/api/payroll/runs/{run.json()['id']}").json()["lines"][0]
    assert {i["code"] for i in line["items"]} >= {"LOAN", "ADVANCE"}


def test_loans_default_to_the_current_month(admin, owner_engine, world):
    r = _upload(admin, _row(**{"Advance outstanding": "1000"}))
    assert admin.post(f"/api/hr/import/{r.json()['id']}/commit").status_code == 200
    with owner_engine.connect() as db:
        month = db.execute(text("select start_month from employee_loans where company_id = :c"),
                           {"c": world["company"]}).scalar_one()
    assert month == date(2026, 7, 1)
