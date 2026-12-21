"""Payroll reports: summary, by property, open loans (HR stage 1, task 10)."""

from decimal import Decimal as D

import pytest
from sqlalchemy import text

from tests.factories import login
from tests.hr_helpers import as_user, hr_world
from tests.test_billing import _pdf_text
from tests.test_payroll_runs import _emp, _run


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


@pytest.fixture
def approved(admin, prop):
    a = _emp(admin, full_name="Anne At Sunrise", property_id=prop)
    b = _emp(admin, amount="60000", full_name="Bob Head Office")
    skipped = _emp(admin, full_name="Skipped Sam")
    assert admin.post(f"/api/hr/employees/{a}/loans", json={
        "kind": "loan", "principal": "10000", "instalment": "2000", "start_month": "2026-11-01",
        "opening_recovered": "1000"}).status_code == 201
    run = _run(admin).json()
    detail = admin.get(f"/api/payroll/runs/{run['id']}").json()
    sam = next(l for l in detail["lines"] if l["employee_id"] == skipped)
    assert admin.patch(f"/api/payroll/lines/{sam['id']}", json={"skipped": True}).status_code == 200
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200
    return {"a": a, "b": b, "run": admin.get(f"/api/payroll/runs/{run['id']}").json()}


FIGS = ("gross", "nssf", "shif", "levy", "paye", "other_deductions", "net", "employer_nssf",
        "employer_levy")


def test_summary_equals_run_totals(admin, approved):
    r = admin.get("/api/payroll/reports/summary?year=2026")
    assert r.status_code == 200, r.text
    rows = r.json()
    assert [x["month"] for x in rows] == [11]
    totals = approved["run"]["totals"]
    assert rows[0]["headcount"] == totals["headcount"] == 2
    for f in FIGS:
        assert rows[0][f] == totals[f], f
    assert admin.get("/api/payroll/reports/summary?year=2025").json() == []


def test_summary_adds_supplementary_and_ignores_drafts(admin, approved):
    sup = _run(admin, kind="supplementary").json()
    admin.post(f"/api/payroll/runs/{sup['id']}/lines", json={"employee_id": approved["a"]})
    line = admin.get(f"/api/payroll/runs/{sup['id']}").json()["lines"][0]
    admin.post(f"/api/payroll/lines/{line['id']}/items",
               json={"kind": "earning", "name": "Bonus", "amount": "1000"})
    before = admin.get("/api/payroll/reports/summary?year=2026").json()[0]
    assert before["headcount"] == 2  # draft supplementary does not count
    assert admin.post(f"/api/payroll/runs/{sup['id']}/approve").status_code == 200
    after = admin.get("/api/payroll/reports/summary?year=2026").json()[0]
    assert after["headcount"] == 2  # same two people, counted once
    assert D(after["gross"]) > D(before["gross"])
    sup_totals = admin.get(f"/api/payroll/runs/{sup['id']}").json()["totals"]
    assert D(after["net"]) == D(before["net"]) + D(sup_totals["net"])


def test_by_property_groups_unassigned_under_head_office(admin, approved, prop):
    r = admin.get("/api/payroll/reports/by-property?year=2026&month=11")
    assert r.status_code == 200, r.text
    rows = r.json()
    assert [(x["property"], x["property_id"], x["headcount"]) for x in rows] == [
        ("Sunrise", prop, 1), ("Head office", None, 1)]
    totals = approved["run"]["totals"]
    for f in FIGS:
        assert sum(D(x[f]) for x in rows) == D(totals[f]), f
    assert D(rows[1]["gross"]) == D("60000.35")  # 60,000 basic + 0.35 net-pay rounding
    assert admin.get("/api/payroll/reports/by-property?year=2026&month=10").json() == []


def test_open_loans(admin, approved):
    rows = admin.get("/api/payroll/reports/loans").json()
    assert len(rows) == 1
    row = rows[0]
    assert row["employee_name"] == "Anne At Sunrise" and row["kind"] == "loan"
    # 1,000 opening + this month's 2,000 instalment, recovered by the approved run
    assert row["recovered"] == "3000.00" and row["balance"] == "7000.00"


@pytest.mark.parametrize("path", ["/api/payroll/reports/summary?year=2026",
                                  "/api/payroll/reports/by-property?year=2026&month=11",
                                  "/api/payroll/reports/loans"])
def test_pdf_formats(admin, approved, path):
    r = admin.get(path + "&format=pdf" if "?" in path else path + "?format=pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    text_ = _pdf_text(r.content)
    assert "Acme" in text_


def test_summary_pdf_has_totals(admin, approved):
    t = approved["run"]["totals"]
    body = _pdf_text(admin.get("/api/payroll/reports/summary?year=2026&format=pdf").content)
    assert f"{D(t['gross']):,.2f}" in body


def test_reports_need_payroll_view(admin, client, world):
    staff = as_user(client, "staff@acme.co.ke")
    for p in ("summary?year=2026", "by-property?year=2026&month=11", "loans"):
        assert staff.get(f"/api/payroll/reports/{p}").status_code == 403
