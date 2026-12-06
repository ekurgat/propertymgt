"""Late-rent penalty: settings (rate, since), the late_penalties table, charging and waiving."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import ANY

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import clock
from app.billing import penalties, service
from app.billing.penalties import apply_late_penalties, penalty_amount, unpaid_rent
from app.db import AppSession, set_context
from app.errors import DomainError
from app.models import LatePenalty
from tests.factories import add_membership, login, make_company, make_user

CLOCK = {"today": date(2026, 10, 1)}

SETTINGS = {"name": "Palasy Ltd", "water_rate": "180.00", "billing_day": 27, "due_day": 6,
            "move_in_charge_mode": "prorated"}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    CLOCK["today"] = date(2026, 10, 1)
    monkeypatch.setattr(clock, "today", lambda: CLOCK["today"])


def _setup(owner_engine, client, role="company_admin"):
    with owner_engine.begin() as c:
        co = make_company(c, "Palasy Ltd")
        u = make_user(c, "a@palasy.co.ke")
        add_membership(c, co, u, role)
    login(client, "a@palasy.co.ke")
    return co


def _put(client, rate):
    return client.put("/api/company", json={**SETTINGS, "late_penalty_rate": rate})


def test_settings_rate_roundtrip(client, owner_engine):
    _setup(owner_engine, client)
    assert client.get("/api/company").json()["late_penalty_rate"] is None
    r = _put(client, "10")
    assert r.status_code == 200, r.text
    assert r.json()["late_penalty_rate"] == "10.00"
    assert r.json()["late_penalty_since"] == "2026-10-01"
    clock.today = lambda: date(2026, 11, 5)
    r = _put(client, "5")
    assert r.json()["late_penalty_rate"] == "5.00"
    assert r.json()["late_penalty_since"] == "2026-10-01"
    assert client.get("/api/company").json()["late_penalty_since"] == "2026-10-01"
    r = _put(client, None)
    assert r.json()["late_penalty_rate"] is None
    assert r.json()["late_penalty_since"] is None


def test_settings_rate_validation(client, owner_engine):
    _setup(owner_engine, client)
    for bad in ("0", "50.01", "-1"):
        assert _put(client, bad).status_code == 422, bad
    assert _put(client, "50").status_code == 200


def test_settings_grace_days(client, owner_engine):
    _setup(owner_engine, client)
    assert client.get("/api/company").json()["late_penalty_grace_days"] == 3
    r = client.put("/api/company", json={**SETTINGS, "late_penalty_grace_days": 5})
    assert r.status_code == 200, r.text
    assert r.json()["late_penalty_grace_days"] == 5
    # omitted keeps the current value
    assert _put(client, "10").json()["late_penalty_grace_days"] == 5
    for bad in (-1, 16):
        r = client.put("/api/company", json={**SETTINGS, "late_penalty_grace_days": bad})
        assert r.status_code == 422, bad
    assert client.put("/api/company", json={**SETTINGS, "late_penalty_grace_days": 0}
                      ).json()["late_penalty_grace_days"] == 0


def test_staff_cannot_set_rate(client, owner_engine):
    _setup(owner_engine, client, role="company_staff")
    assert _put(client, "10").status_code == 403


def test_late_penalties_table_columns(owner_engine):
    with owner_engine.begin() as c:
        cols = {r[0] for r in c.execute(text(
            "select column_name from information_schema.columns "
            "where table_name = 'late_penalties'"))}
    assert cols == {"id", "company_id", "tenancy_id", "invoice_id", "rate", "base_amount",
                    "amount", "ledger_entry_id", "waived_at", "waived_by", "waive_reason",
                    "waive_entry_id", "created_at"}


# --- charging and waiving -----------------------------------------------------------------

NOV_DUE = date(2026, 11, 6)


@pytest.fixture
def acme(owner_engine, client):
    """Company (water 180, rate 10% since 1 Oct) with property 'Elim Springs', units 508-511."""
    with owner_engine.begin() as c:
        co = make_company(c, "Palasy Ltd")
        c.execute(text("update companies set water_rate = 180, late_penalty_rate = 10, "
                       "late_penalty_since = '2026-10-01', late_penalty_grace_days = 0 "
                       "where id = :c"), {"c": co})
        user = make_user(c, "a@palasy.co.ke")
        add_membership(c, co, user, "company_admin")
    login(client, "a@palasy.co.ke")
    pid = client.post("/api/properties", json={"name": "Elim Springs"}).json()["id"]
    units = [client.post(f"/api/properties/{pid}/units", json={
        "label": label, "unit_type": "two_bedroom", "default_rent": "19000"}).json()["id"]
        for label in ("508", "509", "510", "511")]
    return {"company": co, "user": user, "property": pid, "units": units}


def _company(owner_engine, acme, **cols):
    sets = ", ".join(f"{k} = :{k}" for k in cols)
    with owner_engine.begin() as c:
        c.execute(text(f"update companies set {sets} where id = :c"), {**cols, "c": acme["company"]})


def _enrol(client, acme, idx, *, pay_move_in=True, **kw):
    body = {"full_name": f"Tenant {idx}", "email": f"t{idx}@x.com", "phone": "0722685065",
            "unit_id": acme["units"][idx], "start_date": "2026-10-01", "deposit_amount": "0",
            **kw}
    r = client.post("/api/tenants/enrol", json=body)
    assert r.status_code == 201, r.text
    out = r.json()
    if pay_move_in:
        due = client.get(f"/api/invoices/{out['invoice_id']}").json()["balance_due"]
        _pay(acme, out["tenancy_id"], due, ref=f"MI{idx}")
    return out["tenancy_id"]


def _pay(acme, tenancy_id, amount, *, ref=None, paid_at=datetime(2026, 10, 2, 10, 0)):
    with AppSession() as db:
        set_context(db, company_id=acme["company"], user_id=acme["user"])
        p = service.record_payment(db, tenancy_id=tenancy_id, amount=Decimal(amount),
                                   paid_at=paid_at.replace(tzinfo=clock.TZ), method="mpesa",
                                   reference=ref, actor_user_id=acme["user"])
        db.commit()
        return p.id


def _run(client, today=date(2026, 10, 27), period=None):
    """Generate and issue a billing run on `today`; {tenancy_id: invoice detail}."""
    CLOCK["today"] = today
    r = client.post("/api/billing-runs", json={"period": period} if period else {})
    assert r.status_code == 201, r.text
    run = r.json()
    assert client.post(f"/api/billing-runs/{run['id']}/issue").status_code == 200
    return {i["tenancy_id"]: client.get(f"/api/invoices/{i['id']}").json()
            for i in run["invoices"]}


def _apply(acme, today):
    CLOCK["today"] = today
    with AppSession() as db:
        set_context(db, company_id=acme["company"], user_id=None)
        rows = apply_late_penalties(db, acme["company"], today)
        out = [(p.tenancy_id, p.invoice_id, p.amount) for p in rows]
        db.commit()
    return out


def _penalties(owner_engine, acme):
    with owner_engine.begin() as c:
        return c.execute(text(
            "select p.tenancy_id, p.invoice_id, p.amount, p.base_amount, p.rate, e.entry_date "
            "from late_penalties p join ledger_entries e on e.id = p.ledger_entry_id "
            "where p.company_id = :c order by p.id"), {"c": acme["company"]}).all()


def _balance(client, tid):
    return Decimal(client.get(f"/api/tenancies/{tid}/ledger").json()[-1]["balance"])


def _amounts(owner_engine, acme):
    return {r.tenancy_id: r.amount for r in _penalties(owner_engine, acme)}


def test_unpaid_rent_rule():
    D = Decimal
    assert unpaid_rent(D(20000), D(0), D(25000)) == D(20000)
    assert unpaid_rent(D(20000), D(0), D(3000)) == D(3000)
    assert unpaid_rent(D(20000), D(0), D(0)) == D(0)
    assert unpaid_rent(D(20000), D(0), D(-500)) == D(0)
    assert unpaid_rent(D(20000), D(900), D(900)) == D(0)
    assert unpaid_rent(D(20000), D(900), D(1900)) == D(1000)
    assert penalty_amount(D("3333.33"), D("7.5")) == D("250.00")


def test_charges_full_rent_when_nothing_paid(client, acme, owner_engine):
    tid = _enrol(client, acme, 0)
    inv = _run(client)[tid]
    assert inv["due_on"] == NOV_DUE.isoformat()
    out = _apply(acme, NOV_DUE + timedelta(days=1))
    assert out == [(tid, inv["id"], Decimal("1900.00"))]
    (p,) = _penalties(owner_engine, acme)
    assert (p.amount, p.base_amount, p.rate, p.entry_date) == (
        Decimal("1900.00"), Decimal("19000.00"), Decimal("10.00"), date(2026, 11, 7))
    e = client.get(f"/api/tenancies/{tid}/ledger").json()[-1]
    assert (e["entry_type"], e["category"], e["amount"], e["entry_date"], e["invoice_id"]) == (
        "charge", "late_penalty", "1900.00", "2026-11-07", inv["id"])
    assert e["description"] == (
        f"Late payment penalty — {inv['number']} (10% of KES 19,000.00)")
    with owner_engine.begin() as c:
        a = c.execute(text("select actor_user_id, entity_type, entity_id from audit_log "
                           "where action = 'late_penalty.charged'")).one()
    assert a.actor_user_id is None and a.entity_type == "late_penalty"


def test_description_rate_without_trailing_zeros(client, acme, owner_engine):
    _company(owner_engine, acme, late_penalty_rate=Decimal("7.5"))
    tid = _enrol(client, acme, 0)
    inv = _run(client)[tid]
    _apply(acme, NOV_DUE + timedelta(days=1))
    e = client.get(f"/api/tenancies/{tid}/ledger").json()[-1]
    assert e["description"] == (
        f"Late payment penalty — {inv['number']} (7.5% of KES 19,000.00)")
    assert e["amount"] == "1425.00"


def test_partial_payment(client, acme, owner_engine):
    tid = _enrol(client, acme, 0)
    _run(client)
    _pay(acme, tid, "15000", ref="P1", paid_at=datetime(2026, 11, 5, 9))
    _apply(acme, date(2026, 11, 10))
    assert _amounts(owner_engine, acme) == {tid: Decimal("400.00")}


def test_no_penalty_when_paid_or_credit(client, acme, owner_engine):
    full = _enrol(client, acme, 0)
    over = _enrol(client, acme, 1)
    _run(client)
    _pay(acme, full, "19000", ref="P1", paid_at=datetime(2026, 11, 5, 9))
    _pay(acme, over, "25000", ref="P2", paid_at=datetime(2026, 11, 5, 9))
    assert _apply(acme, date(2026, 11, 10)) == []
    assert _penalties(owner_engine, acme) == []


def test_old_arrears_paid_first(client, acme, owner_engine):
    tid = _enrol(client, acme, 0, pay_move_in=False)
    _pay(acme, tid, "16000", ref="MI")  # move-in (19,000) leaves 3,000 unpaid
    _run(client)
    _pay(acme, tid, "19000", ref="P1", paid_at=datetime(2026, 11, 5, 9))
    _apply(acme, date(2026, 11, 10))
    assert _amounts(owner_engine, acme) == {tid: Decimal("300.00")}


def test_base_capped_at_rent(client, acme, owner_engine):
    tid = _enrol(client, acme, 0, pay_move_in=False)  # 19,000 unpaid
    with owner_engine.begin() as c:
        c.execute(text("insert into ledger_entries (company_id, tenancy_id, entry_date, "
                       "entry_type, category, amount) values (:c, :t, '2026-10-01', "
                       "'opening_balance', 'opening_balance', 31000)"),
                  {"c": acme["company"], "t": tid})
    _run(client)
    _apply(acme, date(2026, 11, 10))
    (p,) = _penalties(owner_engine, acme)
    assert (p.amount, p.base_amount) == (Decimal("1900.00"), Decimal("19000.00"))


def test_water_not_in_base(client, acme, owner_engine):
    a = _enrol(client, acme, 0, opening_reading="10")
    b = _enrol(client, acme, 1, opening_reading="10")
    CLOCK["today"] = date(2026, 10, 27)
    r = client.post("/api/readings/bulk", json={"reading_date": "2026-10-27", "readings": [
        {"unit_id": acme["units"][0], "value": "15"},
        {"unit_id": acme["units"][1], "value": "15"}]})
    assert r.status_code == 200, r.text
    invs = _run(client)
    assert [(ln["category"], ln["amount"]) for ln in invs[a]["lines"]] == [
        ("rent", "19000.00"), ("water", "900.00")]
    _pay(acme, a, "19000", ref="PA", paid_at=datetime(2026, 11, 6, 9))  # balance 900
    _pay(acme, b, "18000", ref="PB", paid_at=datetime(2026, 11, 6, 9))  # balance 1,900
    _apply(acme, date(2026, 11, 10))
    assert _amounts(owner_engine, acme) == {b: Decimal("100.00")}


def test_payment_on_due_day_counts(client, acme, owner_engine):
    on_time = _enrol(client, acme, 0)
    late = _enrol(client, acme, 1)
    _run(client)
    _pay(acme, on_time, "19000", ref="P1", paid_at=datetime(2026, 11, 6, 23, 30))
    _pay(acme, late, "19000", ref="P2", paid_at=datetime(2026, 11, 7, 0, 30))
    _apply(acme, date(2026, 11, 8))
    assert _amounts(owner_engine, acme) == {late: Decimal("1900.00")}


def test_not_before_due_passed(client, acme, owner_engine):
    _enrol(client, acme, 0)
    _run(client)
    assert _apply(acme, NOV_DUE) == []
    assert _penalties(owner_engine, acme) == []


def test_rerun_charges_once(client, acme, owner_engine):
    tid = _enrol(client, acme, 0)
    _run(client)
    assert len(_apply(acme, date(2026, 11, 7))) == 1
    assert _apply(acme, date(2026, 11, 7)) == []
    assert _apply(acme, date(2026, 11, 8)) == []
    assert len(_penalties(owner_engine, acme)) == 1
    with owner_engine.begin() as c:
        assert c.execute(text("select count(*) from ledger_entries where tenancy_id = :t "
                              "and category = 'late_penalty'"), {"t": tid}).scalar() == 1


def test_unique_invoice_constraint(client, acme, owner_engine):
    _enrol(client, acme, 0)
    _run(client)
    _apply(acme, date(2026, 11, 7))
    with pytest.raises(IntegrityError) as ei, owner_engine.begin() as c:
        c.execute(text("insert into late_penalties (company_id, tenancy_id, invoice_id, rate, "
                       "base_amount, amount) select company_id, tenancy_id, invoice_id, rate, "
                       "base_amount, amount from late_penalties"))
    assert ei.value.orig.diag.constraint_name == "late_penalties_invoice_id_key"


def test_catch_up_after_downtime(client, acme, owner_engine):
    tid = _enrol(client, acme, 0)
    nov = _run(client)[tid]
    dec = _run(client, today=date(2026, 11, 27))[tid]
    assert dec["due_on"] == "2026-12-06"
    out = _apply(acme, NOV_DUE + timedelta(days=40))
    assert [i for _, i, _ in out] == [nov["id"], dec["id"]]
    assert [(p.invoice_id, p.amount, p.entry_date) for p in _penalties(owner_engine, acme)] == [
        (nov["id"], Decimal("1900.00"), date(2026, 11, 7)),
        (dec["id"], Decimal("1900.00"), date(2026, 12, 7))]


def test_skips_invoices_due_before_since(client, acme, owner_engine):
    _company(owner_engine, acme, late_penalty_since=date(2026, 11, 7))
    tid = _enrol(client, acme, 0)
    _run(client)
    dec = _run(client, today=date(2026, 11, 27))[tid]
    _apply(acme, date(2026, 12, 20))
    assert [p.invoice_id for p in _penalties(owner_engine, acme)] == [dec["id"]]


def test_skips_void_move_in_final_and_ended(client, acme, owner_engine):
    voided = _enrol(client, acme, 0)
    unpaid_move_in = _enrol(client, acme, 1, pay_move_in=False)  # due 8 Oct, never paid
    final = _enrol(client, acme, 2, opening_reading="10")
    ended = _enrol(client, acme, 3)
    assert _apply(acme, date(2026, 10, 26)) == []  # a move-in invoice is never penalised
    CLOCK["today"] = date(2026, 10, 27)
    r = client.post("/api/readings/bulk", json={"reading_date": "2026-10-27", "readings": [
        {"unit_id": acme["units"][2], "value": "15"}]})
    assert r.status_code == 200, r.text
    invs = _run(client)
    r = client.post(f"/api/invoices/{invs[voided]['id']}/void", json={"reason": "Wrong"})
    assert r.status_code == 200, r.text
    CLOCK["today"] = date(2026, 11, 20)
    r = client.post(f"/api/tenancies/{final}/end",
                    json={"end_date": "2026-11-20", "final_reading": "16"})
    assert r.status_code == 200 and r.json()["final_invoice_id"], r.text
    r = client.post(f"/api/tenancies/{ended}/end", json={"end_date": "2026-11-06"})
    assert r.status_code == 200, r.text
    # only the November invoice of the tenancy still in place is charged
    assert [(t, i) for t, i, _ in _apply(acme, date(2026, 11, 21))] == [
        (unpaid_move_in, invs[unpaid_move_in]["id"])]


def test_skips_when_off_or_company_not_active(client, acme, owner_engine):
    _enrol(client, acme, 0)
    _run(client)
    _company(owner_engine, acme, late_penalty_rate=None)
    assert _apply(acme, date(2026, 11, 10)) == []
    _company(owner_engine, acme, late_penalty_rate=10, status="suspended")
    assert _apply(acme, date(2026, 11, 10)) == []
    _company(owner_engine, acme, status="active")
    assert len(_apply(acme, date(2026, 11, 10))) == 1


def test_late_issued_invoice_uses_its_due_on(client, acme, owner_engine):
    tid = _enrol(client, acme, 0, start_date="2026-08-01")
    sep = _run(client, today=date(2026, 10, 1), period="2026-09-01")[tid]
    assert sep["due_on"] == "2026-10-08"
    assert _apply(acme, date(2026, 10, 8)) == []
    assert [i for _, i, _ in _apply(acme, date(2026, 10, 9))] == [sep["id"]]


def _waive(acme, invoice_id, reason="Goodwill"):
    with AppSession() as db:
        set_context(db, company_id=acme["company"], user_id=acme["user"])
        p = db.query(LatePenalty).filter_by(invoice_id=invoice_id).one()
        penalties.waive_penalty(db, p, reason=reason, actor_user_id=acme["user"])
        db.commit()


def test_waive(client, acme, owner_engine):
    tid = _enrol(client, acme, 0)
    inv = _run(client)[tid]
    before = _balance(client, tid)
    _apply(acme, date(2026, 11, 7))
    assert _balance(client, tid) == before + Decimal(1900)
    CLOCK["today"] = date(2026, 11, 9)
    _waive(acme, inv["id"])
    e = client.get(f"/api/tenancies/{tid}/ledger").json()[-1]
    assert (e["entry_type"], e["category"], e["amount"], e["entry_date"], e["invoice_id"]) == (
        "adjustment", "late_penalty", "-1900.00", "2026-11-09", inv["id"])
    assert _balance(client, tid) == before
    with owner_engine.begin() as c:
        p = c.execute(text("select * from late_penalties")).one()
        assert p.waived_at is not None and p.waived_by == acme["user"]
        assert p.waive_reason == "Goodwill" and p.waive_entry_id == e["id"]
        a = c.execute(text("select actor_user_id, entity_id, data from audit_log "
                           "where action = 'late_penalty.waived'")).one()
        assert (a.actor_user_id, a.entity_id) == (acme["user"], p.id)
        assert a.data["reason"] == "Goodwill"
    with pytest.raises(DomainError) as ei:
        _waive(acme, inv["id"])
    assert (ei.value.status, ei.value.code) == (409, "penalty_already_waived")
    assert _balance(client, tid) == before


def test_void_waives_penalty(client, acme, owner_engine):
    tid = _enrol(client, acme, 0)
    inv = _run(client)[tid]
    _apply(acme, date(2026, 11, 7))
    CLOCK["today"] = date(2026, 11, 8)
    r = client.post(f"/api/invoices/{inv['id']}/void", json={"reason": "Billed twice"})
    assert r.status_code == 200, r.text
    with owner_engine.begin() as c:
        p = c.execute(text("select * from late_penalties")).one()
    assert p.waived_at is not None and p.waive_reason == "Invoice voided"
    assert _balance(client, tid) == Decimal(0)


def test_only_late_tenancies_are_locked(client, acme, owner_engine, monkeypatch):
    on_time = _enrol(client, acme, 0)
    late = _enrol(client, acme, 1)
    _run(client)
    _pay(acme, on_time, "19000", ref="P1", paid_at=datetime(2026, 11, 5, 9))
    locked = []
    real = service.lock_tenancies
    monkeypatch.setattr(service, "lock_tenancies",
                        lambda db, ids: (locked.append(list(ids)), real(db, ids))[1])
    _apply(acme, date(2026, 11, 7))
    assert locked == [[late]]
    assert _amounts(owner_engine, acme) == {late: Decimal("1900.00")}
    locked.clear()
    assert _apply(acme, date(2026, 11, 8)) == []
    assert locked == []  # nothing left to charge: nothing locked


def test_invoices_due_more_than_90_days_ago_are_not_charged(client, acme, owner_engine):
    tid = _enrol(client, acme, 0)
    inv = _run(client)[tid]
    assert _apply(acme, NOV_DUE + timedelta(days=91)) == []
    assert [i for _, i, _ in _apply(acme, NOV_DUE + timedelta(days=90))] == [inv["id"]]


def test_reversed_payment_does_not_count_as_paid(client, acme, owner_engine):
    tid = _enrol(client, acme, 0)
    _run(client)
    pid = _pay(acme, tid, "19000", ref="P1", paid_at=datetime(2026, 11, 5, 9))
    assert _apply(acme, date(2026, 11, 7)) == []
    CLOCK["today"] = date(2026, 11, 8)
    with AppSession() as db:
        set_context(db, company_id=acme["company"], user_id=acme["user"])
        service.reverse_payment(db, pid, reason="Bounced", actor_user_id=acme["user"])
        db.commit()
    assert _apply(acme, date(2026, 11, 8)) == [(tid, ANY, Decimal("1900.00"))]


def _penalty_id(owner_engine, acme):
    with owner_engine.begin() as c:
        return c.execute(text("select id from late_penalties where company_id = :c"),
                         {"c": acme["company"]}).scalar_one()


def _late_tenancy(client, acme):
    tid = _enrol(client, acme, 0)
    _run(client)
    _apply(acme, NOV_DUE + timedelta(days=1))
    return tid


def test_waive_endpoint_admin_only(client, acme, owner_engine):
    tid = _late_tenancy(client, acme)
    pid = _penalty_id(owner_engine, acme)
    before = _balance(client, tid)
    with owner_engine.begin() as c:
        s = make_user(c, "s@palasy.co.ke")
        add_membership(c, acme["company"], s, "company_staff")
    login(client, "s@palasy.co.ke")
    assert client.post(f"/api/penalties/{pid}/waive", json={"reason": "x"}).status_code == 403
    login(client, "a@palasy.co.ke")
    for bad in ("", "   ", "x" * 201):
        r = client.post(f"/api/penalties/{pid}/waive", json={"reason": bad})
        assert r.status_code == 422, bad
    r = client.post(f"/api/penalties/{pid}/waive", json={"reason": "  Goodwill  "})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"] == pid and body["amount"] == "1900.00"
    assert body["waive_reason"] == "Goodwill" and body["waived_at"]
    assert _balance(client, tid) == before - Decimal(1900)
    r = client.post(f"/api/penalties/{pid}/waive", json={"reason": "again"})
    assert (r.status_code, r.json()["detail"]) == (409, "penalty_already_waived")


def test_waive_other_company_404(client, acme, owner_engine):
    _late_tenancy(client, acme)
    pid = _penalty_id(owner_engine, acme)
    with owner_engine.begin() as c:
        co = make_company(c, "Other Ltd")
        u = make_user(c, "o@other.co.ke")
        add_membership(c, co, u, "company_admin")
    login(client, "o@other.co.ke")
    r = client.post(f"/api/penalties/{pid}/waive", json={"reason": "x"})
    assert r.status_code == 404
    assert client.post("/api/penalties/999999/waive", json={"reason": "x"}).status_code == 404


def test_ledger_shows_penalty_id(client, acme, owner_engine):
    tid = _late_tenancy(client, acme)
    pid = _penalty_id(owner_engine, acme)
    rows = client.get(f"/api/tenancies/{tid}/ledger").json()
    pen = [e for e in rows if e["category"] == "late_penalty"]
    assert len(pen) == 1
    assert (pen[0]["penalty_id"], pen[0]["penalty_waived"]) == (pid, False)
    assert all(e["penalty_id"] is None and e["penalty_waived"] is False
               for e in rows if e is not pen[0])
    assert client.post(f"/api/penalties/{pid}/waive", json={"reason": "ok"}).status_code == 200
    rows = client.get(f"/api/tenancies/{tid}/ledger").json()
    pen = [e for e in rows if e["penalty_id"] is not None]
    assert len(pen) == 1 and pen[0]["entry_type"] == "charge" and pen[0]["penalty_waived"] is True


# --- voiding an invoice with a penalty is admin-only --------------------------------------

def _login_staff(client, owner_engine, acme):
    with owner_engine.begin() as c:
        s = make_user(c, "s@palasy.co.ke")
        add_membership(c, acme["company"], s, "company_staff")
    login(client, "s@palasy.co.ke")


def _void(client, invoice_id):
    return client.post(f"/api/invoices/{invoice_id}/void", json={"reason": "Billed twice"})


def test_staff_cannot_void_invoice_with_unwaived_penalty(client, acme, owner_engine):
    tid = _enrol(client, acme, 0)
    inv = _run(client)[tid]
    _apply(acme, NOV_DUE + timedelta(days=1))
    before = _balance(client, tid)
    _login_staff(client, owner_engine, acme)
    CLOCK["today"] = date(2026, 11, 8)
    r = _void(client, inv["id"])
    assert (r.status_code, r.json()["detail"]) == (403, "penalty_void_admin_only")
    assert client.get(f"/api/invoices/{inv['id']}").json()["status"] == "open"
    assert _balance(client, tid) == before
    with owner_engine.begin() as c:
        p = c.execute(text("select waived_at from late_penalties")).one()
        assert p.waived_at is None
        assert c.execute(text("select count(*) from audit_log "
                              "where action = 'invoice.voided'")).scalar_one() == 0
    login(client, "a@palasy.co.ke")
    r = _void(client, inv["id"])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "void"
    assert _balance(client, tid) == Decimal(0)


def test_staff_can_void_invoice_with_waived_penalty(client, acme, owner_engine):
    tid = _enrol(client, acme, 0)
    inv = _run(client)[tid]
    _apply(acme, NOV_DUE + timedelta(days=1))
    CLOCK["today"] = date(2026, 11, 8)
    _waive(acme, inv["id"])
    _login_staff(client, owner_engine, acme)
    r = _void(client, inv["id"])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "void"
    assert _balance(client, tid) == Decimal(0)


def test_staff_can_void_invoice_with_no_penalty(client, acme, owner_engine):
    tid = _enrol(client, acme, 0)
    inv = _run(client)[tid]
    _login_staff(client, owner_engine, acme)
    r = _void(client, inv["id"])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "void"


# --- PUT /api/company keeps the rate when the field is omitted ----------------------------

def test_put_without_rate_keeps_rate_and_since(client, owner_engine):
    _setup(owner_engine, client)
    assert _put(client, "10").status_code == 200
    clock.today = lambda: date(2026, 11, 5)
    r = client.put("/api/company", json={**SETTINGS, "water_rate": "200.00"})
    assert r.status_code == 200, r.text
    assert (r.json()["late_penalty_rate"], r.json()["late_penalty_since"]) == (
        "10.00", "2026-10-01")
    assert r.json()["water_rate"] == "200.00"
    r = _put(client, None)
    assert (r.json()["late_penalty_rate"], r.json()["late_penalty_since"]) == (None, None)


def test_grace_days_delay_the_charge_not_the_deadline(client, acme, owner_engine):
    """With 3 grace days, a payment dated on the due day but recorded later (statement import)
    stops the penalty; a payment dated after the due day does not. The charge is still dated
    due_on + 1."""
    _company(owner_engine, acme, late_penalty_grace_days=3)
    on_time = _enrol(client, acme, 0)
    late = _enrol(client, acme, 1)
    _run(client)
    for day in (7, 8, 9):
        assert _apply(acme, date(2026, 11, day)) == []
    # imported on the 9th: one dated the due day, one dated after it
    _pay(acme, on_time, "19000", ref="P1", paid_at=datetime(2026, 11, 6, 15, 0))
    _pay(acme, late, "19000", ref="P2", paid_at=datetime(2026, 11, 8, 9, 0))
    _apply(acme, date(2026, 11, 10))
    assert _amounts(owner_engine, acme) == {late: Decimal("1900.00")}
    (p,) = _penalties(owner_engine, acme)
    assert p.entry_date == date(2026, 11, 7)
