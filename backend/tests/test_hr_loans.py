"""Loans and salary advances (app.hr.loans)."""

from decimal import Decimal

import pytest
from sqlalchemy import text

from app.db import AppSession, set_context
from app.hr import loans
from tests.factories import login
from tests.hr_helpers import as_user, employee_body, hr_world


@pytest.fixture
def world(owner_engine):
    return hr_world(owner_engine)


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


@pytest.fixture
def emp(admin):
    r = admin.post("/api/hr/employees", json=employee_body())
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _loan(c, emp, **kw):
    body = {"kind": "loan", "principal": "10000", "instalment": "3000", "start_month": "2026-03-01"}
    body.update(kw)
    return c.post(f"/api/hr/employees/{emp}/loans", json=body)


def _recover(owner_engine, company, emp, loan_id, amount, status="approved"):
    with owner_engine.begin() as c:
        run = c.execute(text("insert into payroll_runs (company_id, year, month, status, sequence) "
                             "values (:c, 2026, :m, :s, 1) returning id"),
                        {"c": company, "m": 3 + _recover.n, "s": status}).scalar_one()
        _recover.n += 1
        line = c.execute(text("insert into payroll_lines (company_id, run_id, employee_id) "
                              "values (:c, :r, :e) returning id"),
                         {"c": company, "r": run, "e": emp}).scalar_one()
        c.execute(text("insert into payroll_line_items (company_id, line_id, kind, code, name, "
                       "amount, source, loan_id) values (:c, :l, 'deduction', 'LOAN', 'Loan', "
                       ":a, 'loan', :x)"), {"c": company, "l": line, "a": amount, "x": loan_id})
    return run


_recover.n = 0


def _db(company):
    db = AppSession()
    set_context(db, company_id=company, user_id=None)
    return db


def _due(company, emp, year=2026, month=4):
    with _db(company) as db:
        return [(l.id, a) for l, a in loans.due_for(db, emp, year, month)]


@pytest.fixture(autouse=True)
def _reset():
    _recover.n = 0


def test_create_and_list(admin, emp):
    r = _loan(admin, emp)
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["principal"] == "10000.00" and j["instalment"] == "3000.00"
    assert j["recovered"] == "0.00" and j["balance"] == "10000.00" and j["status"] == "active"
    assert [x["id"] for x in admin.get(f"/api/hr/employees/{emp}/loans").json()] == [j["id"]]


def test_advance_forces_instalment_to_principal(admin, emp):
    j = _loan(admin, emp, kind="advance", instalment="100", principal="5000").json()
    assert j["instalment"] == "5000.00"
    j = _loan(admin, emp, kind="advance", instalment=None, principal="5000").json()
    assert j["instalment"] == "5000.00"


def test_validation(admin, emp):
    assert _loan(admin, emp, principal="0").status_code == 422
    assert _loan(admin, emp, instalment="0").status_code == 422
    r = _loan(admin, emp, instalment="10001")
    assert r.status_code == 422 and "instalment_exceeds_principal" in r.text
    r = _loan(admin, emp, instalment=None)
    assert r.status_code == 422 and "instalment_required" in r.text
    r = _loan(admin, emp, start_month="2026-03-15")
    assert r.status_code == 422 and "month_not_month_start" in r.text
    assert admin.get("/api/hr/employees/99999999/loans").status_code == 404
    assert _loan(admin, 99999999).status_code == 404


def test_exited_employee_rejected(admin, emp):
    assert admin.post(f"/api/hr/employees/{emp}/exit", json={"end_date": "2026-06-30"}).status_code == 200
    r = _loan(admin, emp)
    assert r.status_code == 409 and "employee_exited" in r.text


def test_due_is_instalment(admin, emp, world):
    _loan(admin, emp)
    assert [a for _, a in _due(world["company"], emp)] == [Decimal("3000.00")]


def test_due_capped_at_balance(admin, emp, owner_engine, world):
    lid = _loan(admin, emp).json()["id"]
    _recover(owner_engine, world["company"], emp, lid, 9000)
    assert [a for _, a in _due(world["company"], emp)] == [Decimal("1000.00")]
    j = admin.get(f"/api/hr/employees/{emp}/loans").json()[0]
    assert j["recovered"] == "9000.00" and j["balance"] == "1000.00"


def test_advance_due_in_full(admin, emp, world):
    _loan(admin, emp, kind="advance", principal="5000", instalment=None)
    assert [a for _, a in _due(world["company"], emp)] == [Decimal("5000.00")]


def test_future_start_not_due(admin, emp, world):
    _loan(admin, emp, start_month="2026-06-01")
    assert _due(world["company"], emp, 2026, 5) == []
    assert len(_due(world["company"], emp, 2026, 6)) == 1


def test_opening_recovered_counts(admin, emp, world):
    j = _loan(admin, emp, opening_recovered="9500").json()
    assert j["balance"] == "500.00" and j["recovered"] == "9500.00"
    assert [a for _, a in _due(world["company"], emp)] == [Decimal("500.00")]


def test_balance_excludes_draft_runs(admin, emp, owner_engine, world):
    lid = _loan(admin, emp).json()["id"]
    _recover(owner_engine, world["company"], emp, lid, 3000, status="draft")
    with _db(world["company"]) as db:
        assert loans.balance(db, lid) == Decimal("10000.00")
    assert admin.get(f"/api/hr/employees/{emp}/loans").json()[0]["balance"] == "10000.00"
    _recover(owner_engine, world["company"], emp, lid, 3000, status="paid")
    with _db(world["company"]) as db:
        assert loans.balance(db, lid) == Decimal("7000.00")


def test_settle_after_approval_clears(admin, emp, owner_engine, world):
    a = _loan(admin, emp, principal="6000").json()["id"]
    b = _loan(admin, emp).json()["id"]
    run = _recover(owner_engine, world["company"], emp, a, 6000)
    with owner_engine.begin() as c:
        c.execute(text("insert into payroll_line_items (company_id, line_id, kind, code, name, "
                       "amount, source, loan_id) select company_id, id, 'deduction', 'LOAN', 'L', "
                       "3000, 'loan', :b from payroll_lines where run_id = :r"), {"b": b, "r": run})
    with _db(world["company"]) as db:
        loans.settle_after_approval(db, run)
        db.commit()
    st = {x["id"]: x["status"] for x in admin.get(f"/api/hr/employees/{emp}/loans").json()}
    assert st == {a: "cleared", b: "active"}


def test_write_off(admin, emp, owner_engine, world, client):
    lid = _loan(admin, emp).json()["id"]
    r = admin.post(f"/api/hr/loans/{lid}/write-off")
    assert r.status_code == 200 and r.json()["status"] == "written_off", r.text
    assert _due(world["company"], emp) == []
    r = admin.post(f"/api/hr/loans/{lid}/write-off")
    assert r.status_code == 409 and "loan_not_active" in r.text
    with owner_engine.begin() as c:
        n = c.execute(text("select count(*) from audit_log where action in "
                           "('hr.loan.created','hr.loan.written_off')")).scalar_one()
    assert n == 2
    assert admin.post("/api/hr/loans/99999999/write-off").status_code == 404


def test_permissions(admin, emp, world):
    lid = _loan(admin, emp).json()["id"]
    staff = as_user(admin, "staff@acme.co.ke")
    assert staff.get(f"/api/hr/employees/{emp}/loans").status_code == 403
    assert _loan(staff, emp).status_code == 403
    assert staff.post(f"/api/hr/loans/{lid}/write-off").status_code == 403
