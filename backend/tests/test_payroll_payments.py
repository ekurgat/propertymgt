"""Payment lists (M-Pesa, bank, cash) and mark paid."""

import csv
import io

import pytest
from openpyxl import load_workbook

from tests.factories import login
from tests.hr_helpers import as_user, hr_world
from tests.test_billing import _pdf_text
from tests.test_payroll_runs import _audit, _emp, _line, _run


@pytest.fixture
def world(owner_engine):
    return hr_world(owner_engine)


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


@pytest.fixture
def approved(admin):
    a = _emp(admin, full_name="Anne Cash")
    b = _emp(admin, amount="40000", full_name="Bob Mpesa", pay_method="mpesa",
             mpesa_number="0712345678")
    c = _emp(admin, amount="50000", full_name="Cara Bank", pay_method="bank",
             bank_name="KCB", bank_branch="Moi Avenue", bank_account_number="123456",
             bank_account_name="Cara W")
    d = _emp(admin, amount="35000", full_name="Dan Mpesa", pay_method="mpesa",
             mpesa_number="0722000111")
    run = _run(admin).json()
    r = admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert r.status_code == 200, r.text
    detail = admin.get(f"/api/payroll/runs/{run['id']}").json()
    return {"run": run["id"], "a": a, "b": b, "c": c, "d": d, "detail": detail}


def _list(c, run, method, fmt=None):
    q = f"method={method}" + (f"&format={fmt}" if fmt else "")
    return c.get(f"/api/payroll/runs/{run}/payment-list?{q}")


def _net(approved, key):
    return _line(approved["detail"], approved[key])["net"]


def test_mpesa_csv(admin, approved):
    r = _list(admin, approved["run"], "mpesa")
    assert r.status_code == 200, r.text
    assert "Payroll-2026-11-mpesa.csv" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0] == ["Name", "Phone", "Amount"]
    assert len(rows) == 3
    assert rows[1] == ["Bob Mpesa", "254712345678", f"{float(_net(approved, 'b')):.2f}"]
    assert rows[2][0] == "Dan Mpesa" and rows[2][1] == "254722000111"


def test_bank_csv(admin, approved):
    rows = list(csv.reader(io.StringIO(_list(admin, approved["run"], "bank").text)))
    assert rows[0] == ["Name", "Bank", "Branch", "Account number", "Account name", "Amount"]
    assert rows[1][:5] == ["Cara Bank", "KCB", "Moi Avenue", "123456", "Cara W"]
    assert len(rows) == 2


def test_xlsx_sums(admin, approved):
    r = _list(admin, approved["run"], "mpesa", "xlsx")
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    vals = [ws.cell(row=i, column=3).value for i in (2, 3)]
    assert sum(vals) == pytest.approx(float(_net(approved, "b")) + float(_net(approved, "d")))
    assert ws.cell(row=4, column=1).value == "Total"
    assert ws.cell(row=4, column=3).value == pytest.approx(sum(vals))


def test_cash_pdf_default(admin, approved):
    r = _list(admin, approved["run"], "cash")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert "Payroll-2026-11-cash.pdf" in r.headers["content-disposition"]
    t = _pdf_text(r.content)
    for s in ("Anne Cash", "Signature", "Employee no.", "Total"):
        assert s in t
    assert "Bob Mpesa" not in t


def test_cash_csv_and_validation(admin, approved):
    rows = list(csv.reader(io.StringIO(_list(admin, approved["run"], "cash", "csv").text)))
    assert rows[0] == ["No.", "Employee no.", "Name", "Amount", "Signature"]
    assert rows[1][0] == "1" and rows[1][2] == "Anne Cash"
    assert _list(admin, approved["run"], "cheque").status_code == 422
    assert admin.get(f"/api/payroll/runs/{approved['run']}/payment-list").status_code == 422
    assert _list(admin, approved["run"], "mpesa", "pdf").status_code == 200


def test_skipped_excluded(admin):
    a = _emp(admin, full_name="Anne Cash")
    _emp(admin, full_name="Zed Cash")
    run = _run(admin).json()
    detail = admin.get(f"/api/payroll/runs/{run['id']}").json()
    assert admin.patch(f"/api/payroll/lines/{_line(detail, a)['id']}",
                       json={"skipped": True}).status_code == 200
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200
    rows = list(csv.reader(io.StringIO(_list(admin, run["id"], "cash", "csv").text)))
    assert [r[2] for r in rows[1:]] == ["Zed Cash"]


def test_draft_run_409(admin):
    _emp(admin)
    run = _run(admin).json()
    assert _list(admin, run["id"], "cash").status_code == 409
    r = admin.post(f"/api/payroll/runs/{run['id']}/mark-paid", json={"method": "cash"})
    assert r.status_code == 409 and r.json()["detail"] == "run_not_approved"


def test_mark_paid_by_method_then_all(admin, approved, owner_engine):
    run = approved["run"]
    r = admin.post(f"/api/payroll/runs/{run}/mark-paid",
                   json={"method": "mpesa", "reference": "QWE123"})
    assert r.status_code == 200, r.text
    assert r.json() == {"marked": 2, "already_paid": 0, "run_status": "approved"}
    d = admin.get(f"/api/payroll/runs/{run}").json()
    assert _line(d, approved["b"])["paid_at"] and not _line(d, approved["a"])["paid_at"]
    # again: untouched and reported
    r = admin.post(f"/api/payroll/runs/{run}/mark-paid", json={"method": "mpesa"})
    assert r.json() == {"marked": 0, "already_paid": 2, "run_status": "approved"}
    # reopen refuses once something is paid
    assert admin.post(f"/api/payroll/runs/{run}/reopen").status_code == 409
    for m in ("bank", "cash"):
        r = admin.post(f"/api/payroll/runs/{run}/mark-paid", json={"method": m})
    assert r.json()["run_status"] == "paid"
    assert admin.get(f"/api/payroll/runs/{run}").json()["status"] == "paid"
    assert _audit(owner_engine, "payroll.lines.marked_paid") == 4


def test_mark_paid_by_line_ids_and_validation(admin, approved):
    run = approved["run"]
    lid = _line(approved["detail"], approved["a"])["id"]
    url = f"/api/payroll/runs/{run}/mark-paid"
    assert admin.post(url, json={}).status_code == 422
    assert admin.post(url, json={"method": "cash", "line_ids": [lid]}).status_code == 422
    assert admin.post(url, json={"method": "bank", "reference": "x" * 101}).status_code == 422
    assert admin.post(url, json={"line_ids": [lid]}).json()["marked"] == 1
    assert admin.post(url, json={"line_ids": [lid, 99999999]}).status_code == 404


def test_mark_paid_needs_approve_permission(admin, approved):
    staff = as_user(admin, "staff@acme.co.ke")
    assert staff.post(f"/api/payroll/runs/{approved['run']}/mark-paid",
                      json={"method": "cash"}).status_code == 403
    assert _list(staff, approved["run"], "cash").status_code == 403
