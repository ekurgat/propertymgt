"""Payments, suspense, statement import, reversal, dashboard and reports (Task 4)."""

import io
import threading
import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import text

from app import clock
from app.billing import service
from app.db import AppSession, set_context
from app.emailer import ConsoleEmailSender, get_email_sender
from app.errors import DomainError
from app.main import app
from app.payments import statements
from app.reports.service import age_entries
from tests.factories import add_membership, login, make_company, make_user

SAMPLE = Path(__file__).parent / "data" / "mpesa_statement_sample.csv"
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
def co(owner_engine, client):
    """Company, property 'Elim Springs' with units 508, 509, 510; Stephen (account 0015080106)
    in 508 and Jane (A1001, allocated) in 509 from 1 Oct, rent 19000, no deposit."""
    with owner_engine.begin() as c:
        cid = make_company(c, "Palasy Ltd")
        user = make_user(c, "a@palasy.co.ke")
        add_membership(c, cid, user, "company_admin")
    login(client, "a@palasy.co.ke")
    pid = client.post("/api/properties", json={"name": "Elim Springs"}).json()["id"]
    units = [client.post(f"/api/properties/{pid}/units", json={
        "label": label, "unit_type": "two_bedroom", "default_rent": "19000"}).json()["id"]
        for label in ("508", "509", "510")]
    steve = _enrol(client, units[0], account_number="0015080106")
    jane = _enrol(client, units[1], full_name="Jane Wanjiku", email="jane@x.com")
    assert jane["account_number"] == "A1001"
    return {"company": cid, "user": user, "property": pid, "units": units,
            "steve": steve, "jane": jane}


def _enrol(client, uid, **kw):
    body = {"full_name": "Stephen Kosgey", "email": "steve@x.com", "unit_id": uid,
            "start_date": "2026-10-01", "deposit_amount": "0", **kw}
    r = client.post("/api/tenants/enrol", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _pay(client, tenancy_id, amount, ref=None, paid_at="2026-10-02T10:00:00", **kw):
    return client.post("/api/payments", json={
        "tenancy_id": tenancy_id, "amount": amount, "paid_at": paid_at, "method": "mpesa",
        "reference": ref, **kw})


def _upload(client, content: bytes, name="statement.csv", ctype="text/csv"):
    return client.post("/api/statements", files={"file": (name, content, ctype)})


def _balance(client, tenancy_id) -> str:
    ledger = client.get(f"/api/tenancies/{tenancy_id}/ledger").json()
    return ledger[-1]["balance"] if ledger else "0.00"


def _ledger(owner_engine, tenancy_id):
    with owner_engine.connect() as c:
        return [tuple(r) for r in c.execute(text(
            "select entry_type, category, amount, entry_date from ledger_entries "
            "where tenancy_id = :t order by id"), {"t": tenancy_id})]


def _run(client, period_today: date) -> dict:
    """Generate and issue the next month's run on `period_today`."""
    CLOCK["today"] = period_today
    run = client.post("/api/billing-runs", json={})
    assert run.status_code == 201, run.text
    r = client.post(f"/api/billing-runs/{run.json()['id']}/issue")
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- manual payments

def test_manual_payment_matched_to_open_invoice(client, co, sender, owner_engine):
    tid = co["steve"]["tenancy_id"]
    r = _pay(client, tid, "5000", ref="qkr9xyz", paid_at="2026-10-02T23:30:00",
             payer_name="Stephen", payer_phone="0722685065")
    assert r.status_code == 201, r.text
    p = r.json()
    assert (p["status"], p["source"], p["amount"], p["reference"], p["invoice_id"],
            p["invoice_number"], p["tenant_name"], p["account_number"], p["unit_label"]) == (
        "matched", "manual", "5000.00", "qkr9xyz", co["steve"]["invoice_id"],
        co["steve"]["invoice_number"], "Stephen Kosgey", "0015080106", "508")
    # naive paid_at is Nairobi local time: the ledger date stays 2 Oct
    assert _ledger(owner_engine, tid)[-1] == (
        "payment", "payment", Decimal("-5000.00"), date(2026, 10, 2))
    assert _balance(client, tid) == "14000.00"
    assert [(e.to, e.subject) for e in sender.sent] == [
        ("steve@x.com", "Payment received: KSh 5,000.00")]
    assert "balance is now KSh 14,000.00" in sender.sent[0].body
    inv = client.get(f"/api/invoices/{co['steve']['invoice_id']}").json()
    assert (inv["paid"], inv["balance_due"]) == ("5000.00", "14000.00")

    # duplicate guard is case-insensitive; amount must be > 0; unknown tenancy is 404
    assert _pay(client, tid, "1", ref=" QKR9XYZ ").json() == {"detail": "duplicate_reference"}
    r = _pay(client, tid, "0")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_amount"})
    assert _pay(client, 999999, "10").status_code == 404
    with owner_engine.connect() as c:
        assert c.execute(text("select count(*) from payments")).scalar() == 1
        assert c.execute(text(
            "select count(*) from audit_log where action = 'payment.recorded'")).scalar() == 1


def test_tenant_without_email_gets_no_email(client, co, sender):
    t = _enrol(client, co["units"][2], full_name="No Mail", email=None)
    assert _pay(client, t["tenancy_id"], "100").status_code == 201
    assert sender.sent == []


def test_list_payments_filters(client, co):
    s, j = co["steve"]["tenancy_id"], co["jane"]["tenancy_id"]
    assert _pay(client, s, "100", ref="R1", paid_at="2026-10-02T10:00:00").status_code == 201
    assert _pay(client, j, "200", ref="R2", paid_at="2026-10-05T10:00:00").status_code == 201
    pid3 = _pay(client, j, "300", ref="R3", paid_at="2026-10-31T23:59:00").json()["id"]
    client.post(f"/api/payments/{pid3}/reverse", json={"reason": "bounced"})

    def refs(qs=""):
        r = client.get(f"/api/payments{qs}")
        assert r.status_code == 200, r.text
        return [p["reference"] for p in r.json()]

    assert refs() == ["R3", "R2", "R1"]
    assert refs("?status=reversed") == ["R3"]
    assert refs("?status=matched") == ["R2", "R1"]
    assert refs("?q=jane") == ["R3", "R2"]
    assert refs("?q=0015080") == ["R1"]
    assert refs("?from=2026-10-03&to=2026-10-31") == ["R3", "R2"]  # to is inclusive (Nairobi)
    assert refs("?to=2026-10-04") == ["R1"]
    assert client.get("/api/payments?status=bogus").status_code == 422


# ---------------------------------------------------------------- statements

def test_statement_preview_and_commit(client, co, sender, owner_engine):
    CLOCK["today"] = date(2026, 11, 12)
    s, j = co["steve"]["tenancy_id"], co["jane"]["tenancy_id"]
    # recorded by hand before the upload: the statement row with this receipt is a duplicate
    assert _pay(client, s, "1200.50", ref="qkr1aaa118").status_code == 201
    sender.sent.clear()

    r = _upload(client, SAMPLE.read_bytes())
    assert r.status_code == 201, r.text
    imp = r.json()
    assert imp["status"] == "preview" and imp["filename"] == "statement.csv"
    assert imp["counts"] == {"total": 8, "matched": 2, "unmatched": 1, "duplicate": 2,
                             "invalid": 3}
    rows = {(x["line"], x["reference"]): x for x in imp["rows"]}
    got = [(line, ref, x["status"], x["reason"], x["tenancy_id"])
           for (line, ref), x in rows.items()]
    assert got == [
        (6, "QKR1AAA111", "matched", None, s),
        (7, "QKR1AAA112", "matched", None, j),  # " a1001 " matches A1001
        (8, "QKR1AAA113", "unmatched", None, None),
        (9, "QKR1AAA111", "duplicate", "repeated_in_file", None),
        (12, "QKR1AAA116", "invalid", "invalid_date", None),
        (13, "QKR1AAA117", "invalid", "invalid_amount", None),
        (14, "QKR1AAA118", "duplicate", "reference_exists", None),
        (15, None, "invalid", "missing_reference", None),
    ]  # lines 10 (withdrawal) and 11 (failed) are skipped
    first = rows[(6, "QKR1AAA111")]
    assert (first["amount"], first["paid_at"], first["account_ref"], first["payer_name"],
            first["payer_phone"], first["tenant_name"], first["unit_label"]) == (
        "20300.00", "2026-11-05T14:32:10+03:00", "0015080106", "STEPHEN KOSGEY",
        "254722685065", "Stephen Kosgey", "508")
    assert rows[(14, "QKR1AAA118")]["paid_at"] == "2026-11-05T16:20:00+03:00"  # dd/mm/yyyy
    with owner_engine.connect() as c:  # a preview creates no payments
        assert c.execute(text("select count(*) from payments")).scalar() == 1

    r = client.post(f"/api/statements/{imp['id']}/commit")
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "committed" and done["committed_at"]
    assert done["counts"] == imp["counts"]
    created = {x["reference"]: x["payment_id"] for x in done["rows"] if x["payment_id"]}
    assert set(created) == {"QKR1AAA111", "QKR1AAA112", "QKR1AAA113"}
    pays = {p["reference"]: p for p in client.get("/api/payments").json()}
    assert {k: (pays[k]["status"], pays[k]["source"], pays[k]["tenancy_id"],
                pays[k]["statement_import_id"]) for k in created} == {
        "QKR1AAA111": ("matched", "statement", s, imp["id"]),
        "QKR1AAA112": ("matched", "statement", j, imp["id"]),
        "QKR1AAA113": ("unmatched", "statement", None, imp["id"]),
    }
    sus = pays["QKR1AAA113"]
    assert (sus["account_ref"], sus["payer_name"], sus["payer_phone"], sus["invoice_id"]) == (
        "HOUSE 12", "PETER OTIENO", "254733000333", None)
    assert pays["QKR1AAA111"]["invoice_id"] == co["steve"]["invoice_id"]
    assert _ledger(owner_engine, s)[-1] == ("payment", "payment", Decimal("-20300.00"),
                                            date(2026, 11, 5))
    assert sorted(e.to for e in sender.sent) == ["jane@x.com", "steve@x.com"]

    r = client.post(f"/api/statements/{imp['id']}/commit")
    assert (r.status_code, r.json()) == (409, {"detail": "statement_committed"})
    # uploading the same statement again: everything already recorded is a duplicate
    again = _upload(client, SAMPLE.read_bytes()).json()
    assert again["counts"] == {"total": 8, "matched": 0, "unmatched": 0, "duplicate": 5,
                               "invalid": 3}


def test_duplicate_guard_across_manual_and_statement(client, co, owner_engine):
    """A receipt recorded by hand between preview and commit is skipped at commit, and a
    receipt imported from a statement cannot be entered by hand."""
    s = co["steve"]["tenancy_id"]
    imp = _upload(client, SAMPLE.read_bytes()).json()
    assert imp["counts"]["matched"] == 3  # QKR1AAA118 is still new
    assert _pay(client, s, "20300", ref="Qkr1aaa111").status_code == 201
    done = client.post(f"/api/statements/{imp['id']}/commit").json()
    row = next(x for x in done["rows"] if x["line"] == 6)
    assert (row["status"], row["reason"], row["payment_id"]) == (
        "duplicate", "reference_exists", None)
    assert done["counts"]["matched"] == 2
    with owner_engine.connect() as c:
        refs = c.execute(text("select upper(reference), source from payments "
                              "order by id")).all()
    assert [tuple(x) for x in refs] == [
        ("QKR1AAA111", "manual"), ("QKR1AAA112", "statement"), ("QKR1AAA113", "statement"),
        ("QKR1AAA118", "statement")]
    r = _pay(client, s, "1", ref="qkr1aaa113")
    assert (r.status_code, r.json()) == (409, {"detail": "duplicate_reference"})


def test_commit_survives_duplicate_raised_by_the_unique_index(client, co, monkeypatch):
    """Race backstop: a duplicate the re-check misses (e.g. inserted concurrently) is caught by
    the unique index in a savepoint; that row becomes a duplicate and the rest commit."""
    from app.payments import statements

    imp = _upload(client, SAMPLE.read_bytes()).json()
    assert _pay(client, co["steve"]["tenancy_id"], "1", ref="QKR1AAA112").status_code == 201
    monkeypatch.setattr(statements, "classify", lambda db, rows: rows)  # stale preview
    r = client.post(f"/api/statements/{imp['id']}/commit")
    assert r.status_code == 200, r.text
    by_line = {x["line"]: x for x in r.json()["rows"]}
    assert (by_line[7]["status"], by_line[7]["reason"], by_line[7]["payment_id"]) == (
        "duplicate", "reference_exists", None)
    assert by_line[6]["payment_id"] and by_line[8]["payment_id"] and by_line[14]["payment_id"]
    refs = [p["reference"] for p in client.get("/api/payments").json()]
    assert sorted(refs) == ["QKR1AAA111", "QKR1AAA112", "QKR1AAA113", "QKR1AAA118"]


def test_statement_xlsx(client, co):
    wb = Workbook()
    ws = wb.active
    ws.append(["Account Statement"])
    ws.append([])
    ws.append(["Receipt No", "Completion Time", "Details", "Transaction Status", "Paid In",
               "Withdrawn", "Other Party Info", "Account No."])
    ws.append(["QXL1", datetime(2026, 11, 3, 8, 0), "Pay Bill", "Completed", 19000, None,
               "254722685065 - STEPHEN KOSGEY", "0015080106"])
    ws.append(["QXL2", "2026-11-04 09:00:00", "Pay Bill", "Completed", "1,250.50", None,
               "JANE", "A1001"])
    buf = io.BytesIO()
    wb.save(buf)
    r = _upload(client, buf.getvalue(), name="Statement.XLSX",
                ctype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert r.status_code == 201, r.text
    rows = r.json()["rows"]
    assert [(x["reference"], x["status"], x["amount"], x["paid_at"], x["payer_name"],
             x["payer_phone"]) for x in rows] == [
        ("QXL1", "matched", "19000.00", "2026-11-03T08:00:00+03:00", "STEPHEN KOSGEY",
         "254722685065"),
        ("QXL2", "matched", "1250.50", "2026-11-04T09:00:00+03:00", "JANE", None)]


def test_statement_upload_errors(client, co, monkeypatch):
    from app.payments import statements

    monkeypatch.setattr(statements, "MAX_BYTES", 1000)
    r = _upload(client, b"x" * 1001)
    assert (r.status_code, r.json()) == (413, {"detail": "file_too_large"})
    r = _upload(client, b"%PDF-1.4", name="statement.pdf", ctype="application/pdf")
    assert (r.status_code, r.json()) == (415, {"detail": "unsupported_file"})
    r = _upload(client, b"PK\x03\x04garbage", name="statement.xlsx")
    assert (r.status_code, r.json()) == (415, {"detail": "unsupported_file"})
    r = _upload(client, b"Date,Amount\n2026-11-01,100\n")
    assert (r.status_code, r.json()) == (422, {"detail": "statement_header_not_found"})
    r = _upload(client, b"Receipt No.,Details\nQ1,x\n")
    assert (r.status_code, r.json()) == (422, {"detail": "statement_columns_missing"})


def test_statement_real_size_limit_is_5mb():
    from app.payments import statements

    assert statements.MAX_BYTES == 5 * 1024 * 1024


# ---------------------------------------------------------------- suspense: assign

def test_assign_unmatched_payment(client, co, sender, owner_engine):
    CLOCK["today"] = date(2026, 11, 12)
    imp = _upload(client, SAMPLE.read_bytes()).json()
    client.post(f"/api/statements/{imp['id']}/commit")
    sus = client.get("/api/payments?status=unmatched").json()
    assert [p["reference"] for p in sus] == ["QKR1AAA113"]
    pid = sus[0]["id"]
    # meanwhile the Dec run is issued: the payment goes to the invoice open *now*
    dec = _run(client, date(2026, 11, 27))
    jane_dec = next(i for i in dec["invoices"] if i["tenancy_id"] == co["jane"]["tenancy_id"])
    sender.sent.clear()

    j = co["jane"]["tenancy_id"]
    r = client.post(f"/api/payments/{pid}/assign", json={"tenancy_id": j})
    assert r.status_code == 200, r.text
    p = r.json()
    assert (p["status"], p["tenancy_id"], p["invoice_id"], p["account_ref"]) == (
        "matched", j, jane_dec["id"], "HOUSE 12")
    # the ledger entry is dated on the payment date, not the assignment date
    assert _ledger(owner_engine, j)[-1] == ("payment", "payment", Decimal("-1500.00"),
                                            date(2026, 11, 7))
    assert [e.to for e in sender.sent] == ["jane@x.com"]
    r = client.post(f"/api/payments/{pid}/assign", json={"tenancy_id": j})
    assert (r.status_code, r.json()) == (409, {"detail": "payment_not_unmatched"})
    r = client.post(f"/api/payments/{pid + 1000}/assign", json={"tenancy_id": j})
    assert r.status_code == 404
    with owner_engine.connect() as c:
        assert c.execute(text(
            "select count(*) from audit_log where action = 'payment.assigned'")).scalar() == 1


# ---------------------------------------------------------------- reversal

def test_reversal_on_closed_invoice_keeps_its_figures(client, co, owner_engine):
    """Ruling 1: pay 1000 on Nov, issue Dec (Nov closes), reverse → Nov unchanged, the
    tenancy balance rises by 1000 (dated today) and reaches the next invoice's B/F."""
    s = co["steve"]["tenancy_id"]
    assert _pay(client, s, "19000", ref="OCT").status_code == 201  # move-in paid
    _run(client, date(2026, 10, 27))
    nov_id = client.get("/api/invoices?period=2026-11-01&q=Stephen").json()[0]["id"]
    pid = _pay(client, s, "1000", ref="NOV1000", paid_at="2026-11-05T09:00:00").json()["id"]
    before_nov = client.get(f"/api/invoices/{nov_id}").json()
    assert (before_nov["paid"], before_nov["balance_due"]) == ("1000.00", "18000.00")
    _run(client, date(2026, 11, 27))
    dec_id = client.get("/api/invoices?period=2026-12-01&q=Stephen").json()[0]["id"]
    dec_before = client.get(f"/api/invoices/{dec_id}").json()
    assert dec_before["balance_bf"] == "18000.00"
    assert _balance(client, s) == "37000.00"

    CLOCK["today"] = date(2026, 12, 2)
    r = client.post(f"/api/payments/{pid}/reverse", json={"reason": "cheque bounced"})
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["reversal_reason"], r.json()["invoice_id"]) == (
        "reversed", "cheque bounced", nov_id)
    nov = client.get(f"/api/invoices/{nov_id}").json()
    keys = ("status", "balance_bf", "charges", "total", "paid", "balance_due")
    assert {k: nov[k] for k in keys} == {k: before_nov[k] for k in keys} | {"status": "closed"}
    assert [p["status"] for p in nov["payments"]] == ["reversed"]
    # the invoice list shows the same snapshot
    row = client.get("/api/invoices?period=2026-11-01&q=Stephen").json()[0]
    assert (row["paid"], row["balance_due"]) == ("1000.00", "18000.00")
    # Dec's issued figures are fixed too; the reversal is a new ledger entry dated today
    dec = client.get(f"/api/invoices/{dec_id}").json()
    assert {k: dec[k] for k in keys} == {k: dec_before[k] for k in keys}
    assert _ledger(owner_engine, s)[-1] == (
        "adjustment", "payment_reversal", Decimal("1000.00"), date(2026, 12, 2))
    assert _balance(client, s) == "38000.00"  # rose by 1000
    # ... and it is in the next invoice's B/F
    _run(client, date(2026, 12, 27))
    jan = client.get("/api/invoices?period=2027-01-01&q=Stephen").json()[0]
    assert jan["balance_bf"] == "38000.00"

    r = client.post(f"/api/payments/{pid}/reverse", json={"reason": "again"})
    assert (r.status_code, r.json()) == (409, {"detail": "payment_already_reversed"})
    assert client.post(f"/api/payments/{pid}/reverse", json={"reason": " "}).status_code == 422
    with owner_engine.connect() as c:
        audit = c.execute(text("select data from audit_log where action = 'payment.reversed'"
                               )).scalar_one()
    assert (audit["reason"], audit["previous_status"], audit["amount"]) == (
        "cheque bounced", "matched", "1000.00")


def test_reversal_on_open_invoice_and_void_reopen(client, co, owner_engine):
    s = co["steve"]["tenancy_id"]
    _run(client, date(2026, 10, 27))
    nov_id = client.get("/api/invoices?period=2026-11-01&q=Stephen").json()[0]["id"]
    pid = _pay(client, s, "2000", ref="P2000", paid_at="2026-11-02T09:00:00").json()["id"]
    assert client.get(f"/api/invoices/{nov_id}").json()["paid"] == "2000.00"
    CLOCK["today"] = date(2026, 11, 3)
    assert client.post(f"/api/payments/{pid}/reverse", json={"reason": "x"}).status_code == 200
    nov = client.get(f"/api/invoices/{nov_id}").json()
    assert (nov["status"], nov["paid"], nov["balance_due"]) == ("open", "0.00", "38000.00")
    assert _balance(client, s) == "38000.00"
    # with only a reversed payment it can be voided; the move-in invoice re-opens and its
    # paid figure is live again (the close snapshot is cleared)
    r = client.post(f"/api/invoices/{nov_id}/void", json={"reason": "wrong"})
    assert r.status_code == 200, r.text
    with owner_engine.connect() as c:
        snap = c.execute(text("select status, amount_paid_at_close from invoices where id = :i"),
                         {"i": co["steve"]["invoice_id"]}).one()
    assert tuple(snap) == ("open", None)


def test_reverse_unmatched_payment_has_no_ledger_entry(client, co, owner_engine):
    imp = _upload(client, SAMPLE.read_bytes()).json()
    client.post(f"/api/statements/{imp['id']}/commit")
    pid = client.get("/api/payments?status=unmatched").json()[0]["id"]
    r = client.post(f"/api/payments/{pid}/reverse", json={"reason": "not ours"})
    assert r.status_code == 200 and r.json()["status"] == "reversed"
    with owner_engine.connect() as c:
        assert c.execute(text("select count(*) from ledger_entries where payment_id = :p"),
                         {"p": pid}).scalar() == 0
    r = client.post(f"/api/payments/{pid}/assign", json={"tenancy_id": co["steve"]["tenancy_id"]})
    assert (r.status_code, r.json()) == (409, {"detail": "payment_not_unmatched"})


# ---------------------------------------------------------------- aging

def test_age_entries_allocation():
    d = date
    entries = [
        (d(2026, 8, 1), "deposit", Decimal(5000)),
        (d(2026, 8, 1), "rent", Decimal(10000)),
        (d(2026, 8, 2), "payment", Decimal(-7000)),  # deposit first: 8000 of Aug rent unpaid
        (d(2026, 8, 27), "rent", Decimal(10000)),
        (d(2026, 9, 27), "rent", Decimal(10000)),
        (d(2026, 10, 27), "rent", Decimal(10000)),
        (d(2026, 11, 20), "refund", Decimal(500)),
        (d(2026, 11, 25), "payment", Decimal(-3000)),  # later credits still pay oldest first
    ]
    a = age_entries(entries, d(2026, 11, 30))
    assert a.deposit_outstanding == Decimal(0)  # oldest debit, covered first
    assert a.buckets == {"days_0_30": Decimal(500), "days_31_60": Decimal(10000),
                         "days_61_90": Decimal(10000), "days_90_plus": Decimal(15000)}
    # same-date debits: the deposit is covered before that date's rent, whatever the order
    for lines in ([("deposit", 5000), ("rent", 1000)], [("rent", 1000), ("deposit", 5000)]):
        a = age_entries([(d(2026, 11, 1), c, Decimal(v)) for c, v in lines]
                        + [(d(2026, 11, 2), "payment", Decimal(-1500))], d(2026, 11, 30))
        assert (a.deposit_outstanding, a.buckets["days_0_30"]) == (Decimal(3500), Decimal(1000))
    # an earlier rent is still covered before a later deposit
    a = age_entries([(d(2026, 10, 1), "rent", Decimal(1000)),
                     (d(2026, 11, 1), "deposit", Decimal(3000)),
                     (d(2026, 11, 2), "payment", Decimal(-1500))], d(2026, 11, 30))
    assert (a.deposit_outstanding, sum(a.buckets.values())) == (Decimal(2500), Decimal(0))
    # a deposit application covers the unpaid deposit first ...
    a = age_entries([(d(2026, 11, 1), "deposit", Decimal(3000)),
                     (d(2026, 11, 1), "rent", Decimal(1000)),
                     (d(2026, 11, 2), "deposit_applied", Decimal(-500))], d(2026, 11, 30))
    assert (a.deposit_outstanding, a.buckets["days_0_30"]) == (Decimal(2500), Decimal(1000))
    # ... and so does a final invoice's negative "Deposit applied" line
    a = age_entries([(d(2026, 11, 1), "deposit", Decimal(3000)),
                     (d(2026, 11, 1), "rent", Decimal(1000)),
                     (d(2026, 11, 2), "deposit", Decimal(-500))], d(2026, 11, 30))
    assert (a.deposit_outstanding, a.buckets["days_0_30"]) == (Decimal(2500), Decimal(1000))
    # the remainder of an application beyond the unpaid deposit falls on rent, oldest first
    a = age_entries([(d(2026, 9, 1), "deposit", Decimal(3000)),
                     (d(2026, 9, 1), "rent", Decimal(1000)),
                     (d(2026, 9, 2), "payment", Decimal(-3500)),
                     (d(2026, 11, 1), "rent", Decimal(1000)),
                     (d(2026, 11, 2), "deposit_applied", Decimal(-1000))], d(2026, 11, 30))
    assert a.deposit_outstanding == 0
    assert a.buckets == {"days_0_30": Decimal(500), "days_31_60": Decimal(0),
                         "days_61_90": Decimal(0), "days_90_plus": Decimal(0)}
    # a tenancy in credit has nothing outstanding
    a = age_entries([(d(2026, 1, 1), "rent", Decimal(1000)),
                     (d(2026, 1, 1), "deposit", Decimal(1000)),
                     (d(2026, 1, 2), "payment", Decimal(-2500))], d(2026, 11, 30))
    assert sum(a.buckets.values()) == 0 and a.deposit_outstanding == 0


def test_bounced_cheque_keeps_original_charge_age(client, owner_engine):
    """Aug rent 10000 paid on 2 Aug, the payment reversed on 1 Dec: on 5 Dec the rent is
    90+ days unpaid (the reversal is not new 0–30 debt)."""
    with owner_engine.begin() as c:
        cid = make_company(c, "Cheque Ltd")
        add_membership(c, cid, make_user(c, "ch@x.com"), "company_admin")
    login(client, "ch@x.com")
    pid = client.post("/api/properties", json={"name": "Hill View"}).json()["id"]
    uid = client.post(f"/api/properties/{pid}/units", json={
        "label": "A1", "unit_type": "studio", "default_rent": "10000"}).json()["id"]
    CLOCK["today"] = date(2026, 8, 1)
    t = _enrol(client, uid, start_date="2026-08-01", deposit_amount="5000",
               full_name="Cheque Payer", email="c@x.com")
    pay = _pay(client, t["tenancy_id"], "10000", ref="CHQ1", paid_at="2026-08-02T10:00:00")
    CLOCK["today"] = date(2026, 12, 1)
    assert client.post(f"/api/payments/{pay.json()['id']}/reverse",
                       json={"reason": "bounced"}).status_code == 200
    CLOCK["today"] = date(2026, 12, 5)
    (row,) = client.get("/api/reports/arrears").json()
    assert (row["balance"], row["days_0_30"], row["days_90_plus"],
            row["deposit_outstanding"]) == ("15000.00", "0.00", "10000.00", "5000.00")
    assert client.get("/api/dashboard").json()["arrears_total"] == "10000.00"


def test_dashboard_arrears_equals_report_active_total(client, owner_engine):
    """The arrears report's "Active tenancies" total (the UI sums the age buckets of rows whose
    tenancy is active) equals the dashboard card; moved-out tenancies and deposits sit apart."""
    from sqlalchemy import text

    with owner_engine.begin() as c:
        cid = make_company(c, "Split Ltd")
        add_membership(c, cid, make_user(c, "sp@x.com"), "company_admin")
    login(client, "sp@x.com")
    pid = client.post("/api/properties", json={"name": "Hill View"}).json()["id"]
    units = [client.post(f"/api/properties/{pid}/units", json={
        "label": f"A{i}", "unit_type": "studio", "default_rent": "10000"}).json()["id"]
        for i in (1, 2)]
    CLOCK["today"] = date(2026, 11, 1)
    stay = _enrol(client, units[0], start_date="2026-11-01", deposit_amount="5000",
                  full_name="Stays On", email="s1@x.com")
    gone = _enrol(client, units[1], start_date="2026-11-01", deposit_amount="0",
                  full_name="Moved Out", email="s2@x.com")
    _pay(client, stay["tenancy_id"], "4000", ref="SP1", paid_at="2026-11-02T10:00:00")
    with owner_engine.begin() as c:
        c.execute(text("update tenancies set status='ended', end_date='2026-11-30' "
                       "where id=:t"), {"t": gone["tenancy_id"]})
    CLOCK["today"] = date(2026, 12, 5)
    rows = client.get("/api/reports/arrears").json()
    buckets = ("days_0_30", "days_31_60", "days_61_90", "days_90_plus")
    active = sum(Decimal(r[k]) for r in rows if r["tenancy_status"] == "active" for k in buckets)
    moved = sum(Decimal(r[k]) for r in rows if r["tenancy_status"] == "ended" for k in buckets)
    deposits = sum(Decimal(r["deposit_outstanding"]) for r in rows)
    # Stays On: the 4000 covers the deposit first (same date as the rent): 1000 deposit
    # unpaid, 10000 rent arrears
    assert (active, moved, deposits) == (Decimal("10000.00"), Decimal("10000.00"),
                                         Decimal("1000.00"))
    assert Decimal(client.get("/api/dashboard").json()["arrears_total"]) == active


def test_arrears_report_aging_buckets(client, owner_engine):
    """Deposit 5000 + Aug rent 10000 on 1 Aug, 7000 paid (oldest debit first, the deposit
    before same-date rent), runs on 27 Aug/Sep/Oct; on 30 Nov: 8000 + 10000 are 90+ days,
    10000 is 61–90, 10000 is 31–60, and no deposit is outstanding."""
    with owner_engine.begin() as c:
        cid = make_company(c, "Aging Ltd")
        add_membership(c, cid, make_user(c, "ag@x.com"), "company_admin")
    login(client, "ag@x.com")
    pid = client.post("/api/properties", json={"name": "Hill View"}).json()["id"]
    u1, u2 = [client.post(f"/api/properties/{pid}/units", json={
        "label": lb, "unit_type": "studio", "default_rent": "10000"}).json()["id"]
        for lb in ("A1", "A2")]
    CLOCK["today"] = date(2026, 8, 1)
    owing = _enrol(client, u1, start_date="2026-08-01", deposit_amount="5000",
                   full_name="Owing Tenant", email="o@x.com")
    paid_up = _enrol(client, u2, start_date="2026-08-01", full_name="Paid Up", email="p@x.com")
    assert _pay(client, owing["tenancy_id"], "7000", paid_at="2026-08-02T10:00:00").status_code \
        == 201
    assert _pay(client, paid_up["tenancy_id"], "50000", paid_at="2026-08-02T10:00:00") \
        .status_code == 201
    for on in (date(2026, 8, 27), date(2026, 9, 27), date(2026, 10, 27)):
        _run(client, on)
    CLOCK["today"] = date(2026, 11, 30)

    r = client.get("/api/reports/arrears")
    assert r.status_code == 200, r.text
    (row,) = r.json()  # the tenancy in credit is not listed
    assert (row["tenant_name"], row["unit_label"], row["property_name"], row["balance"],
            row["days_0_30"], row["days_31_60"], row["days_61_90"], row["days_90_plus"],
            row["deposit_outstanding"]) == (
        "Owing Tenant", "A1", "Hill View", "38000.00", "0.00", "10000.00", "10000.00",
        "18000.00", "0.00")
    # the dashboard total is the same allocation (non-deposit arrears of active tenancies)
    assert client.get("/api/dashboard").json()["arrears_total"] == "38000.00"

    csv = client.get("/api/reports/arrears?format=csv")
    assert csv.status_code == 200
    assert csv.headers["content-type"].startswith("text/csv")
    assert 'filename="arrears.csv"' in csv.headers["content-disposition"]
    lines = csv.text.strip().splitlines()
    assert lines[0].startswith("tenancy_id,tenant_id,tenant_name,account_number")
    assert "Owing Tenant" in lines[1] and "38000.00" in lines[1]
    assert len(lines) == 2


def test_paid_move_in_then_missed_rent_is_arrears_not_deposit(client, owner_engine):
    """Move-in on 16 Nov: deposit 19000 + pro-rated rent 9500, paid 28500 in full.
    B: Dec rent 19000 unpaid → 19000 arrears (0–30), no deposit outstanding.
    A: the same, with 5000 of the deposit applied first → 14000 arrears, no deposit."""
    with owner_engine.begin() as c:
        cid = make_company(c, "Fifo Ltd")
        add_membership(c, cid, make_user(c, "ff@x.com"), "company_admin")
    login(client, "ff@x.com")
    pid = client.post("/api/properties", json={"name": "Hill View"}).json()["id"]
    ua, ub = [client.post(f"/api/properties/{pid}/units", json={
        "label": lb, "unit_type": "studio", "default_rent": "19000"}).json()["id"]
        for lb in ("A1", "B1")]
    CLOCK["today"] = date(2026, 11, 16)
    a = _enrol(client, ua, start_date="2026-11-16", deposit_amount="19000",
               full_name="Applied Deposit", email="a@x.com")["tenancy_id"]
    b = _enrol(client, ub, start_date="2026-11-16", deposit_amount="19000",
               full_name="Missed Rent", email="b@x.com")["tenancy_id"]
    for t in (a, b):
        assert _balance(client, t) == "28500.00"
        assert _pay(client, t, "28500", paid_at="2026-11-17T10:00:00").status_code == 201
    CLOCK["today"] = date(2026, 11, 20)
    r = client.post(f"/api/tenancies/{a}/apply-deposit", json={"amount": "5000"})
    assert r.status_code == 201, r.text
    _run(client, date(2026, 11, 27))  # Dec rent 19000 each, unpaid
    CLOCK["today"] = date(2026, 12, 5)

    rows = {r["tenancy_id"]: r for r in client.get("/api/reports/arrears").json()}
    cols = ("balance", "days_0_30", "days_31_60", "days_61_90", "days_90_plus",
            "deposit_outstanding")
    assert tuple(rows[b][k] for k in cols) == (
        "19000.00", "19000.00", "0.00", "0.00", "0.00", "0.00")
    assert tuple(rows[a][k] for k in cols) == (
        "14000.00", "14000.00", "0.00", "0.00", "0.00", "0.00")
    assert client.get("/api/dashboard").json()["arrears_total"] == "33000.00"
    # the deposit held agrees: both deposits were paid in full
    detail = client.get(f"/api/tenants/{rows[b]['tenant_id']}").json()
    assert detail["tenancies"][0]["deposit_held"] == "19000.00"
    detail = client.get(f"/api/tenants/{rows[a]['tenant_id']}").json()
    assert detail["tenancies"][0]["deposit_held"] == "14000.00"


# ---------------------------------------------------------------- dashboard and reports

def test_dashboard(client, co, owner_engine):
    s, j = co["steve"]["tenancy_id"], co["jane"]["tenancy_id"]
    _pay(client, s, "19000", ref="S-OCT", paid_at="2026-10-03T10:00:00")
    _pay(client, j, "4000", ref="J-OCT", paid_at="2026-10-31T23:30:00")  # Oct in Nairobi
    _run(client, date(2026, 10, 27))  # Nov: 19000 × 2
    _pay(client, s, "19000", ref="S-NOV", paid_at="2026-11-04T10:00:00")
    rev = _pay(client, j, "700", ref="J-REV", paid_at="2026-11-05T10:00:00").json()["id"]
    client.post(f"/api/payments/{rev}/reverse", json={"reason": "x"})
    imp = _upload(client, b"Receipt No.,Completion Time,Paid In,A/C No.\n"
                          b"SUS1,2026-11-06 10:00:00,250,NOPE\n").json()
    client.post(f"/api/statements/{imp['id']}/commit")
    # a deposit is never "billed" in the dashboard
    CLOCK["today"] = date(2026, 11, 10)
    _enrol(client, co["units"][2], full_name="Late", email="late@x.com",
           start_date="2026-11-10", deposit_amount="9000")  # move-in invoice, period Nov
    CLOCK["today"] = date(2026, 11, 15)

    r = client.get("/api/dashboard")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["collected_this_month"] == "19000.00"  # reversed and unmatched not counted
    assert d["billed_this_month"] == "51300.00"  # 2 × 19000 + 13300, no deposit
    # non-deposit arrears: Stephen 0; Jane 19000 + 19000 − 4000 = 34000 (the reversed 700
    # cancels out); Late 13300 (its deposit 9000 is not arrears)
    assert d["arrears_total"] == "47300.00"
    by_tenant = {r["tenant_name"]: r for r in client.get("/api/reports/arrears").json()}
    assert sum(Decimal(r[k]) for r in by_tenant.values() for k in (
        "days_0_30", "days_31_60", "days_61_90", "days_90_plus")) == Decimal("47300.00")
    assert by_tenant["Late"]["deposit_outstanding"] == "9000.00"
    assert d["occupancy"] == {"occupied": 3, "total": 3}
    assert d["unmatched_payments"] == {"count": 1, "amount": "250.00"}
    assert d["next_billing_date"] == "2026-11-27"
    assert [p["reference"] for p in d["recent_payments"]] == [
        "SUS1", "J-REV", "S-NOV", "J-OCT", "S-OCT"]
    assert d["collections_by_month"] == [
        {"month": "2026-06-01", "billed": "0.00", "collected": "0.00"},
        {"month": "2026-07-01", "billed": "0.00", "collected": "0.00"},
        {"month": "2026-08-01", "billed": "0.00", "collected": "0.00"},
        {"month": "2026-09-01", "billed": "0.00", "collected": "0.00"},
        {"month": "2026-10-01", "billed": "38000.00", "collected": "23000.00"},
        {"month": "2026-11-01", "billed": d["billed_this_month"], "collected": "19000.00"},
    ]
    CLOCK["today"] = date(2026, 11, 28)
    assert client.get("/api/dashboard").json()["next_billing_date"] == "2026-12-27"


def test_dashboard_per_property(client, co, owner_engine):
    """?property_id narrows the money, arrears, occupancy, trend, chart and recent payments
    to one property; suspense and the next billing date stay company-wide."""
    elim = co["property"]
    other = client.post("/api/properties", json={"name": "Mvule Court"}).json()["id"]
    m_units = [client.post(f"/api/properties/{other}/units", json={
        "label": label, "unit_type": "studio", "default_rent": "10000"}).json()["id"]
        for label in ("M1", "M2")]
    mary = _enrol(client, m_units[0], full_name="Mary", email="mary@x.com")["tenancy_id"]
    s = co["steve"]["tenancy_id"]
    _pay(client, s, "19000", ref="S-OCT", paid_at="2026-10-03T10:00:00")
    _pay(client, mary, "6000", ref="M-OCT", paid_at="2026-10-05T10:00:00")
    _run(client, date(2026, 10, 27))  # Nov: Elim 19000 × 2, Mvule 10000
    _pay(client, s, "19000", ref="S-NOV", paid_at="2026-11-04T10:00:00")
    _pay(client, mary, "2500", ref="M-NOV", paid_at="2026-11-06T10:00:00")
    imp = _upload(client, b"Receipt No.,Completion Time,Paid In,A/C No.\n"
                          b"SUS1,2026-11-06 10:00:00,250,NOPE\n").json()
    client.post(f"/api/statements/{imp['id']}/commit")
    CLOCK["today"] = date(2026, 11, 15)

    whole = client.get("/api/dashboard").json()
    e = client.get(f"/api/dashboard?property_id={elim}").json()
    m = client.get(f"/api/dashboard?property_id={other}").json()

    assert (e["collected_this_month"], m["collected_this_month"]) == ("19000.00", "2500.00")
    assert (e["billed_this_month"], m["billed_this_month"]) == ("38000.00", "10000.00")
    # Mary: 10000 (Oct) + 10000 (Nov) − 6000 − 2500
    assert m["arrears_total"] == "11500.00"
    assert e["occupancy"] == {"occupied": 2, "total": 3}
    assert m["occupancy"] == {"occupied": 1, "total": 2}
    assert m["collected_trend"]["this_month_to_date"] == "2500.00"
    assert m["collected_trend"]["last_month_same_period"] == "6000.00"
    assert m["collections_by_month"][-2:] == [
        {"month": "2026-10-01", "billed": "10000.00", "collected": "6000.00"},
        {"month": "2026-11-01", "billed": "10000.00", "collected": "2500.00"}]
    assert [p["reference"] for p in m["recent_payments"]] == ["M-NOV", "M-OCT"]
    assert [p["reference"] for p in e["recent_payments"]] == ["S-NOV", "S-OCT"]
    # the two properties add up to the company figures
    for key in ("collected_this_month", "billed_this_month", "arrears_total"):
        assert Decimal(e[key]) + Decimal(m[key]) == Decimal(whole[key])
    # not tied to a property: the same in every view
    for key in ("unmatched_payments", "next_billing_date", "open_maintenance"):
        assert e[key] == m[key] == whole[key]
    assert whole["unmatched_payments"] == {"count": 1, "amount": "250.00"}


def test_dashboard_unknown_or_foreign_property_404(client, co, owner_engine):
    assert client.get("/api/dashboard?property_id=999999").status_code == 404
    with owner_engine.begin() as c:
        foreign_co = make_company(c, "Other Co")
        foreign = c.execute(text(
            "insert into properties (company_id, name) values (:c, 'Theirs') returning id"),
            {"c": foreign_co}).scalar_one()
    assert client.get(f"/api/dashboard?property_id={foreign}").status_code == 404


def test_collections_and_occupancy_reports(client, co):
    s = co["steve"]["tenancy_id"]
    other = client.post("/api/properties", json={"name": "Annex"}).json()["id"]
    client.post(f"/api/properties/{other}/units", json={
        "label": "X1", "unit_type": "shop", "default_rent": "5000"})
    _pay(client, s, "10000", ref="C1", paid_at="2026-10-15T10:00:00")
    _run(client, date(2026, 10, 27))
    _pay(client, s, "5000", ref="C2", paid_at="2026-11-01T00:30:00")  # Nov in Nairobi
    CLOCK["today"] = date(2026, 11, 20)

    r = client.get("/api/reports/collections?from=2026-10-01&to=2026-11-30")
    assert r.status_code == 200, r.text
    assert [(x["month"], x["property_name"], x["billed"], x["collected"]) for x in r.json()] == [
        ("2026-10-01", "Annex", "0.00", "0.00"),
        ("2026-10-01", "Elim Springs", "38000.00", "10000.00"),
        ("2026-11-01", "Annex", "0.00", "0.00"),
        ("2026-11-01", "Elim Springs", "38000.00", "5000.00"),
    ]
    assert len(client.get("/api/reports/collections").json()) == 12  # 6 months × 2
    r = client.get("/api/reports/collections?from=2026-12-01&to=2026-10-01")
    assert (r.status_code, r.json()) == (422, {"detail": "invalid_date_range"})
    csv = client.get("/api/reports/collections?from=2026-10-01&to=2026-10-31&format=csv")
    assert csv.headers["content-type"].startswith("text/csv")
    assert csv.text.splitlines() == [
        "month,property_id,property_name,billed,collected",
        f"2026-10-01,{other},Annex,0.00,0.00",
        f"2026-10-01,{co['property']},Elim Springs,38000.00,10000.00",
    ]

    r = client.get("/api/reports/occupancy")
    assert [(x["property_name"], x["total_units"], x["occupied"], x["vacant"],
             x["occupancy_rate"]) for x in r.json()] == [
        ("Annex", 1, 0, 1, "0.00"), ("Elim Springs", 3, 2, 1, "66.67")]
    csv = client.get("/api/reports/occupancy?format=csv")
    assert csv.text.splitlines()[0] == (
        "property_id,property_name,total_units,occupied,vacant,occupancy_rate")


# ---------------------------------------------------------------- fix round 1

def test_csv_export_escapes_formulas(client, co):
    client.post("/api/properties", json={"name": "=HYPERLINK(\"http://x\")"})
    client.post("/api/properties", json={"name": "@SUM(A1)"})
    _enrol(client, co["units"][2], full_name="+cmd|' /C calc'!A0", email="evil@x.com")
    occ = client.get("/api/reports/occupancy?format=csv").text.splitlines()
    names = [line.split(",", 2)[1] for line in occ[1:]]
    assert "'@SUM(A1)" in names and '"\'=HYPERLINK(""http://x"")"' in names
    arrears = client.get("/api/reports/arrears?format=csv").text
    assert "'+cmd|' /C calc'!A0" in arrears
    assert ",19000.00," in arrears  # money stays a plain number
    # JSON is not altered
    assert {r["property_name"] for r in client.get("/api/reports/occupancy").json()} >= {
        "@SUM(A1)"}


def test_statement_row_cap_and_content_length(client, co, monkeypatch):
    monkeypatch.setattr(statements, "MAX_ROWS", 5)
    body = b"Receipt No.,Completion Time,Paid In\n" + b"".join(
        b"R%d,2026-11-01 10:00:00,100\n" % i for i in range(5))
    r = _upload(client, body)
    assert (r.status_code, r.json()) == (413, {"detail": "file_too_large"})
    wb = Workbook()
    for i in range(6):
        wb.active.append([f"R{i}"])
    buf = io.BytesIO()
    wb.save(buf)
    r = _upload(client, buf.getvalue(), name="s.xlsx")
    assert (r.status_code, r.json()) == (413, {"detail": "file_too_large"})
    # Content-Length over the limit is refused before the body reaches the endpoint
    monkeypatch.setattr(statements, "MAX_BYTES", 1000)
    called = []
    monkeypatch.setattr(statements, "preview", lambda *a, **k: called.append(1))
    r = _upload(client, b"x" * (70 * 1024))
    assert (r.status_code, r.json()) == (413, {"detail": "file_too_large"})
    assert called == []


def test_get_statement(client, co):
    imp = _upload(client, SAMPLE.read_bytes()).json()
    assert client.get(f"/api/statements/{imp['id']}").json() == imp
    done = client.post(f"/api/statements/{imp['id']}/commit").json()
    assert client.get(f"/api/statements/{imp['id']}").json() == done
    assert client.get("/api/statements/999999").status_code == 404


def test_search_treats_wildcards_literally(client, co):
    s = co["steve"]["tenancy_id"]
    _pay(client, s, "1", ref="A_1")
    _pay(client, s, "1", ref="AB1")
    _pay(client, s, "1", ref="50%OFF")
    assert [p["reference"] for p in client.get("/api/payments?q=A_1").json()] == ["A_1"]
    assert [p["reference"] for p in client.get("/api/payments?q=%25").json()] == ["50%OFF"]


def test_manual_payment_in_future_rejected(client, co):
    s = co["steve"]["tenancy_id"]
    later = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    r = _pay(client, s, "10", paid_at=later)
    assert (r.status_code, r.json()) == (422, {"detail": "paid_at_in_future"})
    soon = (datetime.now(UTC) + timedelta(hours=2)).isoformat()  # clock skew is tolerated
    assert _pay(client, s, "10", paid_at=soon).status_code == 201


def _session(co):
    db = AppSession()
    set_context(db, company_id=co["company"], user_id=co["user"])
    return db


def test_parallel_commits_of_one_import(client, co, owner_engine):
    imp = _upload(client, SAMPLE.read_bytes()).json()
    results = {}

    def second():
        with _session(co) as db:
            try:
                statements.commit(db, imp["id"], actor_user_id=co["user"])
                db.commit()
                results["second"] = "committed"
            except DomainError as e:
                results["second"] = e.code

    first = _session(co)
    try:
        statements.commit(first, imp["id"], actor_user_id=co["user"])
        t = threading.Thread(target=second)
        t.start()
        time.sleep(0.5)
        assert t.is_alive()  # waits for the first commit's lock on the import row
        first.commit()
    finally:
        first.close()
    t.join(10)
    assert results["second"] == "statement_committed"
    with owner_engine.connect() as c:
        refs = c.execute(text("select reference from payments order by reference")).scalars()
        assert list(refs) == ["QKR1AAA111", "QKR1AAA112", "QKR1AAA113", "QKR1AAA118"]
        assert c.execute(text("select count(*) from ledger_entries where entry_type = "
                              "'payment'")).scalar() == 3


@pytest.mark.parametrize("first_action", ["assign", "reverse"])
def test_assign_racing_reverse(client, co, owner_engine, first_action):
    imp = _upload(client, SAMPLE.read_bytes()).json()
    client.post(f"/api/statements/{imp['id']}/commit")
    pid = client.get("/api/payments?status=unmatched").json()[0]["id"]
    j = co["jane"]["tenancy_id"]

    def act(db, action):
        if action == "assign":
            service.assign_payment(db, pid, tenancy_id=j, actor_user_id=co["user"])
        else:
            service.reverse_payment(db, pid, reason="x", actor_user_id=co["user"])

    other = "reverse" if first_action == "assign" else "assign"
    results = {}

    def second():
        with _session(co) as db:
            try:
                act(db, other)
                db.commit()
                results["second"] = "ok"
            except DomainError as e:
                results["second"] = e.code

    first = _session(co)
    try:
        act(first, first_action)
        t = threading.Thread(target=second)
        t.start()
        time.sleep(0.5)
        assert t.is_alive()
        first.commit()
    finally:
        first.close()
    t.join(10)
    with owner_engine.connect() as c:
        status, tenancy = c.execute(text("select status, tenancy_id from payments where id = :p"),
                                    {"p": pid}).one()
        entries = c.execute(text("select entry_type, amount from ledger_entries where "
                                 "payment_id = :p"), {"p": pid}).all()
    if first_action == "assign":
        assert results["second"] == "payment_changed"
        assert (status, tenancy) == ("matched", j)
        assert [tuple(e) for e in entries] == [("payment", Decimal("-1500.00"))]
    else:
        assert results["second"] == "payment_not_unmatched"
        assert (status, tenancy, entries) == ("reversed", None, [])


def test_statement_account_matching_ignores_inner_spaces_like_daraja(client, co):
    """Same normalisation as Daraja: whitespace removed (also inside), case ignored,
    hyphens kept."""
    content = (
        b"Receipt No.,Completion Time,Details,Transaction Status,Paid In,A/C No.\n"
        b"QSP1,2026-11-05 10:00:00,Pay Bill,Completed,100,A 1001\n"
        b"QSP2,2026-11-05 10:01:00,Pay Bill,Completed,100, a1 001 \n"
        b"QSP3,2026-11-05 10:02:00,Pay Bill,Completed,100,A-1001\n"
    )
    r = _upload(client, content)
    assert r.status_code == 201, r.text
    got = [(x["reference"], x["status"], x["tenancy_id"]) for x in r.json()["rows"]]
    jane = co["jane"]["tenancy_id"]
    assert got == [("QSP1", "matched", jane), ("QSP2", "matched", jane),
                   ("QSP3", "unmatched", None)]
