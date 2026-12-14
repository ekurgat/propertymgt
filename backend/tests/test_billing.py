"""Meter readings, billing runs, invoices, void and PDF (Task 3)."""

import base64
import re
import threading
import time
import zlib
from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text

from app import clock
from app.billing import runs, service
from app.db import AppSession, set_context
from app.emailer import ConsoleEmailSender, get_email_sender
from app.errors import DomainError
from app.main import app
from app.models import BillingRun
from tests.factories import add_membership, login, make_company, make_user

CLOCK = {"today": date(2026, 10, 1)}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    CLOCK["today"] = date(2026, 10, 1)
    monkeypatch.setattr(clock, "today", lambda: CLOCK["today"])


@pytest.fixture
def sender():
    s = ConsoleEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: s
    yield s
    app.dependency_overrides.pop(get_email_sender, None)


@pytest.fixture
def acme(owner_engine, client):
    """Company with water rate 180, property 'Elim Springs' and units 508, 509, 510."""
    with owner_engine.begin() as c:
        co = make_company(c, "Palasy Ltd")
        c.execute(text("update companies set water_rate = 180, paybill = '4131959', "
                       "token_paybill = '4576560', email = 'admin@palasy.co.ke' where id = :c"),
                  {"c": co})
        user = make_user(c, "a@palasy.co.ke")
        add_membership(c, co, user, "company_admin")
    login(client, "a@palasy.co.ke")
    pid = client.post("/api/properties", json={"name": "Elim Springs"}).json()["id"]
    units = [client.post(f"/api/properties/{pid}/units", json={
        "label": label, "unit_type": "two_bedroom", "default_rent": "19000"}).json()["id"]
        for label in ("508", "509", "510")]
    return {"company": co, "user": user, "property": pid, "units": units}


def _enrol(client, uid, **kw):
    body = {"full_name": "Stephen Kosgey", "email": "steve@x.com", "phone": "0722685065",
            "unit_id": uid, "start_date": "2026-10-01", "deposit_amount": "0", **kw}
    r = client.post("/api/tenants/enrol", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _pay(acme, tenancy_id, amount, *, ref=None, paid_at=datetime(2026, 10, 2, 10, 0)):
    with AppSession() as db:
        set_context(db, company_id=acme["company"], user_id=acme["user"])
        p = service.record_payment(db, tenancy_id=tenancy_id, amount=Decimal(amount),
                                   paid_at=paid_at.replace(tzinfo=clock.TZ), method="mpesa",
                                   reference=ref, actor_user_id=acme["user"])
        db.commit()
        return p.id, p.invoice_id


def _reading(client, uid, on, value, **kw):
    return client.post("/api/readings/bulk", json={
        "reading_date": on, "readings": [{"unit_id": uid, "value": value}], **kw})


def _lines(detail):
    return [(ln["category"], ln["amount"]) for ln in detail["lines"]]


def test_worked_example_spec_8_1(client, acme, sender):
    """Unit 508: Nov = 19,000 + water 1,800 (10 m³ × 180) + 2,000 + 800 = 23,600; paid 20,300
    → Dec B/F 3,300; Dec = 3,300 + 19,000 + 360 + 2,000 + 800 = 25,460."""
    uid = acme["units"][0]
    out = _enrol(client, uid, opening_reading="117", account_number="0015080106", charges=[
        {"category": "internet", "name": "Internet", "amount": "2000"},
        {"category": "service_charge", "name": "Service Charge", "amount": "800"}])
    tid = out["tenancy_id"]
    _pay(acme, tid, "21800", ref="MOVEIN1")  # October (move-in) paid in full
    assert client.get(f"/api/invoices/{out['invoice_id']}").json()["balance_due"] == "0.00"

    # November run, generated on 27 Oct with the reading of that day
    CLOCK["today"] = date(2026, 10, 27)
    assert _reading(client, uid, "2026-10-27", "127").status_code == 200
    r = client.post("/api/billing-runs", json={})
    assert r.status_code == 201, r.text
    nov_run = r.json()
    assert nov_run["period"] == "2026-11-01"
    assert nov_run["status"] == "draft"
    (nov,) = nov_run["invoices"]
    assert nov["number"] is None and nov["status"] == "draft"
    assert _lines(nov) == [("rent", "19000.00"), ("water", "1800.00"),
                           ("internet", "2000.00"), ("service_charge", "800.00")]
    water = nov["lines"][1]
    assert (water["quantity"], water["rate"]) == ("10.00", "180.00")
    assert water["description"] == "Water (Prev: 117, Curr: 127) 10 m³ @ 180.00 KSh/m³"
    assert nov_run["properties"] == [{"property_id": acme["property"],
                                      "property_name": "Elim Springs", "invoice_count": 1,
                                      "charges": "23600.00"}]
    r = client.post(f"/api/billing-runs/{nov_run['id']}/issue")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "issued"
    nov = client.get(f"/api/invoices/{nov['id']}").json()
    assert (nov["number"], nov["status"], nov["balance_bf"], nov["charges"], nov["total"]) == (
        "INV1002KE", "open", "0.00", "23600.00", "23600.00")
    assert (nov["billed_on"], nov["due_on"]) == ("2026-10-27", "2026-11-06")
    assert [(e.to, e.subject) for e in sender.sent] == [("steve@x.com",
                                                         "Invoice INV1002KE issued")]
    assert "/portal/invoices" in sender.sent[0].body

    pay_id, linked = _pay(acme, tid, "20300", ref="QKR123", paid_at=datetime(2026, 11, 5, 9))
    assert linked == nov["id"]
    nov = client.get(f"/api/invoices/{nov['id']}").json()
    assert (nov["paid"], nov["balance_due"]) == ("20300.00", "3300.00")
    assert [p["id"] for p in nov["payments"]] == [pay_id]

    # December run on 27 Nov: 2 m³ at 180
    CLOCK["today"] = date(2026, 11, 27)
    assert _reading(client, uid, "2026-11-27", "129").status_code == 200
    dec_run = client.post("/api/billing-runs", json={}).json()
    assert dec_run["period"] == "2026-12-01"
    client.post(f"/api/billing-runs/{dec_run['id']}/issue")
    dec = client.get(f"/api/invoices/{dec_run['invoices'][0]['id']}").json()
    assert _lines(dec) == [("rent", "19000.00"), ("water", "360.00"),
                           ("internet", "2000.00"), ("service_charge", "800.00")]
    assert dec["lines"][1]["description"] == "Water (Prev: 127, Curr: 129) 2 m³ @ 180.00 KSh/m³"
    assert dec["lines"][1]["meta"]["prev_value"] == "127.00"
    assert dec["lines"][1]["meta"]["curr_value"] == "129.00"
    assert (dec["number"], dec["balance_bf"], dec["charges"], dec["total"], dec["paid"],
            dec["balance_due"], dec["due_on"]) == (
        "INV1003KE", "3300.00", "22160.00", "25460.00", "0.00", "25460.00", "2026-12-06")
    # November is closed and its figures never change
    nov = client.get(f"/api/invoices/{nov['id']}").json()
    assert (nov["status"], nov["total"], nov["paid"], nov["balance_due"]) == (
        "closed", "23600.00", "20300.00", "3300.00")
    ledger = client.get(f"/api/tenancies/{tid}/ledger").json()
    assert ledger[-1]["balance"] == "25460.00"

    pdf = client.get(f"/api/invoices/{dec['id']}/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert 'filename="INV1003KE.pdf"' in pdf.headers["content-disposition"]


def test_run_flags_skips_and_run_exists(client, acme, owner_engine):
    u508, u509, u510 = acme["units"]
    with_reading = _enrol(client, u508, opening_reading="50")["tenancy_id"]
    _enrol(client, u509, email="b@x.com")  # unit without any meter reading
    late = _enrol(client, u510, email="c@x.com", start_date="2026-11-01")["tenancy_id"]
    CLOCK["today"] = date(2026, 10, 27)

    assert client.post("/api/billing-runs", json={"period": "2026-11-15"}).json() == {
        "detail": "invalid_period"}
    run = client.post("/api/billing-runs", json={}).json()
    by_unit = {i["unit_label"]: i for i in run["invoices"]}
    assert set(by_unit) == {"508", "509"}  # 510 starts on the period: its move-in covers it
    water = [ln for ln in by_unit["508"]["lines"] if ln["category"] == "water"]
    assert [(w["amount"], w["flags"]) for w in water] == [("0.00", ["no_reading"])]
    assert by_unit["508"]["flags"] == ["no_reading"]
    assert [ln["category"] for ln in by_unit["509"]["lines"]] == ["rent"]
    assert by_unit["509"]["flags"] == []
    assert run["flag_count"] == 1

    r = client.post("/api/billing-runs", json={"period": "2026-11-01"})
    assert (r.status_code, r.json()) == (409, {"detail": "run_exists"})

    # a tenancy that already has an invoice for the period is skipped
    with owner_engine.begin() as c:
        c.execute(text("insert into invoices (company_id, tenancy_id, kind, period, "
                       "covers_through) values (:c, :t, 'monthly', '2026-12-01', '2026-12-01')"),
                  {"c": acme["company"], "t": with_reading})
    dec = client.post("/api/billing-runs", json={"period": "2026-12-01"}).json()
    assert {i["tenancy_id"] for i in dec["invoices"]} == (
        {i["tenancy_id"] for i in run["invoices"]} - {with_reading}) | {late}
    runs = client.get("/api/billing-runs").json()
    assert [(x["period"], x["invoice_count"]) for x in runs] == [
        ("2026-12-01", 2), ("2026-11-01", 2)]


def test_line_editing_only_on_draft(client, acme, sender):
    _enrol(client, acme["units"][0], opening_reading="50")
    CLOCK["today"] = date(2026, 10, 27)
    run = client.post("/api/billing-runs", json={}).json()
    inv = run["invoices"][0]
    water = next(ln for ln in inv["lines"] if ln["category"] == "water")

    r = client.post(f"/api/invoices/{inv['id']}/lines",
                    json={"category": "damages", "description": "Broken window",
                          "quantity": "2", "rate": "1500.50"})
    assert r.status_code == 201, r.text
    line = r.json()
    assert line["amount"] == "3001.00"
    r = client.post(f"/api/invoices/{inv['id']}/lines",
                    json={"category": "other", "description": "No amount"})
    assert r.json() == {"detail": "amount_required"}
    r = client.patch(f"/api/invoice-lines/{line['id']}", json={"quantity": "3"})
    assert r.json()["amount"] == "4501.50"
    r = client.patch(f"/api/invoice-lines/{line['id']}", json={"amount": "4000"})
    assert (r.json()["amount"], r.json()["quantity"]) == ("4000.00", "3.00")
    # staff fill in the missing water: quantity × rate, the flag is cleared
    r = client.patch(f"/api/invoice-lines/{water['id']}",
                     json={"quantity": "4", "description": "Water 4 m³ (estimated)"})
    assert (r.json()["amount"], r.json()["flags"]) == ("720.00", [])
    deposit = client.post(f"/api/invoices/{inv['id']}/lines", json={
        "category": "deposit", "description": "Deposit top-up", "amount": "500"}).json()
    assert client.delete(f"/api/invoice-lines/{deposit['id']}").status_code == 204

    run = client.get(f"/api/billing-runs/{run['id']}").json()
    assert run["invoices"][0]["charges"] == "23720.00"  # 19000 + 720 + 4000
    assert run["flag_count"] == 0

    assert client.post(f"/api/billing-runs/{run['id']}/issue").status_code == 200
    issued = client.get(f"/api/invoices/{inv['id']}").json()
    assert (issued["status"], issued["charges"]) == ("open", "23720.00")
    for r in (
        client.post(f"/api/invoices/{inv['id']}/lines",
                    json={"category": "other", "description": "x", "amount": "1"}),
        client.patch(f"/api/invoice-lines/{line['id']}", json={"amount": "1"}),
        client.delete(f"/api/invoice-lines/{line['id']}"),
    ):
        assert (r.status_code, r.json()) == (409, {"detail": "invoice_not_draft"})
    r = client.post(f"/api/billing-runs/{run['id']}/issue")
    assert (r.status_code, r.json()) == (409, {"detail": "run_issued"})


def test_void_rules(client, acme, sender, owner_engine):
    u508, u509, _ = acme["units"]
    paid_t = _enrol(client, u508)["tenancy_id"]
    a = _enrol(client, u509, email="b@x.com", opening_reading="10")
    unpaid_t = a["tenancy_id"]
    CLOCK["today"] = date(2026, 10, 27)
    _reading(client, u509, "2026-10-27", "15")
    run = client.post("/api/billing-runs", json={}).json()
    client.post(f"/api/billing-runs/{run['id']}/issue")
    inv = {i["tenancy_id"]: i["id"] for i in run["invoices"]}
    _pay(acme, paid_t, "1000", ref="R1", paid_at=datetime(2026, 10, 28, 8))

    r = client.post(f"/api/invoices/{inv[paid_t]}/void", json={"reason": "Wrong"})
    assert (r.status_code, r.json()) == (409, {"detail": "invoice_has_payments"})
    r = client.post(f"/api/invoices/{a['invoice_id']}/void", json={"reason": "Wrong"})
    assert (r.status_code, r.json()) == (409, {"detail": "invoice_not_open"})  # closed

    balance_before = client.get(f"/api/tenancies/{unpaid_t}/ledger").json()[-1]["balance"]
    r = client.post(f"/api/invoices/{inv[unpaid_t]}/void", json={"reason": "Billed twice"})
    assert r.status_code == 200, r.text
    voided = r.json()
    assert (voided["status"], voided["void_reason"]) == ("void", "Billed twice")
    ledger = client.get(f"/api/tenancies/{unpaid_t}/ledger").json()
    assert [(e["entry_type"], e["category"], e["amount"]) for e in ledger[-2:]] == [
        ("adjustment", "void", "-19000.00"), ("adjustment", "void", "-900.00")]
    assert Decimal(ledger[-1]["balance"]) == Decimal(balance_before) - Decimal(19900)
    # the move-in invoice it had closed is open again
    assert client.get(f"/api/invoices/{a['invoice_id']}").json()["status"] == "open"
    # its water reading is no longer billed
    readings = client.get(f"/api/units/{u509}/readings").json()
    assert [(x["value"], x["billed"]) for x in readings] == [("10.00", False),
                                                            ("15.00", False)]
    r = client.post(f"/api/invoices/{inv[unpaid_t]}/void", json={"reason": "again"})
    assert (r.status_code, r.json()) == (409, {"detail": "invoice_not_open"})
    with owner_engine.begin() as c:
        assert c.execute(text("select count(*) from audit_log where action = 'invoice.voided'"
                              )).scalar() == 1


def test_readings_bulk_rules_grid_and_history(client, acme):
    u508, u509, _ = acme["units"]
    _enrol(client, u508)
    for on, v in (("2026-07-01", "100"), ("2026-08-01", "110"), ("2026-09-01", "120"),
                  ("2026-10-01", "130")):
        r = client.post("/api/readings/bulk", json={"reading_date": on, "readings": [
            {"unit_id": u508, "value": v}, {"unit_id": u509, "value": v}]})
        assert r.status_code == 200, r.text

    r = _reading(client, u508, "2026-10-27", "125")
    assert (r.status_code, r.json()) == (422, {"detail": "reading_below_previous",
                                               "unit_id": u508})
    r = _reading(client, u508, "2026-09-15", "131")
    assert (r.status_code, r.json()) == (422, {"detail": "reading_above_next", "unit_id": u508})
    r = client.post("/api/readings/bulk", json={"reading_date": "2026-10-27", "readings": [
        {"unit_id": u508, "value": "140"}, {"unit_id": u508, "value": "141"}]})
    assert r.json() == {"detail": "duplicate_unit", "unit_id": u508}
    # all-or-nothing: 509 is fine but 508 is below its previous reading
    r = client.post("/api/readings/bulk", json={"reading_date": "2026-10-27", "readings": [
        {"unit_id": u509, "value": "140"}, {"unit_id": u508, "value": "1"}]})
    assert r.status_code == 422
    assert [x["value"] for x in client.get(f"/api/units/{u509}/readings").json()] == [
        "100.00", "110.00", "120.00", "130.00"]

    # a replaced meter: allowed explicitly, flagged on the grid
    r = client.post("/api/readings/bulk", json={
        "reading_date": "2026-10-27", "allow_lower": True,
        "readings": [{"unit_id": u508, "value": "5"}, {"unit_id": u509, "value": "190"}]})
    assert r.status_code == 200, r.text
    grid = client.get(f"/api/properties/{acme['property']}/readings-grid?date=2026-10-27")
    rows = {g["unit_label"]: g for g in grid.json()}
    assert rows["508"]["tenant_name"] == "Stephen Kosgey"
    assert rows["508"]["previous"]["value"] == "130.00"
    assert rows["508"]["previous"]["reading_date"] == "2026-10-01"
    assert rows["508"]["current"]["value"] == "5.00"
    assert rows["508"]["flags"] == ["lower_than_previous"]
    # 509: 60 m³ against an average of 10 over the last 3 periods
    assert (rows["509"]["consumption"], rows["509"]["average_consumption"],
            rows["509"]["flags"]) == ("60.00", "10.00", ["unusual_jump"])
    assert rows["509"]["tenancy_id"] is None
    assert rows["510"]["previous"] is None and rows["510"]["flags"] == []

    # a reading only a draft bills can still be corrected; the draft's water line follows
    CLOCK["today"] = date(2026, 10, 27)
    run = client.post("/api/billing-runs", json={}).json()
    water = next(ln for ln in run["invoices"][0]["lines"] if ln["category"] == "water")
    assert water["flags"] == ["lower_than_previous"]
    assert _reading(client, u508, "2026-10-27", "135").status_code == 200
    run = client.get(f"/api/billing-runs/{run['id']}").json()
    water = next(ln for ln in run["invoices"][0]["lines"] if ln["category"] == "water")
    assert (water["amount"], water["flags"]) == ("900.00", [])
    history = client.get(f"/api/units/{u508}/readings").json()
    assert [(x["consumption"], x["billed"]) for x in history] == [
        (None, False), ("10.00", False), ("10.00", False), ("10.00", False), ("5.00", False)]
    # once issued it can no longer be changed
    client.post(f"/api/billing-runs/{run['id']}/issue")
    r = _reading(client, u508, "2026-10-27", "136")
    assert (r.status_code, r.json()) == (409, {"detail": "reading_already_billed",
                                               "unit_id": u508})
    assert client.get(f"/api/units/{u508}/readings").json()[-1]["billed"] is True


def test_lower_reading_bills_zero_water_with_flag(client, acme):
    uid = acme["units"][0]
    _enrol(client, uid, opening_reading="300")
    CLOCK["today"] = date(2026, 10, 27)
    _reading(client, uid, "2026-10-27", "4", allow_lower=True)
    inv = client.post("/api/billing-runs", json={}).json()["invoices"][0]
    water = next(ln for ln in inv["lines"] if ln["category"] == "water")
    assert (water["amount"], water["flags"]) == ("0.00", ["lower_than_previous"])
    assert water["meta"]["curr_value"] == "4.00"  # the new meter becomes the baseline


def test_invoice_list_filters(client, acme):
    u508, u509, _ = acme["units"]
    _enrol(client, u508)
    _enrol(client, u509, full_name="Jane Wanjiru", email="jane@x.com")
    CLOCK["today"] = date(2026, 10, 27)
    run = client.post("/api/billing-runs", json={}).json()

    rows = client.get("/api/invoices").json()
    assert len(rows) == 4
    assert {r["status"] for r in client.get("/api/invoices?status=draft").json()} == {"draft"}
    nov = client.get("/api/invoices?period=2026-11-01").json()
    assert {r["id"] for r in nov} == {i["id"] for i in run["invoices"]}
    jane = client.get("/api/invoices?q=wanjiru").json()
    assert {r["unit_label"] for r in jane} == {"509"}
    assert client.get("/api/invoices?q=INV1001").json()[0]["number"] == "INV1001KE"
    assert len(client.get(f"/api/invoices?property_id={acme['property']}").json()) == 4
    assert client.get("/api/invoices?property_id=999999").json() == []
    row = next(r for r in nov if r["unit_label"] == "508")
    # a draft's B/F is provisional: the current balance (the unpaid move-in invoice)
    assert (row["tenant_name"], row["property_name"], row["charges"], row["balance_bf"],
            row["bf_provisional"], row["total"], row["paid"], row["balance_due"]) == (
        "Stephen Kosgey", "Elim Springs", "19000.00", "19000.00", True, "38000.00", "0.00",
        "38000.00")
    assert client.get("/api/invoices?status=open").json()[0]["bf_provisional"] is False
    assert client.get("/api/invoices?status=bogus").status_code == 422


def test_pdf_of_draft_and_open_invoices(client, acme):
    out = _enrol(client, acme["units"][0])
    r = client.get(f"/api/invoices/{out['invoice_id']}/pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    CLOCK["today"] = date(2026, 10, 27)
    draft = client.post("/api/billing-runs", json={}).json()["invoices"][0]
    r = client.get(f"/api/invoices/{draft['id']}/pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert f'filename="draft-{draft["id"]}.pdf"' in r.headers["content-disposition"]


def test_record_payment_duplicate_reference(client, acme, owner_engine):
    tid = _enrol(client, acme["units"][0])["tenancy_id"]
    _pay(acme, tid, "100", ref="QKR1")
    with pytest.raises(DomainError) as e:
        _pay(acme, tid, "100", ref="qkr1")
    assert (e.value.status, e.value.code) == (409, "duplicate_reference")
    with owner_engine.begin() as c:
        rows = c.execute(text("select entry_type, amount::text, entry_date from ledger_entries "
                              "where payment_id is not null")).all()
    assert [tuple(r) for r in rows] == [("payment", "-100.00", date(2026, 10, 2))]


def _pdf_text(content: bytes) -> str:
    """Decoded content streams of a reportlab PDF (ASCII85 + Flate)."""
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", content, re.DOTALL):
        data = m.group(1).strip()
        try:
            data = zlib.decompress(base64.a85decode(data.removesuffix(b"~>")))
        except (ValueError, zlib.error):
            continue
        out.append(data.decode("latin-1"))
    return "\n".join(out)


def _water(lines):
    return next(ln for ln in lines if ln["category"] == "water")


def test_pdf_content(client, acme):
    uid = acme["units"][0]
    _enrol(client, uid, opening_reading="127")
    CLOCK["today"] = date(2026, 10, 27)
    _reading(client, uid, "2026-10-27", "129")
    run = client.post("/api/billing-runs", json={}).json()
    draft_id = run["invoices"][0]["id"]
    draft = _pdf_text(client.get(f"/api/invoices/{draft_id}/pdf").content)
    assert "Balance B/F \\(provisional\\)" in draft
    assert "19,000.00" in draft  # provisional B/F: the unpaid move-in invoice
    client.post(f"/api/billing-runs/{run['id']}/issue")
    pdf = _pdf_text(client.get(f"/api/invoices/{draft_id}/pdf").content)
    assert "INV1002KE" in pdf
    assert "Balance B/F)" in pdf and "provisional" not in pdf
    assert "19,000.00" in pdf  # B/F
    assert "Prev: 127, Curr: 129" in pdf
    assert "KSh 38,360.00" in pdf  # 19,000 B/F + 19,000 rent + 360 water


def test_pdf_filename_is_sanitised(client, acme, owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("update companies set invoice_number_format = 'INV/{n} \"KE' "
                       "where id = :c"), {"c": acme["company"]})
    out = _enrol(client, acme["units"][0])
    r = client.get(f"/api/invoices/{out['invoice_id']}/pdf")
    assert 'filename="INV_1001__KE.pdf"' in r.headers["content-disposition"]


def test_saving_readings_recomputes_draft_water(client, acme):
    u508, u509, _ = acme["units"]
    _enrol(client, u508, opening_reading="50")
    _enrol(client, u509, email="b@x.com", opening_reading="70")
    CLOCK["today"] = date(2026, 10, 27)
    run = client.post("/api/billing-runs", json={}).json()
    by_unit = {i["unit_label"]: i for i in run["invoices"]}
    assert _water(by_unit["508"]["lines"])["flags"] == ["no_reading"]
    # staff set 509's water by hand: readings no longer touch it
    w509 = _water(by_unit["509"]["lines"])
    client.patch(f"/api/invoice-lines/{w509['id']}", json={"quantity": "3"})

    r = client.post("/api/readings/bulk", json={"reading_date": "2026-10-27", "readings": [
        {"unit_id": u508, "value": "58"}, {"unit_id": u509, "value": "90"}]})
    assert r.status_code == 200, r.text
    by_unit = {i["unit_label"]: i for i in
               client.get(f"/api/billing-runs/{run['id']}").json()["invoices"]}
    w = _water(by_unit["508"]["lines"])
    assert (w["amount"], w["quantity"], w["flags"]) == ("1440.00", "8.00", [])
    assert w["description"] == "Water (Prev: 50, Curr: 58) 8 m³ @ 180.00 KSh/m³"
    assert by_unit["508"]["flags"] == []
    w = _water(by_unit["509"]["lines"])
    assert (w["amount"], w["meta"]["manual"]) == ("540.00", True)
    # a correction is followed too
    _reading(client, u508, "2026-10-27", "60")
    inv = client.get(f"/api/invoices/{by_unit['508']['id']}").json()
    assert _water(inv["lines"])["amount"] == "1800.00"


def test_issue_voids_drafts_of_ended_tenancies(client, acme, owner_engine, sender):
    u508, u509, _ = acme["units"]
    stays = _enrol(client, u508)["tenancy_id"]
    leaves = _enrol(client, u509, email="b@x.com")["tenancy_id"]
    CLOCK["today"] = date(2026, 10, 27)
    run = client.post("/api/billing-runs", json={}).json()
    inv = {i["tenancy_id"]: i["id"] for i in run["invoices"]}
    with owner_engine.begin() as c:  # ended without the API (the API voids drafts itself)
        c.execute(text("update tenancies set status = 'ended', end_date = '2026-10-27' "
                       "where id = :t"), {"t": leaves})
    detail = client.post(f"/api/billing-runs/{run['id']}/issue").json()
    status = {i["tenancy_id"]: i["status"] for i in detail["invoices"]}
    assert status == {stays: "open", leaves: "void"}
    voided = client.get(f"/api/invoices/{inv[leaves]}").json()
    assert (voided["number"], voided["void_reason"]) == (None, "tenancy ended")
    assert detail["invoice_count"] == 1
    assert [e.to for e in sender.sent] == ["steve@x.com"]
    with owner_engine.begin() as c:
        assert c.execute(text("select count(*) from ledger_entries where invoice_id = :i"),
                         {"i": inv[leaves]}).scalar() == 0


def test_ending_a_tenancy_voids_its_drafts(client, acme):
    uid = acme["units"][0]
    tid = _enrol(client, uid, opening_reading="100")["tenancy_id"]
    CLOCK["today"] = date(2026, 10, 27)
    _reading(client, uid, "2026-10-27", "110")
    run = client.post("/api/billing-runs", json={}).json()
    draft = run["invoices"][0]["id"]
    r = client.post(f"/api/tenancies/{tid}/end",
                    json={"end_date": "2026-10-31", "final_reading": "112"})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/invoices/{draft}").json()["status"] == "void"
    final = client.get(f"/api/invoices/{r.json()['final_invoice_id']}").json()
    # the final water bills from the opening reading, not from the voided draft's reading
    assert _water(final["lines"])["quantity"] == "12.00"


def test_emails_are_sent_after_commit(client, acme, owner_engine):
    seen = []

    class CheckingSender(ConsoleEmailSender):
        def send(self, to, subject, body):
            with owner_engine.connect() as c:  # another connection: sees committed data only
                seen.append((
                    c.execute(text("select count(*) from invitations")).scalar(),
                    c.execute(text("select status from billing_runs")).scalar()))
            super().send(to, subject, body)

    s = CheckingSender()
    app.dependency_overrides[get_email_sender] = lambda: s
    try:
        _enrol(client, acme["units"][0], invite=True)
        CLOCK["today"] = date(2026, 10, 27)
        run = client.post("/api/billing-runs", json={}).json()
        client.post(f"/api/billing-runs/{run['id']}/issue")
    finally:
        app.dependency_overrides.pop(get_email_sender, None)
    assert [e.subject for e in s.sent] == ["You have been invited to TenMS",
                                           "Invoice INV1002KE issued"]
    assert seen == [(1, None), (1, "issued")]


def test_void_blocked_by_draft_and_reopened_figures(client, acme):
    uid = acme["units"][0]
    out = _enrol(client, uid, opening_reading="10")
    tid = out["tenancy_id"]
    _pay(acme, tid, "5000", ref="P1")
    CLOCK["today"] = date(2026, 10, 27)
    _reading(client, uid, "2026-10-27", "15")
    nov = client.post("/api/billing-runs", json={}).json()
    client.post(f"/api/billing-runs/{nov['id']}/issue")
    nov_inv = nov["invoices"][0]["id"]
    move_in_before = client.get(f"/api/invoices/{out['invoice_id']}").json()
    assert (move_in_before["status"], move_in_before["total"], move_in_before["paid"],
            move_in_before["balance_due"]) == ("closed", "19000.00", "5000.00", "14000.00")

    CLOCK["today"] = date(2026, 11, 27)
    dec = client.post("/api/billing-runs", json={}).json()
    r = client.post(f"/api/invoices/{nov_inv}/void", json={"reason": "Wrong"})
    assert (r.status_code, r.json()) == (409, {"detail": "tenancy_has_draft"})
    client.post(f"/api/billing-runs/{dec['id']}/issue")
    dec_inv = dec["invoices"][0]["id"]

    # void December (no payments, no drafts): November re-opens with its figures unchanged
    nov_before = client.get(f"/api/invoices/{nov_inv}").json()
    assert client.post(f"/api/invoices/{dec_inv}/void", json={"reason": "x"}).status_code == 200
    nov_after = client.get(f"/api/invoices/{nov_inv}").json()
    assert nov_after["status"] == "open"
    for k in ("balance_bf", "charges", "total", "paid", "balance_due"):
        assert nov_after[k] == nov_before[k], k

    # the December run gets a new draft for the tenancy; its B/F = November's balance due
    r = client.post(f"/api/billing-runs/{dec['id']}/refresh")
    assert r.status_code == 200, r.text
    refreshed = r.json()
    assert refreshed["status"] == "draft"
    new = next(i for i in refreshed["invoices"] if i["status"] == "draft")
    assert _water(new["lines"])["flags"] == ["no_reading"]  # 27 Oct reading billed in Nov
    assert (new["balance_bf"], new["bf_provisional"]) == (nov_after["balance_due"], True)
    issued = client.post(f"/api/billing-runs/{dec['id']}/issue").json()
    assert issued["status"] == "issued"
    new = client.get(f"/api/invoices/{new['id']}").json()
    assert (new["status"], new["balance_bf"], new["bf_provisional"]) == (
        "open", nov_after["balance_due"], False)
    assert client.get(f"/api/invoices/{nov_inv}").json()["status"] == "closed"


def test_refresh_adds_late_enrolments(client, acme):
    u508, u509, _ = acme["units"]
    _enrol(client, u508)
    CLOCK["today"] = date(2026, 10, 27)
    run = client.post("/api/billing-runs", json={}).json()
    assert len(run["invoices"]) == 1
    _enrol(client, u509, email="b@x.com", start_date="2026-10-20")  # backdated, after the run
    r = client.post(f"/api/billing-runs/{run['id']}/refresh").json()
    assert sorted(i["unit_label"] for i in r["invoices"]) == ["508", "509"]
    assert r["status"] == "draft"
    # nothing new: unchanged
    again = client.post(f"/api/billing-runs/{run['id']}/refresh").json()
    assert len(again["invoices"]) == 2


def test_period_must_follow_last_run(client, acme):
    CLOCK["today"] = date(2026, 10, 27)
    assert client.post("/api/billing-runs", json={"period": "2026-12-01"}).status_code == 201
    r = client.post("/api/billing-runs", json={"period": "2026-11-01"})
    assert (r.status_code, r.json()) == (422, {"detail": "period_not_after_last_run"})


def test_line_amount_rules(client, acme):
    _enrol(client, acme["units"][0])
    CLOCK["today"] = date(2026, 10, 27)
    inv = client.post("/api/billing-runs", json={}).json()["invoices"][0]
    rent = inv["lines"][0]

    def add(cat, amount):
        return client.post(f"/api/invoices/{inv['id']}/lines",
                           json={"category": cat, "description": "x", "amount": amount})

    assert add("other", "-500").json()["amount"] == "-500.00"  # discount
    assert add("damages", "-100").status_code == 201
    assert add("rent", "-1").json() == {"detail": "negative_amount_not_allowed"}
    assert add("water", "-1").json() == {"detail": "negative_amount_not_allowed"}
    assert add("other", "0").json() == {"detail": "invalid_amount"}
    r = client.patch(f"/api/invoice-lines/{rent['id']}", json={"amount": "-5"})
    assert r.json() == {"detail": "negative_amount_not_allowed"}
    detail = client.get(f"/api/invoices/{inv['id']}").json()
    assert detail["charges"] == "18400.00"


def test_concurrent_double_issue_posts_once(client, acme, owner_engine):
    _enrol(client, acme["units"][0])
    CLOCK["today"] = date(2026, 10, 27)
    run = client.post("/api/billing-runs", json={}).json()
    inv = run["invoices"][0]
    results = {}

    def issue_in_session():
        with AppSession() as db:
            set_context(db, company_id=acme["company"], user_id=acme["user"])
            try:
                runs.issue_run(db, db.get(BillingRun, run["id"]), actor_user_id=acme["user"],
                               sender=ConsoleEmailSender())
                db.commit()
                results["second"] = "issued"
            except DomainError as e:
                results["second"] = e.code

    def edit_line():
        results["edit"] = client.patch(f"/api/invoice-lines/{inv['lines'][0]['id']}",
                                       json={"amount": "1"})

    first = AppSession()
    try:
        set_context(first, company_id=acme["company"], user_id=acme["user"])
        runs.issue_run(first, first.get(BillingRun, run["id"]), actor_user_id=acme["user"],
                       sender=ConsoleEmailSender())
        threads = [threading.Thread(target=issue_in_session), threading.Thread(target=edit_line)]
        for t in threads:
            t.start()
        time.sleep(0.5)
        assert all(t.is_alive() for t in threads)  # both wait for the first issuer's locks
        first.commit()
    finally:
        first.close()
    for t in threads:
        t.join(10)
    assert results["second"] == "run_issued"
    assert (results["edit"].status_code, results["edit"].json()) == (
        409, {"detail": "invoice_not_draft"})
    with owner_engine.begin() as c:
        n = c.execute(text("select count(*) from ledger_entries where invoice_id = :i"),
                      {"i": inv["id"]}).scalar()
    assert n == len(inv["lines"])


def test_only_the_latest_run_can_be_refreshed(client, acme):
    u508, u509, _ = acme["units"]
    _enrol(client, u508)
    CLOCK["today"] = date(2026, 10, 27)
    nov = client.post("/api/billing-runs", json={}).json()
    client.post(f"/api/billing-runs/{nov['id']}/issue")
    CLOCK["today"] = date(2026, 11, 27)
    dec = client.post("/api/billing-runs", json={}).json()
    client.post(f"/api/billing-runs/{dec['id']}/issue")
    _enrol(client, u509, email="b@x.com", start_date="2026-10-20")  # would lack a Nov invoice
    r = client.post(f"/api/billing-runs/{nov['id']}/refresh")
    assert (r.status_code, r.json()) == (409, {"detail": "run_not_latest"})
    assert client.get(f"/api/billing-runs/{nov['id']}").json()["status"] == "issued"
    assert client.post(f"/api/billing-runs/{dec['id']}/refresh").status_code == 200


def test_refresh_skips_tenancy_billed_through_by_backdated_move_in(client, acme, owner_engine):
    u508, u509, _ = acme["units"]
    _enrol(client, u508)
    CLOCK["today"] = date(2026, 10, 27)
    nov = client.post("/api/billing-runs", json={}).json()
    client.post(f"/api/billing-runs/{nov['id']}/issue")
    CLOCK["today"] = date(2026, 11, 27)
    dec = client.post("/api/billing-runs", json={}).json()
    client.post(f"/api/billing-runs/{dec['id']}/issue")
    late = _enrol(client, u509, email="b@x.com", start_date="2026-11-16")
    move_in = client.get(f"/api/invoices/{late['invoice_id']}").json()
    assert [ln["description"] for ln in move_in["lines"] if ln["category"] == "rent"] == [
        "Rent November 2026 (16–30 Nov, 15/30 days)",
        "Rent December 2026 (billing run already issued)"]
    with owner_engine.begin() as c:
        assert c.execute(text("select covers_through from invoices where id = :i"),
                         {"i": late["invoice_id"]}).scalar() == date(2026, 12, 1)
    r = client.post(f"/api/billing-runs/{dec['id']}/refresh").json()
    assert late["tenancy_id"] not in {i["tenancy_id"] for i in r["invoices"]}
    assert r["status"] == "issued"  # nothing added


def _issue_run(client, period):
    r = client.post("/api/billing-runs", json={"period": period})
    assert r.status_code == 201, r.text
    run = r.json()
    assert client.post(f"/api/billing-runs/{run['id']}/issue").status_code == 200
    return client.get(f"/api/invoices/{run['invoices'][0]['id']}").json()


def test_late_issued_backdated_run_gets_seven_days_grace(client, acme, sender):
    """A September run issued on 1 Oct would be due 6 Sep (overdue on arrival): due = billed
    + 7 days instead."""
    _enrol(client, acme["units"][0], start_date="2026-08-01")
    inv = _issue_run(client, "2026-09-01")
    assert (inv["billed_on"], inv["due_on"]) == ("2026-10-01", "2026-10-08")


def test_on_time_run_keeps_the_period_due_date(client, acme, sender):
    _enrol(client, acme["units"][0], start_date="2026-10-01")
    CLOCK["today"] = date(2026, 10, 20)
    inv = _issue_run(client, "2026-11-01")
    assert (inv["billed_on"], inv["due_on"]) == ("2026-10-20", "2026-11-06")


def test_monthly_due_on_rule():
    assert service.monthly_due_on(date(2026, 9, 6), date(2026, 10, 1)) == date(2026, 10, 8)
    assert service.monthly_due_on(date(2026, 11, 6), date(2026, 10, 30)) == date(2026, 11, 6)
    assert service.monthly_due_on(date(2026, 11, 6), date(2026, 10, 31)) == date(2026, 11, 7)


def test_issue_refused_until_late_enrolment_is_refreshed(client, acme, sender):
    """A tenancy enrolled while the run is a draft has no draft in it: issuing would leave it
    unbilled for the month, so issue is refused until the run is refreshed."""
    u508, u509, _ = acme["units"]
    _enrol(client, u508)
    CLOCK["today"] = date(2026, 10, 27)
    run = client.post("/api/billing-runs", json={}).json()
    assert run["missing_count"] == 0
    late = _enrol(client, u509, email="b@x.com", start_date="2026-10-27")
    assert client.get(f"/api/billing-runs/{run['id']}").json()["missing_count"] == 1
    r = client.post(f"/api/billing-runs/{run['id']}/issue")
    assert (r.status_code, r.json()) == (409, {"detail": "run_needs_refresh"})
    assert client.get(f"/api/billing-runs/{run['id']}").json()["status"] == "draft"
    refreshed = client.post(f"/api/billing-runs/{run['id']}/refresh").json()
    assert refreshed["missing_count"] == 0
    r = client.post(f"/api/billing-runs/{run['id']}/issue")
    assert r.status_code == 200, r.text
    inv = next(i for i in r.json()["invoices"] if i["tenancy_id"] == late["tenancy_id"])
    assert inv["status"] == "open"
    assert ("rent", "19000.00") in [(ln["category"], ln["amount"]) for ln in inv["lines"]]


def test_issue_rechecks_missing_tenancies_under_the_locks(client, acme, sender, monkeypatch):
    """A tenancy enrolled between issue's first missing-count check and the tenancy locks is
    caught by the re-check made after locking: 409 run_needs_refresh, nothing issued."""
    from app.billing import runs

    u508, u509, _ = acme["units"]
    _enrol(client, u508)
    CLOCK["today"] = date(2026, 10, 27)
    run = client.post("/api/billing-runs", json={}).json()
    _enrol(client, u509, email="b@x.com", start_date="2026-10-27")
    real, calls = runs.missing_count, []

    def racy(db, r):  # the first check runs before the enrolment "commits"
        calls.append(1)
        return 0 if len(calls) == 1 else real(db, r)

    monkeypatch.setattr(runs, "missing_count", racy)
    r = client.post(f"/api/billing-runs/{run['id']}/issue")
    assert (r.status_code, r.json()) == (409, {"detail": "run_needs_refresh"})
    assert len(calls) == 2
    monkeypatch.undo()
    detail = client.get(f"/api/billing-runs/{run['id']}").json()
    assert detail["status"] == "draft"
    assert {i["status"] for i in detail["invoices"]} == {"draft"}


def test_non_latest_draft_run_with_missing_tenancies_is_not_issued(client, acme, sender):
    """A draft run that is no longer the latest cannot be refreshed: it is refused while a
    tenancy it must bill has no draft in it, rather than leaving that tenancy unbilled."""
    u508, u509, _ = acme["units"]
    _enrol(client, u508)
    CLOCK["today"] = date(2026, 10, 27)
    nov = client.post("/api/billing-runs", json={}).json()
    CLOCK["today"] = date(2026, 11, 27)
    assert client.post("/api/billing-runs", json={}).status_code == 201
    _enrol(client, u509, email="b@x.com", start_date="2026-10-20")
    assert client.get(f"/api/billing-runs/{nov['id']}").json()["missing_count"] == 1
    r = client.post(f"/api/billing-runs/{nov['id']}/issue")
    assert (r.status_code, r.json()) == (409, {"detail": "run_needs_refresh"})
    assert client.get(f"/api/billing-runs/{nov['id']}").json()["status"] == "draft"


def test_missing_count_is_zero_for_an_earlier_run(client, acme, sender):
    _enrol(client, acme["units"][0])
    CLOCK["today"] = date(2026, 10, 27)
    nov = client.post("/api/billing-runs", json={}).json()
    client.post(f"/api/billing-runs/{nov['id']}/issue")
    CLOCK["today"] = date(2026, 11, 27)
    client.post("/api/billing-runs", json={})
    _enrol(client, acme["units"][1], email="b@x.com", start_date="2026-10-20")
    assert client.get(f"/api/billing-runs/{nov['id']}").json()["missing_count"] == 0


def test_run_detail_reports_whether_it_is_the_latest(client, acme, sender):
    _enrol(client, acme["units"][0])
    CLOCK["today"] = date(2026, 10, 27)
    nov = client.post("/api/billing-runs", json={}).json()
    assert client.get(f"/api/billing-runs/{nov['id']}").json()["is_latest"] is True
    CLOCK["today"] = date(2026, 11, 27)
    dec = client.post("/api/billing-runs", json={}).json()
    assert client.get(f"/api/billing-runs/{nov['id']}").json()["is_latest"] is False
    assert client.get(f"/api/billing-runs/{dec['id']}").json()["is_latest"] is True


def test_issue_only_the_selected_invoices(client, acme, sender, owner_engine):
    u508, u509, u510 = acme["units"]
    _enrol(client, u508)
    _enrol(client, u509, full_name="Beth", email="b@x.com", phone="0722000001")
    _enrol(client, u510, full_name="Carl", email="c@x.com", phone="0722000002")
    CLOCK["today"] = date(2026, 10, 27)
    run = client.post("/api/billing-runs", json={}).json()
    ids = {i["unit_label"]: i["id"] for i in run["invoices"]}
    url = f"/api/billing-runs/{run['id']}/issue"

    assert client.post(url, json={"invoice_ids": []}).json() == {"detail": "nothing_selected"}
    r = client.post(url, json={"invoice_ids": [ids["508"], 999999]})
    assert (r.status_code, r.json()) == (422, {"detail": "invoice_not_in_run"})
    assert sender.sent == []

    # 509 is held back: it stays a draft and the run stays a draft
    part = client.post(url, json={"invoice_ids": [ids["508"], ids["510"]]})
    assert part.status_code == 200, part.text
    by_unit = {i["unit_label"]: i for i in part.json()["invoices"]}
    assert part.json()["status"] == "draft" and part.json()["issued_at"] is None
    assert [by_unit[u]["status"] for u in ("508", "509", "510")] == ["open", "draft", "open"]
    assert by_unit["509"]["number"] is None
    assert sorted(e.to for e in sender.sent) == ["c@x.com", "steve@x.com"]
    with owner_engine.connect() as c:
        data = c.execute(text("select data from audit_log where action = 'billing_run.issued' "
                              "order by id desc limit 1")).scalar()
    assert data["held_invoice_ids"] == [ids["509"]]

    # an issued invoice cannot be chosen again; the held draft can still be edited
    assert client.post(url, json={"invoice_ids": [ids["508"]]}).json() == {"detail": "invoice_not_in_run"}
    line = client.post(f"/api/invoices/{ids['509']}/lines",
                       json={"category": "other", "description": "Key", "amount": "500"})
    assert line.status_code == 201, line.text

    # issuing the rest (no selection = every draft) closes the run
    done = client.post(url).json()
    assert done["status"] == "issued" and done["issued_at"]
    assert {i["status"] for i in done["invoices"]} == {"open"}
    assert sorted(e.to for e in sender.sent) == ["b@x.com", "c@x.com", "steve@x.com"]
    assert client.post(url).json() == {"detail": "run_issued"}
