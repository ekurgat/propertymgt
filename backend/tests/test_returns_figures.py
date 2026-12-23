"""Month figures for statutory returns (HR stage 2, task 1)."""

from decimal import Decimal as D

import pytest
from sqlalchemy import text

from app.db import AppSession, set_context
from app.payroll.returns.figures import month_figures
from tests.factories import login
from tests.hr_helpers import hr_world
from tests.test_payroll_runs import _emp, _line, _run


@pytest.fixture
def world(owner_engine):
    return hr_world(owner_engine)


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


def _figures(world, year=2026, month=11):
    with AppSession() as db:
        set_context(db, company_id=world["company"], user_id=None)
        return month_figures(db, year, month)


def _approve(admin, kind="regular", add=None, items=()):
    """Create a run, optionally add employees (supplementary) and items, approve it."""
    run = _run(admin, kind=kind).json()
    for emp in add or ():
        assert admin.post(f"/api/payroll/runs/{run['id']}/lines",
                          json={"employee_id": emp}).status_code == 201
    detail = admin.get(f"/api/payroll/runs/{run['id']}").json()
    for emp, body in items:
        r = admin.post(f"/api/payroll/lines/{_line(detail, emp)['id']}/items", json=body)
        assert r.status_code == 201, r.text
    r = admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert r.status_code == 200, r.text
    return run


def test_none_without_approved_run(admin, world):
    assert _figures(world) is None
    _emp(admin)
    _run(admin)  # draft only
    assert _figures(world) is None


def test_sums_regular_and_supplementary_once_per_employee(admin, world):
    emp = _emp(admin)
    _approve(admin)
    _approve(admin, kind="supplementary", add=[emp],
             items=[(emp, {"kind": "earning", "name": "Bonus", "amount": "10000"})])
    fig = _figures(world)
    assert len(fig.rows) == 1
    row = fig.rows[0]
    with AppSession() as db:
        set_context(db, company_id=world["company"], user_id=None)
        lines = db.execute(text("select gross, taxable, paye from payroll_lines")).all()
        items = db.execute(text(
            "select code, sum(amount) from payroll_line_items "
            "where code in ('NSSF','SHIF','LEVY','NSSF_ER','LEVY_ER') group by code")).all()
    assert len(lines) == 2
    assert row.gross == sum(ln.gross for ln in lines)
    assert row.taxable == sum(ln.taxable for ln in lines)
    assert row.paye == sum(ln.paye for ln in lines)
    by_code = dict(items)
    assert (row.nssf, row.shif, row.levy) == (by_code["NSSF"], by_code["SHIF"], by_code["LEVY"])
    assert (row.employer_nssf, row.employer_levy) == (by_code["NSSF_ER"], by_code["LEVY_ER"])
    assert row.basic == D("30000") and row.base == D("40000")
    assert row.personal_relief > 0
    assert (fig.year, fig.month, fig.has_draft) == (2026, 11, False)
    assert fig.last_approved_at is not None and fig.rate_id is not None


def test_base_excludes_non_taxable_earnings(admin, world):
    emp = _emp(admin, amount="30000.50")
    _run(admin)
    run = admin.get("/api/payroll/runs").json()[0]
    detail = admin.get(f"/api/payroll/runs/{run['id']}").json()
    r = admin.post(f"/api/payroll/lines/{_line(detail, emp)['id']}/items",
                   json={"kind": "earning", "name": "Mileage", "amount": "2000",
                         "taxable": False})
    assert r.status_code == 201, r.text
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200
    row = _figures(world).rows[0]
    with AppSession() as db:
        set_context(db, company_id=world["company"], user_id=None)
        rounding = db.execute(text(
            "select coalesce(sum(amount), 0) from payroll_line_items "
            "where code = 'ROUNDING' and kind = 'earning'")).scalar_one()
    assert row.base == row.basic
    assert row.gross - row.base == D("2000") + rounding


def test_skipped_line_and_draft_run_ignored_and_has_draft_true(admin, world):
    kept, skipped = _emp(admin), _emp(admin, full_name="Skipped Sam")
    run = _run(admin).json()
    detail = admin.get(f"/api/payroll/runs/{run['id']}").json()
    assert admin.patch(f"/api/payroll/lines/{_line(detail, skipped)['id']}",
                       json={"skipped": True}).status_code == 200
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200
    before = _figures(world)
    assert [r.employee_id for r in before.rows] == [kept]
    assert before.has_draft is False

    sup = _run(admin, kind="supplementary").json()
    admin.post(f"/api/payroll/runs/{sup['id']}/lines", json={"employee_id": kept})
    line = admin.get(f"/api/payroll/runs/{sup['id']}").json()["lines"][0]
    admin.post(f"/api/payroll/lines/{line['id']}/items",
               json={"kind": "earning", "name": "Bonus", "amount": "5000"})
    after = _figures(world)
    assert after.has_draft is True
    assert after.rows == before.rows


def test_identity_from_latest_approved_run(admin, world, owner_engine):
    emp = _emp(admin, full_name="Old Name", kra_pin="A000000001B")
    _approve(admin)
    with owner_engine.begin() as c:
        c.execute(text("update employees set full_name = 'New Name', kra_pin = 'A000000002C' where id = :i"), {"i": emp})
    assert _figures(world).rows[0].full_name == "Old Name"
    _approve(admin, kind="supplementary", add=[emp],
             items=[(emp, {"kind": "earning", "name": "Bonus", "amount": "10000"})])
    row = _figures(world).rows[0]
    assert (row.full_name, row.kra_pin) == ("New Name", "A000000002C")


def test_month_figures_for_one_employee_matches_the_full_run(admin, world):
    a = _emp(admin, full_name="Anne")
    b = _emp(admin, full_name="Bob", amount="50000")
    _approve(admin, items=[(a, {"kind": "earning", "name": "Bonus", "amount": "3000"})])
    full = _figures(world)
    with AppSession() as db:
        set_context(db, company_id=world["company"], user_id=None)
        one = month_figures(db, 2026, 11, employee_id=b)
    assert [r.employee_id for r in full.rows] == [a, b]
    assert one.rows == tuple(r for r in full.rows if r.employee_id == b)
    assert (one.last_approved_at, one.has_draft, one.rate_id) == (
        full.last_approved_at, full.has_draft, full.rate_id)
