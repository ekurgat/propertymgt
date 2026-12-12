"""Reports added for the owner's report list: tenant register, rent roll, deposits, executive
summary, statement of account; and the shared PDF renderer (format=pdf on every report)."""

import csv
import io
import re
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.reports import pdf
from tests import test_payments as tp
from tests.test_payments import CLOCK, _enrol, _pay

co = tp.co
fixed_today = tp.fixed_today

# CLOCK today is 2026-10-01. `co`: Elim Springs with 508 (Steve, account 0015080106), 509
# (Jane, A1001), both from 1 Oct at 19000 (move-in invoice: one month's rent, no deposit),
# and 510 vacant (asking rent 19000).


@pytest.fixture
def captured(monkeypatch):
    """Records each pdf.Report rendered (and still renders it)."""
    seen: list[pdf.Report] = []
    real = pdf.render

    def spy(report, **kw):
        seen.append(report)
        return real(report, **kw)

    monkeypatch.setattr(pdf, "render", spy)
    return seen


def _assert_pdf(r, name: str):
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"] == f'inline; filename="{name}-2026-10-01.pdf"'


def _csv(r) -> list[list[str]]:
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    return list(csv.reader(io.StringIO(r.text)))


def _deposit_tenant(client, co, amount_paid="15000"):
    """Mary in 510 with a 10000 deposit (move-in invoice: deposit 10000 + rent 19000)."""
    mary = _enrol(client, co["units"][2], full_name="Mary Atieno", email="mary@x.com",
                  deposit_amount="10000")
    if amount_paid:
        assert _pay(client, mary["tenancy_id"], amount_paid, ref="DEP1").status_code == 201
    return mary


# ------------------------------------------------------------------ tenant register

def test_tenant_register(client, co, owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("insert into tenants (company_id, full_name, phone) "
                       "values (:c, 'Zed Without Tenancy', '0700')"), {"c": co["company"]})
        c.execute(text("update tenancies set status = 'ended', end_date = '2026-10-31' "
                       "where id = :t"), {"t": co["jane"]["tenancy_id"]})
    _pay(client, co["steve"]["tenancy_id"], "4000")

    rows = client.get("/api/reports/tenant-register").json()
    assert [r["tenant_name"] for r in rows] == ["Stephen Kosgey"]  # default: active
    assert rows[0] == {
        "tenant_id": co["steve"]["tenant_id"], "tenant_name": "Stephen Kosgey", "phone": None,
        "email": "steve@x.com", "id_number": None, "vehicles": "", "tenancy_id": co["steve"]["tenancy_id"],
        "account_number": "0015080106", "property_id": co["property"],
        "property_name": "Elim Springs", "unit_id": co["units"][0], "unit_label": "508",
        "start_date": "2026-10-01", "end_date": None, "monthly_rent": "19000.00",
        "deposit_amount": "0.00", "status": "active", "balance": "15000.00"}
    ended = client.get("/api/reports/tenant-register?status=ended").json()
    assert [(r["tenant_name"], r["status"], r["end_date"]) for r in ended] == [
        ("Jane Wanjiku", "ended", "2026-10-31")]
    every = client.get("/api/reports/tenant-register?status=all").json()
    assert [(r["unit_label"], r["status"]) for r in every] == [
        ("508", "active"), ("509", "ended"), (None, "none")]
    assert every[-1]["tenancy_id"] is None and every[-1]["balance"] == "0.00"
    assert every[-1]["phone"] == "0700"
    assert client.get("/api/reports/tenant-register?status=bogus").status_code == 422

    table = _csv(client.get("/api/reports/tenant-register?status=all&format=csv"))
    assert table[0][:3] == ["tenant_id", "tenant_name", "phone"]
    assert table[0][-1] == "balance" and len(table) == 4


def test_tenant_register_pdf(client, co, captured):
    _assert_pdf(client.get("/api/reports/tenant-register?format=pdf"), "tenant-register")
    rep = captured[-1]
    assert (rep.company_name, rep.title) == ("Palasy Ltd", "Tenant register")
    table = rep.blocks[0]
    assert [r[0] for r in table.rows] == ["Stephen Kosgey", "Jane Wanjiku"]
    cols = [c.field for c in table.columns]
    assert table.totals[cols.index("monthly_rent")] == "38,000.00"
    assert table.totals[cols.index("balance")] == "38,000.00"
    assert table.totals[0] == "Total"


# ------------------------------------------------------------------ rent roll

def test_rent_roll(client, co, owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("insert into tenancy_charges (company_id, tenancy_id, category, name, "
                       "amount) values (:c, :t, 'service_charge', 'Service charge', 800), "
                       "(:c, :t, 'garbage', 'Garbage', 200)"),
                  {"c": co["company"], "t": co["steve"]["tenancy_id"]})
        archived = c.execute(text(
            "insert into units (company_id, property_id, label, unit_type, default_rent, "
            "is_active) values (:c, :p, '999', 'shop', 1, false) returning id"),
            {"c": co["company"], "p": co["property"]}).scalar_one()
    other = client.post("/api/properties", json={"name": "Amani Court"}).json()["id"]
    client.post(f"/api/properties/{other}/units",
                json={"label": "A1", "unit_type": "studio", "default_rent": "8000"})

    rows = client.get("/api/reports/rent-roll").json()
    assert [(r["property_name"], r["unit_label"]) for r in rows] == [
        ("Amani Court", "A1"), ("Elim Springs", "508"), ("Elim Springs", "509"),
        ("Elim Springs", "510")]
    assert archived not in {r["unit_id"] for r in rows}
    steve = rows[1]
    assert steve == {
        "property_id": co["property"], "property_name": "Elim Springs",
        "unit_id": co["units"][0], "unit_label": "508", "unit_type": "two_bedroom",
        "occupied": True, "tenant_id": co["steve"]["tenant_id"],
        "tenant_name": "Stephen Kosgey", "account_number": "0015080106",
        "start_date": "2026-10-01", "monthly_rent": "19000.00", "recurring_charges": "1000.00",
        "expected_monthly": "20000.00", "default_rent": "19000.00", "balance": "19000.00"}
    vacant = rows[3]
    assert (vacant["occupied"], vacant["tenant_id"], vacant["monthly_rent"],
            vacant["expected_monthly"], vacant["default_rent"], vacant["balance"]) == (
        False, None, "0.00", "0.00", "19000.00", "0.00")
    only = client.get(f"/api/reports/rent-roll?property_id={other}").json()
    assert [r["unit_label"] for r in only] == ["A1"]
    table = _csv(client.get("/api/reports/rent-roll?format=csv"))
    assert table[0] == ["property_id", "property_name", "unit_id", "unit_label", "unit_type",
                        "occupied", "tenant_id", "tenant_name", "account_number", "start_date",
                        "monthly_rent", "recurring_charges", "expected_monthly",
                        "default_rent", "balance"]


def test_rent_roll_pdf_totals_and_vacant_potential(client, co, captured):
    _assert_pdf(client.get("/api/reports/rent-roll?format=pdf"), "rent-roll")
    rep = captured[-1]
    table = rep.blocks[0]
    cols = [c.field for c in table.columns]
    assert table.totals[cols.index("monthly_rent")] == "38,000.00"
    assert table.totals[cols.index("expected_monthly")] == "38,000.00"
    assert table.totals[cols.index("balance")] == "38,000.00"
    assert any("Vacant-unit potential (asking rent): KSh 19,000.00" in s for s in rep.subtitle)
    assert len(table.columns) > 7  # landscape


# ------------------------------------------------------------------ deposits

def test_deposits_report(client, co, captured):
    mary = _deposit_tenant(client, co)  # paid 15000: the deposit first, then 5000 of rent
    rows = client.get("/api/reports/deposits").json()
    assert rows == [{
        "tenancy_id": mary["tenancy_id"], "tenant_id": mary["tenant_id"],
        "tenant_name": "Mary Atieno", "account_number": mary["account_number"],
        "property_name": "Elim Springs", "unit_label": "510", "status": "active",
        "deposit_required": "10000.00", "deposit_paid": "10000.00",
        "deposit_outstanding": "0.00", "deposit_applied": "0.00", "deposit_refunded": "0.00",
        "deposit_held": "10000.00"}]  # Steve and Jane have no deposit: not listed

    r = client.post(f"/api/tenancies/{mary['tenancy_id']}/apply-deposit", json={"amount": "3000"})
    assert r.status_code == 201, r.text
    row = client.get("/api/reports/deposits?status=active").json()[0]
    assert (row["deposit_paid"], row["deposit_applied"], row["deposit_held"]) == (
        "10000.00", "3000.00", "7000.00")
    page = client.get(f"/api/tenants/{mary['tenant_id']}").json()["tenancies"][0]
    assert page["deposit_held"] == row["deposit_held"]  # agrees with the tenant page
    assert client.get("/api/reports/deposits?status=ended").json() == []

    _assert_pdf(client.get("/api/reports/deposits?format=pdf"), "deposits")
    table = captured[-1].blocks[0]
    cols = [c.field for c in table.columns]
    assert table.totals[cols.index("deposit_held")] == "7,000.00"
    assert table.totals[cols.index("deposit_required")] == "10,000.00"


def test_deposit_partly_paid_and_outstanding(client, co):
    mary = _deposit_tenant(client, co, amount_paid="4000")
    row = client.get("/api/reports/deposits").json()[0]
    assert (row["deposit_paid"], row["deposit_outstanding"], row["deposit_held"]) == (
        "4000.00", "6000.00", "4000.00")
    arrears = {r["tenancy_id"]: r for r in client.get("/api/reports/arrears").json()}
    assert arrears[mary["tenancy_id"]]["deposit_outstanding"] == row["deposit_outstanding"]


def test_deposit_applied_at_move_out_and_refunded(client, co):
    """The whole deposit held is applied at move-out and the excess credit refunded: the
    refunded part is reported as refunded, the rest as applied; nothing held."""
    mary = _deposit_tenant(client, co, amount_paid="29000")  # everything paid
    tid = mary["tenancy_id"]
    end = client.post(f"/api/tenancies/{tid}/end",
                      json={"end_date": "2026-10-31", "apply_deposit": True})
    assert end.status_code == 200, end.text
    assert end.json()["tenancy"]["balance"] == "-10000.00"
    r = client.post(f"/api/tenancies/{tid}/refund", json={"amount": "6000", "reason": "part"})
    assert r.status_code == 201, r.text
    row = client.get("/api/reports/deposits?status=ended").json()[0]
    assert (row["status"], row["deposit_paid"], row["deposit_applied"],
            row["deposit_refunded"], row["deposit_held"]) == (
        "ended", "10000.00", "4000.00", "6000.00", "0.00")


def test_imported_deposit_held(client, co, owner_engine):
    t = co["jane"]["tenancy_id"]
    with owner_engine.begin() as c:
        c.execute(text(
            "insert into ledger_entries (company_id, tenancy_id, entry_date, entry_type, "
            "category, amount) values (:c, :t, '2026-10-01', 'deposit_held', 'deposit', 5000), "
            "(:c, :t, '2026-10-01', 'deposit_held', 'deposit_paid', -5000)"),
            {"c": co["company"], "t": t})
    row = client.get("/api/reports/deposits").json()[0]
    assert (row["tenancy_id"], row["deposit_required"], row["deposit_paid"],
            row["deposit_outstanding"], row["deposit_held"]) == (
        t, "0.00", "5000.00", "0.00", "5000.00")


# ------------------------------------------------------------------ executive summary

def test_executive_summary(client, co, captured):
    _pay(client, co["steve"]["tenancy_id"], "19000", paid_at="2026-10-01T09:00:00")
    _pay(client, co["jane"]["tenancy_id"], "1000", paid_at="2026-10-01T09:00:00")
    client.post("/api/maintenance", json={
        "property_id": co["property"], "kind": "maintenance", "category": "plumbing",
        "priority": "urgent", "title": "Burst pipe"})
    ex = client.get("/api/reports/executive").json()
    assert set(ex) == {"as_at", "portfolio", "properties", "collections_by_month"}
    assert ex["as_at"] == "2026-10-01"
    assert ex["portfolio"] == {
        "properties": 1, "units": 3, "occupied": 2, "vacant": 1, "occupancy_rate": "66.67",
        "expected_monthly": "38000.00", "billed_this_month": "38000.00",
        "collected_this_month": "20000.00", "collection_rate": "52.63",
        "arrears_total": "18000.00", "arrears_90_plus": "0.00", "deposits_held": "0.00",
        "open_maintenance": 1, "urgent_maintenance": 1}
    assert ex["properties"] == [{
        "property_id": co["property"], "property_name": "Elim Springs", "units": 3,
        "occupied": 2, "occupancy_rate": "66.67", "expected_monthly": "38000.00",
        "billed_this_month": "38000.00", "collected_this_month": "20000.00",
        "arrears": "18000.00"}]
    dash = client.get("/api/dashboard").json()
    assert ex["collections_by_month"] == dash["collections_by_month"]
    assert dash["arrears_total"] == ex["portfolio"]["arrears_total"]
    assert dash["open_maintenance"] == 1

    _assert_pdf(client.get("/api/reports/executive?format=pdf"), "executive")
    rep = captured[-1]
    kpis, props, months = rep.blocks
    assert isinstance(kpis, pdf.Kpis) and ("Collection rate", "52.63%") in kpis.items
    assert props.totals[-1] == "18,000.00" and len(props.rows) == 1
    assert len(months.rows) == 6 and months.totals[1] == "38,000.00"
    table = _csv(client.get("/api/reports/executive?format=csv"))
    assert table[0][:2] == ["property_id", "property_name"] and len(table) == 2


def test_executive_collection_rate_null_when_nothing_billed(client, co, owner_engine):
    CLOCK["today"] = date(2026, 12, 15)  # no December invoices
    p = client.get("/api/reports/executive").json()["portfolio"]
    assert p["billed_this_month"] == "0.00" and p["collection_rate"] is None


# ------------------------------------------------------------------ existing reports: pdf

def test_existing_reports_pdf_with_totals(client, co, captured):
    _pay(client, co["steve"]["tenancy_id"], "4000")
    _assert_pdf(client.get("/api/reports/arrears?format=pdf"), "arrears")
    arrears = captured[-1].blocks[0]
    cols = [c.field for c in arrears.columns]
    assert arrears.totals[cols.index("balance")] == "34,000.00"
    assert arrears.totals[cols.index("days_0_30")] == "34,000.00"
    assert len(arrears.columns) > 7
    assert captured[-1].title == "Tenant arrears and ageing"

    _assert_pdf(client.get("/api/reports/collections?format=pdf"), "collections")
    coll = captured[-1].blocks[0]
    assert coll.totals[2:] == ["38,000.00", "4,000.00"]
    assert captured[-1].subtitle == ["May 2026 to Oct 2026"]

    _assert_pdf(client.get("/api/reports/occupancy?format=pdf"), "occupancy")
    occ = captured[-1].blocks[0]
    assert occ.totals == ["Total", "3", "2", "1", "66.67%"]
    # JSON and CSV unchanged
    assert client.get("/api/reports/occupancy").json()[0]["occupancy_rate"] == "66.67"
    assert _csv(client.get("/api/reports/occupancy?format=csv"))[0][0] == "property_id"
    assert client.get("/api/reports/occupancy?format=xml").status_code == 422


def test_empty_report_pdf_is_valid(client, co, captured):
    _assert_pdf(client.get("/api/reports/deposits?format=pdf"), "deposits")
    table = captured[-1].blocks[0]
    assert table.rows == [] and table.totals[0] == "Total"
    # rendered with a single "No records" row (A4 portrait/landscape both fine)
    out = pdf.render(pdf.Report("X", "Empty", ["As at"], [table]))
    assert out.startswith(b"%PDF")


def test_landscape_only_for_wide_tables():
    narrow = pdf.Table([pdf.Col("a", "A")] * 7, [["x"] * 7])
    wide = pdf.Table([pdf.Col("a", "A")] * 8, [["x"] * 8])
    assert b"/MediaBox [ 0 0 595.2756 841.8898 ]" in pdf.render(pdf.Report("C", "T", [], [narrow]))
    assert b"/MediaBox [ 0 0 841.8898 595.2756 ]" in pdf.render(pdf.Report("C", "T", [], [wide]))


def test_many_rows_paginate_with_page_count():
    rows = [[str(i)] for i in range(400)]
    out = pdf.render(pdf.Report("C", "T", [], [pdf.Table([pdf.Col("n", "N", "int")], rows)]))
    assert int(re.search(rb"/Count (\d+)", out).group(1)) > 5


# ------------------------------------------------------------------ statement of account

def test_statement_json_and_pdf(client, co):
    t = co["steve"]["tenancy_id"]
    _pay(client, t, "5000", paid_at="2026-10-05T10:00:00")
    CLOCK["today"] = date(2026, 10, 20)
    _pay(client, t, "3000", paid_at="2026-10-20T10:00:00")
    ledger = client.get(f"/api/tenancies/{t}/ledger").json()

    full = client.get(f"/api/tenancies/{t}/statement").json()
    assert full[0] == {"id": 0, "entry_date": ledger[0]["entry_date"],
                       "entry_type": "balance_bf", "category": "balance_bf", "amount": "0.00",
                       "description": "Opening balance", "invoice_id": None,
                       "payment_id": None, "balance": "0.00",
                       "penalty_id": None, "penalty_waived": False}
    assert full[1:] == ledger

    part = client.get(f"/api/tenancies/{t}/statement?from=2026-10-10&to=2026-10-31").json()
    assert part[0]["entry_date"] == "2026-10-10"
    assert part[0]["balance"] == part[0]["amount"] == "14000.00"  # 19000 − 5000
    assert [(e["amount"], e["balance"]) for e in part[1:]] == [("-3000.00", "11000.00")]
    r = client.get(f"/api/tenancies/{t}/statement?from=2026-11-01&to=2026-10-01")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_date_range"})

    r = client.get(f"/api/tenancies/{t}/statement?from=2026-10-10&format=pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"] == (
        'inline; filename="statement-0015080106-2026-10-20.pdf"')
    assert client.get(f"/api/tenancies/{t}/statement?format=csv").status_code == 422
    assert client.get("/api/tenancies/999999/statement").status_code == 404


def test_reports_require_staff(client):
    for path in ("/api/reports/tenant-register", "/api/reports/rent-roll",
                 "/api/reports/deposits", "/api/reports/executive",
                 "/api/reports/maintenance", "/api/tenancies/1/statement"):
        assert client.get(path).status_code in (401, 403)


# --- late penalties count as billed -------------------------------------------------------

from datetime import timedelta

from app import clock
from tests import test_penalties as tpen

acme = tpen.acme


def test_penalty_counts_as_billed_in_its_month(client, acme, monkeypatch):
    # test_penalties' helpers drive their own CLOCK; point the app clock at it
    monkeypatch.setattr(clock, "today", lambda: tpen.CLOCK["today"])
    tid = tpen._enrol(client, acme, 0)
    tpen._run(client)

    def nov_billed():
        r = client.get("/api/reports/collections?from=2026-11-01&to=2026-11-30")
        assert r.status_code == 200, r.text
        (row,) = [x for x in r.json() if x["property_id"] == acme["property"]]
        return Decimal(row["billed"])

    base = nov_billed()
    assert base == Decimal("19000.00")
    tpen._apply(acme, tpen.NOV_DUE + timedelta(days=1))  # penalty 1900 dated Nov 7
    assert nov_billed() == base + Decimal(1900)
    dash = client.get("/api/dashboard").json()
    assert Decimal(dash["billed_this_month"]) == base + Decimal(1900)
    tpen.CLOCK["today"] = date(2026, 11, 20)
    tpen._waive(acme, client.get(f"/api/tenancies/{tid}/ledger").json()[-1]["invoice_id"])
    assert nov_billed() == base


def _billed(client, acme, first, last):
    r = client.get(f"/api/reports/collections?from={first}&to={last}")
    assert r.status_code == 200, r.text
    rows = [x for x in r.json() if x["property_id"] == acme["property"]]
    return Decimal(rows[0]["billed"]) if rows else Decimal(0)


def test_penalty_waived_next_month_leaves_both_months_clean(client, acme, monkeypatch):
    monkeypatch.setattr(tpen, "CLOCK", {"today": date(2026, 10, 1)})
    monkeypatch.setattr(clock, "today", lambda: tpen.CLOCK["today"])
    tid = tpen._enrol(client, acme, 0)
    inv = tpen._run(client)[tid]
    tpen._apply(acme, tpen.NOV_DUE + timedelta(days=1))  # penalty 1900 charged Nov 7
    assert _billed(client, acme, "2026-11-01", "2026-11-30") == Decimal("20900.00")
    tpen.CLOCK["today"] = date(2026, 12, 3)
    tpen._waive(acme, inv["id"])  # waived Dec 3
    assert _billed(client, acme, "2026-11-01", "2026-11-30") == Decimal("19000.00")
    assert _billed(client, acme, "2026-12-01", "2026-12-31") == Decimal(0)
    assert _billed(client, acme, "2026-11-01", "2026-12-31") == Decimal("19000.00")
    dash = client.get("/api/dashboard").json()
    assert Decimal(dash["billed_this_month"]) == Decimal(0)


def test_voided_invoice_penalty_not_billed(client, acme, monkeypatch):
    monkeypatch.setattr(tpen, "CLOCK", {"today": date(2026, 10, 1)})
    monkeypatch.setattr(clock, "today", lambda: tpen.CLOCK["today"])
    tid = tpen._enrol(client, acme, 0)
    inv = tpen._run(client)[tid]
    tpen._apply(acme, tpen.NOV_DUE + timedelta(days=1))
    tpen.CLOCK["today"] = date(2026, 12, 2)
    r = client.post(f"/api/invoices/{inv['id']}/void", json={"reason": "Billed twice"})
    assert r.status_code == 200, r.text
    assert _billed(client, acme, "2026-11-01", "2026-11-30") == Decimal(0)
    assert _billed(client, acme, "2026-12-01", "2026-12-31") == Decimal(0)


# ------------------------------------------------------------------ property filter

def test_reports_filter_by_property(client, co, captured):
    """Every report takes ?property_id: rows and totals narrow to that property."""
    _pay(client, co["steve"]["tenancy_id"], "19000", paid_at="2026-10-01T09:00:00")
    other = client.post("/api/properties", json={"name": "Amani Court"}).json()["id"]
    client.post(f"/api/properties/{other}/units",
                json={"label": "A1", "unit_type": "studio", "default_rent": "8000"})
    for body in ({"property_id": other, "kind": "maintenance", "category": "plumbing",
                  "priority": "urgent", "title": "Leak at Amani"},
                 {"property_id": co["property"], "kind": "complaint", "category": "noise",
                  "priority": "normal", "title": "Noise at Elim"}):
        r = client.post("/api/maintenance", json=body)
        assert r.status_code == 201, r.text
    elim, amani = f"property_id={co['property']}", f"property_id={other}"

    def get(path, q):
        r = client.get(f"/api/reports/{path}{'&' if '?' in path else '?'}{q}")
        assert r.status_code == 200, r.text
        return r.json()

    for path in ("arrears", "tenant-register?status=all", "deposits", "rent-roll"):
        everything = client.get(f"/api/reports/{path}").json()
        assert get(path, elim) == [r for r in everything
                                   if r.get("property_name") == "Elim Springs"], path
        assert [r for r in get(path, amani) if r.get("tenant_name")] == [], path
    assert {r["property_name"] for r in get("collections", elim)} == {"Elim Springs"}
    assert {(r["property_name"], r["billed"], r["collected"])
            for r in get("collections", amani)} == {("Amani Court", "0.00", "0.00")}
    assert [r["property_name"] for r in get("occupancy", amani)] == ["Amani Court"]
    span = "maintenance?from=2020-01-01&to=2099-12-31"  # created_at is the real clock
    assert [r["title"] for r in get(span, amani)] == ["Leak at Amani"]
    assert [r["title"] for r in get(span, elim)] == ["Noise at Elim"]

    whole = client.get("/api/reports/executive").json()["portfolio"]
    one = get("executive", elim)
    assert [p["property_name"] for p in one["properties"]] == ["Elim Springs"]
    assert (one["portfolio"]["properties"], one["portfolio"]["units"]) == (1, 3)
    assert (whole["properties"], whole["units"]) == (2, 4)
    assert one["portfolio"]["collected_this_month"] == "19000.00"
    assert (one["portfolio"]["open_maintenance"], one["portfolio"]["urgent_maintenance"]) == (1, 0)
    empty = get("executive", amani)["portfolio"]
    assert (empty["units"], empty["occupied"], empty["collected_this_month"],
            empty["arrears_total"], empty["collection_rate"]) == (1, 0, "0.00", "0.00", None)
    assert (empty["open_maintenance"], empty["urgent_maintenance"]) == (1, 1)

    _assert_pdf(client.get(f"/api/reports/arrears?{elim}&format=pdf"), "arrears")
    assert captured[-1].subtitle[0] == "Property: Elim Springs"
    _assert_pdf(client.get(f"/api/reports/executive?{amani}&format=pdf"), "executive")
    assert captured[-1].subtitle[0] == "Property: Amani Court"


def test_reports_unknown_property_404(client, co):
    for path in ("arrears", "collections", "occupancy", "tenant-register", "rent-roll",
                 "deposits", "maintenance", "executive"):
        r = client.get(f"/api/reports/{path}?property_id=999999")
        assert (r.status_code, r.json()["detail"]) == (404, "not_found"), path
