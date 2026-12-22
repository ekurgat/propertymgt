"""Profit and loss report (expenses and financial reports, task 3)."""

from datetime import date, datetime
from decimal import Decimal as D

import pytest
from sqlalchemy import text

from app import clock
from app.billing import service as billing
from app.db import AppSession, set_context
from tests.expense_helpers import make_expense
from tests.factories import login
from tests.hr_helpers import as_user, hr_world
from tests.test_billing import _pdf_text
from tests.test_payroll_runs import _emp, _run

CLOCK = {"today": date(2026, 11, 5)}
NOV = "date_from=2026-11-01&date_to=2026-11-30"
DEC = "date_from=2026-12-01&date_to=2026-12-31"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    CLOCK["today"] = date(2026, 11, 5)
    monkeypatch.setattr(clock, "today", lambda: CLOCK["today"])


@pytest.fixture
def world(owner_engine):
    return hr_world(owner_engine)


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


def _set_hr(owner_engine, company, on):
    with owner_engine.begin() as c:
        c.execute(text("update companies set hr_enabled = :v where id = :c"),
                  {"v": on, "c": company})


def _property(admin, name="Elim Springs", units=("508",)):
    pid = admin.post("/api/properties", json={"name": name}).json()["id"]
    uids = [admin.post(f"/api/properties/{pid}/units", json={
        "label": label, "unit_type": "studio", "default_rent": "20000"}).json()["id"]
        for label in units]
    return pid, uids


def _enrol(admin, unit_id, **kw):
    body = {"full_name": "Stephen Kosgey", "email": "steve@x.com", "phone": "0722685065",
            "unit_id": unit_id, "start_date": "2026-11-01", "deposit_amount": "20000", **kw}
    r = admin.post("/api/tenants/enrol", json=body)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def billed(admin, world, owner_engine):
    """A tenancy billed 20,000 rent + 20,000 deposit on its move-in invoice (5 Nov 2026) and
    1,000 water charged in November."""
    pid, (uid,) = _property(admin)
    out = _enrol(admin, uid)
    with owner_engine.begin() as c:
        c.execute(text(
            "insert into ledger_entries (company_id, tenancy_id, entry_date, entry_type, "
            "category, amount, description) values (:c, :t, '2026-11-20', 'charge', 'water', "
            "1000, 'Water')"), {"c": world["company"], "t": out["tenancy_id"]})
    return {"property": pid, "unit": uid, **out}


def _pnl(admin, query=NOV, **extra):
    r = admin.get(f"/api/reports/profit-loss?{query}", **extra)
    assert r.status_code == 200, r.text
    return r.json()


def _by_code(lines):
    return {x["code"]: x["amount"] for x in lines}


def test_income_by_category_excludes_deposit(admin, billed):
    out = _pnl(admin)
    inc = _by_code(out["income"])
    assert inc == {"rent": "20000.00", "water": "1000.00"}
    assert out["income_total"] == "21000.00"
    assert [x["label"] for x in out["income"]] == ["Rent", "Water"]
    assert out["net"] == "21000.00" and out["costs_total"] == "0.00"
    assert out["margin_pct"] == "100.00"


def test_expenses_paid_and_unpaid_count_but_not_voided_or_remittance(admin, billed):
    make_expense(admin, category="repairs", amount="1500")
    make_expense(admin, category="supplies", amount="500", status="paid",
                 paid_on="2026-11-04", pay_method="cash")
    gone = make_expense(admin, category="utilities", amount="900")
    assert admin.post(f"/api/expenses/{gone['id']}/void", json={"reason": "dup"}).status_code == 200
    make_expense(admin, category="statutory_remittance", amount="3000", status="paid",
                 paid_on="2026-11-04", pay_method="bank")
    make_expense(admin, category="repairs", amount="700", expense_date="2026-12-02")  # December
    out = _pnl(admin)
    assert _by_code(out["expenses"]) == {"repairs": "1500.00", "supplies": "500.00"}
    assert out["costs_total"] == "2000.00"
    assert out["net"] == "19000.00" and out["margin_pct"] == "90.48"
    assert [x["label"] for x in out["expenses"]] == ["Repairs", "Supplies"]


def test_void_in_later_month_reduces_that_month_under_original_category(admin, billed):
    CLOCK["today"] = date(2026, 12, 3)
    r = admin.post(f"/api/invoices/{billed['invoice_id']}/void", json={"reason": "Wrong"})
    assert r.status_code == 200, r.text
    nov = _pnl(admin, NOV)
    assert _by_code(nov["income"]) == {"rent": "20000.00", "water": "1000.00"}
    dec = _pnl(admin, DEC)
    assert _by_code(dec["income"]) == {"rent": "-20000.00"}  # deposit line stays out
    assert dec["income_total"] == "-20000.00"
    assert "void" not in [x["code"] for x in dec["income"]]
    assert dec["margin_pct"] is None  # no margin on a negative income


def test_reversed_payment_is_not_income(admin, billed, world):
    with AppSession() as db:
        set_context(db, company_id=world["company"], user_id=None)
        p = billing.record_payment(
            db, tenancy_id=billed["tenancy_id"], amount=D(5000),
            paid_at=datetime(2026, 11, 6, 9, 0, tzinfo=clock.TZ), method="mpesa",
            reference="P1", actor_user_id=None)
        db.commit()
        pid = p.id
    assert _pnl(admin)["income_total"] == "21000.00"
    assert admin.post(f"/api/payments/{pid}/reverse", json={"reason": "bounced"}).status_code == 200
    out = _pnl(admin)
    assert out["income_total"] == "21000.00"
    assert _by_code(out["income"]) == {"rent": "20000.00", "water": "1000.00"}


def test_penalty_and_credit_lines(admin, billed, world, owner_engine):
    with owner_engine.begin() as c:
        for cat, kind, amt in (("late_penalty", "charge", "300"),
                               ("late_penalty", "adjustment", "-300"),
                               ("damages", "charge", "800"), ("other", "charge", "-100"),
                               ("opening_balance", "opening_balance", "5000"),
                               ("deposit_applied", "adjustment", "-20000")):
            c.execute(text(
                "insert into ledger_entries (company_id, tenancy_id, entry_date, entry_type, "
                "category, amount) values (:c, :t, '2026-11-21', :k, :cat, :a)"),
                {"c": world["company"], "t": billed["tenancy_id"], "k": kind, "cat": cat,
                 "a": amt})
    out = _pnl(admin)
    inc = _by_code(out["income"])
    assert inc == {"rent": "20000.00", "water": "1000.00", "damages": "800.00",
                   "other": "-100.00"}  # a waived penalty nets to zero and is left out
    assert [x["code"] for x in out["income"]] == ["rent", "water", "damages", "other"]
    assert out["income_total"] == "21700.00"


@pytest.fixture
def approved(admin, billed):
    a = _emp(admin, full_name="Anne At Elim", property_id=billed["property"])
    b = _emp(admin, amount="60000", full_name="Bob Head Office")
    run = _run(admin).json()
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200
    return {"a": a, "b": b}


def test_staff_cost_equals_payroll_summary(admin, approved):
    s = admin.get("/api/payroll/reports/summary?year=2026").json()
    assert [x["month"] for x in s] == [11]
    s = s[0]
    out = _pnl(admin)
    staff = _by_code(out["staff"])
    assert [x["code"] for x in out["staff"]] == ["salaries", "employer_statutory"]
    assert D(staff["salaries"]) == D(s["gross"])
    assert D(staff["employer_statutory"]) == D(s["employer_nssf"]) + D(s["employer_levy"])
    assert (D(staff["salaries"]) + D(staff["employer_statutory"])
            == D(s["gross"]) + D(s["employer_nssf"]) + D(s["employer_levy"]))
    assert D(out["costs_total"]) == D(staff["salaries"]) + D(staff["employer_statutory"])
    assert D(out["net"]) == D(21000) - D(out["costs_total"])
    # another month has no payroll
    assert _pnl(admin, DEC)["staff"] == []


def test_draft_run_is_not_a_cost(admin, billed):
    _emp(admin)
    assert _run(admin).status_code == 201  # left as a draft
    assert _pnl(admin)["staff"] == []


def test_property_filter_adds_up(admin, billed, approved):
    p2, (u2,) = _property(admin, "Amani Court", ("1A",))
    _enrol(admin, u2, full_name="Mary Achieng", email="mary@x.com", phone="0711000111",
           monthly_rent="8000", deposit_amount="8000")
    make_expense(admin, category="repairs", amount="1500", property_id=billed["property"])
    make_expense(admin, category="supplies", amount="500", property_id=p2)
    make_expense(admin, category="utilities", amount="300")  # company level
    whole = _pnl(admin)
    one = _pnl(admin, f"{NOV}&property_id={billed['property']}")
    two = _pnl(admin, f"{NOV}&property_id={p2}")
    head = D(whole["net"]) - D(one["net"]) - D(two["net"])
    assert _by_code(one["expenses"]) == {"repairs": "1500.00"}
    assert _by_code(two["expenses"]) == {"supplies": "500.00"}
    assert _by_code(one["income"]) == {"rent": "20000.00", "water": "1000.00"}
    assert _by_code(two["income"]) == {"rent": "8000.00"}  # its own tenancy, no water
    assert two["staff"] == []
    assert D(whole["income_total"]) == D(one["income_total"]) + D(two["income_total"])
    # head office = the company-level expense and the head-office employee, only
    by_prop = admin.get("/api/payroll/reports/by-property?year=2026&month=11").json()
    ho = next(x for x in by_prop if x["property_id"] is None)
    ho_cost = D(ho["gross"]) + D(ho["employer_nssf"]) + D(ho["employer_levy"])
    assert head == -(D(300) + ho_cost)
    # the property's own staff are in its report, not head office's
    anne = next(x for x in by_prop if x["property_id"] == billed["property"])
    assert D(_by_code(one["staff"])["salaries"]) == D(anne["gross"])
    r = admin.get(f"/api/reports/profit-loss?{NOV}&property_id=999999")
    assert r.status_code == 404


def test_empty_company_is_all_zero(admin, world, owner_engine):
    _set_hr(owner_engine, world["company"], False)
    out = _pnl(admin)
    assert out["income"] == [] and out["expenses"] == [] and out["staff"] == []
    assert (out["income_total"], out["costs_total"], out["net"]) == ("0.00", "0.00", "0.00")
    assert out["margin_pct"] is None and out["warnings"] == []


def test_default_period_is_current_nairobi_month(admin, billed):
    out = admin.get("/api/reports/profit-loss").json()
    assert out["date_from"] == "2026-11-01" and out["date_to"] == "2026-11-30"
    assert out["income_total"] == "21000.00"


def test_warning_when_staff_costs_typed_and_payroll_exists(admin, world, approved, owner_engine):
    _set_hr(owner_engine, world["company"], False)
    make_expense(admin, category="staff_costs", amount="4000")
    assert _pnl(admin)["warnings"] == []  # HR off: nothing to double count
    _set_hr(owner_engine, world["company"], True)
    out = _pnl(admin)
    assert out["warnings"] == ["Staff costs were also typed as expenses in November 2026"]
    assert _pnl(admin, DEC)["warnings"] == []


def test_warning_follows_the_property_filter(admin, world, billed, approved, owner_engine):
    p2, _ = _property(admin, "Amani Court", ("1A",))
    _set_hr(owner_engine, world["company"], False)
    make_expense(admin, category="staff_costs", amount="4000", property_id=p2)
    _set_hr(owner_engine, world["company"], True)
    warn = ["Staff costs were also typed as expenses in November 2026"]
    assert _pnl(admin)["warnings"] == warn
    # the typed expense is Amani's and the payroll is Elim's: neither property double counts
    assert _pnl(admin, f"{NOV}&property_id={billed['property']}")["warnings"] == []
    assert _pnl(admin, f"{NOV}&property_id={p2}")["warnings"] == []


def test_invoice_issued_and_voided_in_the_same_month_leaves_no_income(admin, billed):
    r = admin.post(f"/api/invoices/{billed['invoice_id']}/void", json={"reason": "Wrong"})
    assert r.status_code == 200, r.text  # same clock month as the issue
    out = _pnl(admin)
    assert _by_code(out["income"]) == {"water": "1000.00"}  # rent billed and given back
    assert [x["code"] for x in out["income"]] == ["water"]


def test_loss_is_labelled_and_margin_hidden_without_income(admin, billed):
    make_expense(admin, category="repairs", amount="22200")
    out = _pnl(admin)
    assert out["net"] == "-1200.00" and out["margin_pct"] == "-5.71"
    r = admin.get(f"/api/reports/profit-loss?{NOV}&format=csv")
    assert ["total", "net", "Net loss", "-1200.00"] in [x.split(",") for x in r.text.splitlines()]
    body = _pdf_text(admin.get(f"/api/reports/profit-loss?{NOV}&format=pdf").content)
    assert "Net loss" in body and "\\(1,200.00\\)" in body and "Total income" in body
    CLOCK["today"] = date(2026, 12, 3)
    admin.post(f"/api/invoices/{billed['invoice_id']}/void", json={"reason": "Wrong"})
    dec = admin.get(f"/api/reports/profit-loss?{DEC}&format=pdf").content
    assert "Margin: not shown" in _pdf_text(dec)


def test_invalid_period(admin):
    for q in ("date_from=2026-12-01&date_to=2026-11-01", "date_from=2025-01-01&date_to=2026-02-04"):
        r = admin.get(f"/api/reports/profit-loss?{q}")
        assert (r.status_code, r.json()) == (422, {"detail": "invalid_period"}), q
    r = admin.get("/api/reports/profit-loss?date_from=2026-01-01&date_to=2026-12-31")
    assert r.status_code == 200  # 365 days


def test_pdf_and_csv(admin, billed):
    make_expense(admin, category="repairs", amount="1500")
    r = admin.get(f"/api/reports/profit-loss?{NOV}&format=pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert "profit-loss-" in r.headers["content-disposition"]
    body = _pdf_text(r.content)
    assert "Profit and loss" in body and "Net profit" in body
    assert "21,000.00" in body and "19,500.00" in body
    r = admin.get(f"/api/reports/profit-loss?{NOV}&format=csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = [line.split(",") for line in r.text.strip().splitlines()]
    assert rows[0] == ["section", "code", "label", "amount"]
    assert ["income", "rent", "Rent", "20000.00"] in rows
    assert ["costs", "repairs", "Repairs", "1500.00"] in rows
    assert ["total", "income_total", "Total income", "21000.00"] in rows
    assert ["total", "costs_total", "Total costs", "1500.00"] in rows
    assert ["total", "net", "Net profit", "19500.00"] in rows


def test_needs_reports_view(admin, world, client):
    staff = as_user(client, "staff@acme.co.ke")
    assert staff.get("/api/reports/profit-loss").status_code == 200  # Staff role has reports.view
    r = admin.post("/api/roles", json={"name": "Nobody"})
    role_id = next(x["id"] for x in r.json()["roles"] if x["name"] == "Nobody")
    assert admin.put("/api/roles/permissions", json={"roles": [
        {"id": role_id, "permissions": ["tenants.view"]}]}).status_code == 200
    assert admin.put(f"/api/staff/{world['staff_m']}/role", json={"role_id": role_id}
                     ).status_code == 204
    staff = as_user(client, "staff@acme.co.ke")
    assert staff.get("/api/reports/profit-loss").status_code == 403
