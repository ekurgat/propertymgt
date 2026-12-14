"""What TenMS charges each company: pricing bands, the monthly job, the platform admin's
screen and the company admin's inbox (migration 0023)."""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app import clock
from app.config import get_settings
from app.crypto import decrypt, encrypt
from app.db import set_context
from app.emailer import ConsoleEmailSender, SmtpEmailSender
from app.jobs.email_outbox import drain_outbox
from app.main import app
from app.platform import invoice_pdf
from app.platform.billing import DEFAULTS, monthly_charge, run_platform_billing, unit_rate
from app.platform.invoice_pdf import amount_in_words, render_platform_invoice
from tests.factories import add_membership, login, make_company, make_user

TODAY = date(2026, 12, 12)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


def company_with_units(c, name: str, units: int, status: str = "active") -> int:
    cid = make_company(c, name, status)
    if units:
        prop = c.execute(text("insert into properties (company_id, name) values (:c, 'Block') "
                              "returning id"), {"c": cid}).scalar()
        for n in range(units):
            c.execute(text("insert into units (company_id, property_id, label, unit_type, "
                           "default_rent) values (:c, :p, :l, 'studio', 1000)"),
                      {"c": cid, "p": prop, "l": f"U{n}"})
    return cid


def add_admin(c, company_id: int, email: str) -> int:
    uid = make_user(c, email)
    add_membership(c, company_id, uid, "company_admin")
    return uid


def invoices(owner_engine, company_id: int) -> list[dict]:
    with owner_engine.connect() as c:
        return [dict(r) for r in c.execute(text(
            "select * from platform_invoices where company_id = :c order by id"),
            {"c": company_id}).mappings()]


def platform_admin(owner_engine, client) -> None:
    with owner_engine.begin() as c:
        make_user(c, "root@tenms.io", is_platform_admin=True)
    login(client, "root@tenms.io")


# ---- pricing

@pytest.mark.parametrize(("units", "rate", "monthly"), [
    (0, 0, 0), (1, 500, 500), (10, 500, 5000), (11, 400, 4400), (15, 400, 6000),
    (20, 400, 8000), (21, 300, 6300), (100, 300, 30000),
])
def test_one_band_rate_applies_to_every_unit(units, rate, monthly):
    assert unit_rate(units, DEFAULTS) == rate
    assert monthly_charge(units, DEFAULTS) == monthly


# ---- the monthly job

def test_first_invoice_has_onboarding_fee_and_is_emailed_to_admins(owner_engine):
    with owner_engine.begin() as c:
        cid = company_with_units(c, "Acme", 15)
        add_admin(c, cid, "boss@acme.co.ke")
        staff = make_user(c, "clerk@acme.co.ke")
        add_membership(c, cid, staff, "company_staff")
    assert run_platform_billing(TODAY) == 1
    (inv,) = invoices(owner_engine, cid)
    assert (inv["unit_count"], inv["unit_rate"], inv["subscription"]) == (15, 400, 6000)
    assert (inv["onboarding_fee"], inv["total"], inv["status"]) == (5000, 11000, "sent")
    assert (inv["period"], inv["issued_on"], inv["due_on"]) == (
        date(2026, 12, 1), TODAY, date(2026, 12, 19))
    assert inv["number"] == f"TMS{inv['id']:05d}"
    with owner_engine.connect() as c:
        mails = c.execute(text("select company_id, to_addr, subject, body_enc from email_outbox")).all()
    assert [(m.company_id, m.to_addr) for m in mails] == [(cid, "boss@acme.co.ke")]
    assert inv["number"] in mails[0].subject and "December 2026" in mails[0].subject
    body = decrypt(mails[0].body_enc)
    assert "15 units x KSh 400.00 = KSh 6,000.00" in body
    assert "Onboarding fee (one-off): KSh 5,000.00" in body and "KSh 11,000.00" in body


def test_job_is_idempotent_and_next_month_has_no_onboarding_fee(owner_engine):
    with owner_engine.begin() as c:
        cid = company_with_units(c, "Acme", 3)
    assert run_platform_billing(TODAY) == 1
    assert run_platform_billing(TODAY) == 0
    assert run_platform_billing(date(2027, 1, 9)) == 0  # before the invoice day
    assert run_platform_billing(date(2027, 1, 10)) == 1
    first, second = invoices(owner_engine, cid)
    assert (first["onboarding_fee"], first["total"]) == (5000, 6500)
    assert (second["onboarding_fee"], second["total"], second["period"]) == (0, 1500, date(2027, 1, 1))


def test_job_skips_inactive_companies_disabled_billing_and_nothing_to_charge(owner_engine):
    with owner_engine.begin() as c:
        pending = company_with_units(c, "Pending", 2, "pending")
        suspended = company_with_units(c, "Suspended", 2, "suspended")
        off = company_with_units(c, "Off", 2)
        c.execute(text("insert into platform_plans (company_id, billing_enabled) values (:c, false)"), {"c": off})
        free = company_with_units(c, "Free", 0)
        c.execute(text("insert into platform_plans (company_id, onboarding_fee) values (:c, 0)"), {"c": free})
        later = company_with_units(c, "Later", 2)
        c.execute(text("insert into platform_plans (company_id, invoice_day) values (:c, 20)"), {"c": later})
    assert run_platform_billing(TODAY) == 0
    for cid in (pending, suspended, off, free, later):
        assert invoices(owner_engine, cid) == []


def test_archived_units_and_properties_are_not_charged(owner_engine):
    with owner_engine.begin() as c:
        cid = company_with_units(c, "Acme", 12)
        c.execute(text("update units set is_active = false where company_id = :c and label in ('U0', 'U1')"), {"c": cid})
    run_platform_billing(TODAY)
    (inv,) = invoices(owner_engine, cid)
    assert (inv["unit_count"], inv["unit_rate"]) == (10, 500)


def test_company_plan_overrides_defaults(owner_engine):
    with owner_engine.begin() as c:
        cid = company_with_units(c, "Acme", 25)
        c.execute(text("insert into platform_plans (company_id, onboarding_fee, rate_1_10, rate_11_20, "
                       "rate_21_plus, invoice_day) values (:c, 2500, 450, 350, 250, 5)"), {"c": cid})
    run_platform_billing(date(2026, 12, 5))
    (inv,) = invoices(owner_engine, cid)
    assert (inv["unit_rate"], inv["subscription"], inv["onboarding_fee"], inv["total"]) == (250, 6250, 2500, 8750)


# ---- the PDF attached to the email

def test_invoice_email_carries_the_invoice_pdf(owner_engine, monkeypatch):
    with owner_engine.begin() as c:
        cid = company_with_units(c, "Acme", 15)
        add_admin(c, cid, "boss@acme.co.ke")
        plain = make_user(c, "other@acme.co.ke")
        add_membership(c, cid, plain, "company_admin")
        c.execute(text("insert into email_outbox (to_addr, subject, body_enc) values "
                       "('x@y.co.ke', 'Reset', :b)"), {"b": encrypt("no attachment")})
    run_platform_billing(TODAY)
    (inv,) = invoices(owner_engine, cid)
    with owner_engine.connect() as c:
        linked = c.execute(text("select platform_invoice_id from email_outbox "
                                "where company_id = :c"), {"c": cid}).scalars().all()
    assert linked == [inv["id"], inv["id"]]

    sender = ConsoleEmailSender()
    monkeypatch.setattr("app.jobs.email_outbox.get_email_sender", lambda: sender)
    assert drain_outbox(TODAY) == (3, 0)
    by_to = {e.to: e for e in sender.sent}
    assert by_to["x@y.co.ke"].attachments == ()
    for to in ("boss@acme.co.ke", "other@acme.co.ke"):
        assert "attached as a PDF" in by_to[to].body
        ((name, data),) = by_to[to].attachments
        assert name == f"Invoice-{inv['number']}.pdf"
        assert data.startswith(b"%PDF-") and len(data) > 1000
        for words in (b"Double KG Technologies LTD", b"INVOICE", b"Acme", b"UNPAID", b"11,000.00",
                      b"Kenya Shillings eleven thousand only", inv["number"].encode()):
            assert words in data, words


def test_attachment_is_only_for_the_invoices_own_company(owner_engine, monkeypatch):
    with owner_engine.begin() as c:
        a = company_with_units(c, "Acme", 2)
        b = company_with_units(c, "Beta", 2)
    run_platform_billing(TODAY)
    theirs = invoices(owner_engine, b)[0]["id"]
    with owner_engine.begin() as c:  # an email of company A that names B's invoice
        c.execute(text("insert into email_outbox (company_id, to_addr, subject, body_enc, "
                       "platform_invoice_id) values (:c, 'a@acme.co.ke', 'S', :b, :i)"),
                  {"c": a, "b": encrypt("body"), "i": theirs})
    sender = ConsoleEmailSender()
    monkeypatch.setattr("app.jobs.email_outbox.get_email_sender", lambda: sender)
    drain_outbox(TODAY)
    assert [e.attachments for e in sender.sent] == [()]


def test_app_role_cannot_attach_an_invoice_to_an_email(owner_engine):
    with owner_engine.begin() as c:
        a = company_with_units(c, "Acme", 2)
    run_platform_billing(TODAY)
    inv = invoices(owner_engine, a)[0]["id"]
    engine = create_engine(get_settings().database_url)
    try:
        with Session(engine) as db:
            set_context(db, company_id=a, user_id=None)
            db.execute(text("insert into email_outbox (company_id, to_addr, subject, body_enc) "
                            "values (:c, 'a@b.co.ke', 'S', 'x')"), {"c": a})
            db.rollback()
        with Session(engine) as db:
            set_context(db, company_id=a, user_id=None)
            with pytest.raises(DBAPIError):
                db.execute(text("insert into email_outbox (company_id, to_addr, subject, body_enc, "
                                "platform_invoice_id) values (:c, 'a@b.co.ke', 'S', 'x', :i)"),
                           {"c": a, "i": inv})
    finally:
        engine.dispose()


def test_smtp_message_attaches_the_pdf():
    smtp = SmtpEmailSender("localhost", 25, None, None, "billing@tenms.test")
    msg = smtp.message("boss@acme.co.ke", "Invoice", "Body", [("TenMS-invoice-TMS00001.pdf", b"%PDF-1.4 x")])
    (part,) = list(msg.iter_attachments())
    assert (part.get_content_type(), part.get_filename()) == ("application/pdf", "TenMS-invoice-TMS00001.pdf")
    assert part.get_content() == b"%PDF-1.4 x"
    assert msg.get_body(("plain",)).get_content().strip() == "Body"
    assert list(smtp.message("a@b.co.ke", "S", "Body").iter_attachments()) == []


@pytest.mark.parametrize(("amount", "words"), [
    ("0", "zero"), ("500", "five hundred"), ("5500", "five thousand five hundred"),
    ("10600", "ten thousand six hundred"), ("1001", "one thousand and one"),
    ("21345", "twenty-one thousand three hundred and forty-five"),
    ("1250000", "one million two hundred and fifty thousand"),
])
def test_amount_in_words(amount, words):
    assert amount_in_words(Decimal(amount)) == f"Kenya Shillings {words} only"
    assert amount_in_words(Decimal("4206.50")) == (
        "Kenya Shillings four thousand two hundred and six and fifty cents only")


def test_pdf_states_paid_and_void(owner_engine):
    inv = {"number": "TMS00009", "period": date(2026, 12, 1), "unit_count": 3,
           "unit_rate": Decimal(500), "subscription": Decimal(1500), "onboarding_fee": Decimal(0),
           "total": Decimal(1500), "issued_on": TODAY, "due_on": date(2026, 12, 19),
           "status": "paid", "paid_on": TODAY, "paid_method": "M-Pesa", "paid_reference": "QWE123"}
    paid = render_platform_invoice(inv, {"name": "Acme", "email": "a@acme.co.ke", "phone": None})
    assert b"PAID" in paid and b"reference QWE123" in paid and b"Onboarding fee" not in paid
    void = render_platform_invoice({**inv, "status": "void"}, {"name": "Acme"})
    assert b"VOID" in void and b"not payable" in void


def test_pdf_carries_the_owner_logo_and_still_renders_without_it(monkeypatch, tmp_path):
    inv = {"number": "TMS00009", "period": date(2026, 12, 1), "unit_count": 3,
           "unit_rate": Decimal(500), "subscription": Decimal(1500), "onboarding_fee": Decimal(0),
           "total": Decimal(1500), "issued_on": TODAY, "due_on": date(2026, 12, 19), "status": "sent"}
    assert invoice_pdf.LOGO.exists()
    with_logo = render_platform_invoice(inv, {"name": "Acme"})
    assert b"/Subtype /Image" in with_logo
    monkeypatch.setattr(invoice_pdf, "LOGO", tmp_path / "missing.png")
    without = render_platform_invoice(inv, {"name": "Acme"})
    assert b"/Subtype /Image" not in without and b"Double KG Technologies LTD" in without


# ---- platform admin API

def test_overview_shows_plans_and_invoices(client, owner_engine):
    with owner_engine.begin() as c:
        cid = company_with_units(c, "Acme", 15)
    run_platform_billing(TODAY)
    platform_admin(owner_engine, client)
    r = client.get("/api/platform/billing")
    assert r.status_code == 200, r.text
    d = r.json()
    co = next(x for x in d["companies"] if x["company_id"] == cid)
    assert (co["units"], co["unit_rate"], co["monthly"], co["custom"]) == (15, "400.00", "6000.00", False)
    assert (co["onboarding_fee"], co["invoice_day"], co["onboarding_billed"]) == ("5000.00", 10, True)
    assert co["outstanding"] == "11000.00"
    (inv,) = d["invoices"]
    assert (inv["company_name"], inv["total"], inv["status"], inv["read"]) == ("Acme", "11000.00", "sent", False)
    with owner_engine.connect() as c:  # the email text shown is the text that was queued
        assert c.execute(text("select count(*) from email_outbox")).scalar() == 0  # no admin yet
    assert inv["email_subject"] == f"TenMS invoice {inv['number']} for December 2026"
    assert inv["email_body"].startswith("Hello Acme,") and "Total due: KSh 11,000.00" in inv["email_body"]


def test_set_plan_and_validation(client, owner_engine):
    with owner_engine.begin() as c:
        cid = company_with_units(c, "Acme", 12)
    platform_admin(owner_engine, client)
    plan = {"onboarding_fee": "3000", "rate_1_10": "450", "rate_11_20": "350.50",
            "rate_21_plus": "250", "invoice_day": 5, "billing_enabled": True}
    r = client.put(f"/api/platform/billing/plans/{cid}", json=plan)
    assert r.status_code == 200, r.text
    assert (r.json()["custom"], r.json()["unit_rate"], r.json()["monthly"]) == (True, "350.50", "4206.00")
    r = client.put(f"/api/platform/billing/plans/{cid}", json={**plan, "invoice_day": 15})
    assert r.json()["invoice_day"] == 15  # updates in place
    assert client.put(f"/api/platform/billing/plans/{cid}", json={**plan, "invoice_day": 29}).status_code == 422
    assert client.put(f"/api/platform/billing/plans/{cid}", json={**plan, "rate_1_10": "-1"}).status_code == 422
    assert client.put("/api/platform/billing/plans/999999", json=plan).status_code == 404
    with owner_engine.connect() as c:
        assert c.execute(text("select count(*) from audit_log where action = 'platform.plan.set'")).scalar() == 2


def test_run_now_pay_and_void(client, owner_engine):
    with owner_engine.begin() as c:
        a = company_with_units(c, "Acme", 2)
        b = company_with_units(c, "Beta", 2)
    platform_admin(owner_engine, client)
    assert client.post("/api/platform/billing/run").json() == {"raised": 2}
    assert client.post("/api/platform/billing/run").json() == {"raised": 0}
    inv_a, inv_b = invoices(owner_engine, a)[0]["id"], invoices(owner_engine, b)[0]["id"]

    pay = {"paid_on": "2026-12-12", "method": "M-Pesa", "reference": "QWE123"}
    assert client.post(f"/api/platform/billing/invoices/{inv_a}/pay",
                       json={**pay, "paid_on": "2026-12-13"}).status_code == 422
    r = client.post(f"/api/platform/billing/invoices/{inv_a}/pay", json=pay)
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["paid_on"], r.json()["paid_reference"]) == ("paid", "2026-12-12", "QWE123")
    assert client.post(f"/api/platform/billing/invoices/{inv_a}/pay", json=pay).status_code == 409
    assert client.post(f"/api/platform/billing/invoices/{inv_a}/void", json={"reason": "x"}).status_code == 409

    r = client.post(f"/api/platform/billing/invoices/{inv_b}/void", json={"reason": "Wrong unit count"})
    assert (r.status_code, r.json()["status"]) == (200, "void")
    assert client.post("/api/platform/billing/invoices/999999/void", json={"reason": "x"}).status_code == 404
    # the voided month is raised again, and still carries the onboarding fee
    assert client.post("/api/platform/billing/run").json() == {"raised": 1}
    again = invoices(owner_engine, b)[-1]
    assert (again["status"], again["onboarding_fee"]) == ("sent", 5000)


def test_platform_billing_is_platform_admin_only(client, owner_engine):
    with owner_engine.begin() as c:
        cid = company_with_units(c, "Acme", 2)
        add_admin(c, cid, "boss@acme.co.ke")
    run_platform_billing(TODAY)
    inv = invoices(owner_engine, cid)[0]["id"]
    plan = {"onboarding_fee": "0", "rate_1_10": "0", "rate_11_20": "0", "rate_21_plus": "0", "invoice_day": 1}
    calls = [("get", "/api/platform/billing", None), ("post", "/api/platform/billing/run", None),
             ("put", f"/api/platform/billing/plans/{cid}", plan),
             ("post", f"/api/platform/billing/invoices/{inv}/pay", {"paid_on": "2026-12-12", "method": "Cash"}),
             ("post", f"/api/platform/billing/invoices/{inv}/void", {"reason": "x"})]
    for method, path, body in calls:
        assert getattr(client, method)(path, **({"json": body} if body else {})).status_code in (401, 403)
    login(client, "boss@acme.co.ke")
    for method, path, body in calls:
        assert getattr(client, method)(path, **({"json": body} if body else {})).status_code == 403
    assert invoices(owner_engine, cid)[0]["status"] == "sent"


# ---- company admin inbox

def test_inbox_shows_own_invoices_only_and_marks_read(client, owner_engine):
    with owner_engine.begin() as c:
        a = company_with_units(c, "Acme", 2)
        b = company_with_units(c, "Beta", 12)
        add_admin(c, a, "boss@acme.co.ke")
    run_platform_billing(TODAY)
    theirs = invoices(owner_engine, b)[0]["id"]
    login(client, "boss@acme.co.ke")
    d = client.get("/api/inbox").json()
    assert d["unread"] == 1
    (inv,) = d["invoices"]
    assert (inv["total"], inv["unit_count"], inv["read"], inv["status"]) == ("6000.00", 2, False, "sent")
    with owner_engine.connect() as c:
        queued = c.execute(text("select subject, body_enc from email_outbox where company_id = :c"), {"c": a}).one()
    assert (inv["email_subject"], inv["email_body"]) == (queued.subject, decrypt(queued.body_enc))
    assert client.post("/api/inbox/read", json={"invoice_id": theirs}).status_code == 404
    assert invoices(owner_engine, b)[0]["read_at"] is None
    assert client.post("/api/inbox/read", json={"invoice_id": inv["id"]}).status_code == 204
    assert client.post("/api/inbox/read", json={"invoice_id": inv["id"]}).status_code == 204
    d = client.get("/api/inbox").json()
    assert (d["unread"], d["invoices"][0]["read"]) == (0, True)


def test_inbox_hides_void_invoices_and_is_for_company_admins(client, owner_engine):
    with owner_engine.begin() as c:
        a = company_with_units(c, "Acme", 2)
        add_admin(c, a, "boss@acme.co.ke")
        staff = make_user(c, "clerk@acme.co.ke")
        add_membership(c, a, staff, "company_staff")
    assert client.get("/api/inbox").status_code == 401
    run_platform_billing(TODAY)
    with owner_engine.begin() as c:
        c.execute(text("update platform_invoices set status = 'void'"))
    login(client, "boss@acme.co.ke")
    assert client.get("/api/inbox").json() == {"unread": 0, "invoices": []}
    with TestClient(app) as other:
        login(other, "clerk@acme.co.ke")
        assert other.get("/api/inbox").status_code == 403
        assert other.post("/api/inbox/read", json={"invoice_id": 1}).status_code == 403


def test_invoice_pdf_for_platform_admin_and_own_company_admin(client, owner_engine):
    with owner_engine.begin() as c:
        a = company_with_units(c, "Acme", 2)
        b = company_with_units(c, "Beta", 12)
        add_admin(c, a, "boss@acme.co.ke")
        staff = make_user(c, "clerk@acme.co.ke")
        add_membership(c, a, staff, "company_staff")
    run_platform_billing(TODAY)
    mine, theirs = invoices(owner_engine, a)[0], invoices(owner_engine, b)[0]
    assert client.get(f"/api/platform/billing/invoices/{mine['id']}/pdf").status_code == 401
    assert client.get(f"/api/inbox/invoice?invoice_id={mine['id']}").status_code == 401

    login(client, "boss@acme.co.ke")
    r = client.get(f"/api/inbox/invoice?invoice_id={mine['id']}")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"] == f'inline; filename="Invoice-{mine["number"]}.pdf"'
    assert r.content.startswith(b"%PDF-") and b"Acme" in r.content
    assert client.get(f"/api/inbox/invoice?invoice_id={theirs['id']}").status_code == 404
    assert client.get(f"/api/platform/billing/invoices/{mine['id']}/pdf").status_code == 403
    # a receipt only once the invoice is paid, and only for the company's own invoice
    r = client.get(f"/api/inbox/receipt?invoice_id={mine['id']}")
    assert (r.status_code, r.json()) == (409, {"detail": "invoice_not_paid"})
    with TestClient(app) as root:
        platform_admin(owner_engine, root)
        assert root.get(f"/api/platform/billing/invoices/{mine['id']}/receipt").status_code == 409
        for inv in (mine, theirs):
            assert root.post(f"/api/platform/billing/invoices/{inv['id']}/pay", json={
                "paid_on": TODAY.isoformat(), "method": "M-Pesa", "reference": "QWE123"}).status_code == 200
        r = root.get(f"/api/platform/billing/invoices/{mine['id']}/receipt")
        assert r.status_code == 200, r.text
        assert r.headers["content-disposition"] == f'inline; filename="Receipt-{mine["number"]}.pdf"'
        for words in (b"RECEIPT", b"RCT-" + mine["number"].encode(), b"TOTAL RECEIVED", b"QWE123", b"Acme"):
            assert words in r.content, words
    r = client.get(f"/api/inbox/receipt?invoice_id={mine['id']}")
    assert r.status_code == 200 and b"RECEIPT" in r.content and b"Acme" in r.content
    assert client.get(f"/api/inbox/receipt?invoice_id={theirs['id']}").status_code == 404
    assert client.get(f"/api/platform/billing/invoices/{mine['id']}/receipt").status_code == 403
    with owner_engine.begin() as c:
        c.execute(text("update platform_invoices set status = 'void' where id = :i"), {"i": mine["id"]})
    assert client.get(f"/api/inbox/invoice?invoice_id={mine['id']}").status_code == 404

    with TestClient(app) as other:
        login(other, "clerk@acme.co.ke")
        assert other.get(f"/api/inbox/invoice?invoice_id={mine['id']}").status_code == 403
        assert other.get(f"/api/inbox/receipt?invoice_id={mine['id']}").status_code == 403
    with TestClient(app) as root:
        login(root, "root@tenms.io")
        for inv, name in ((mine, b"Acme"), (theirs, b"Beta")):  # any company, void included
            r = root.get(f"/api/platform/billing/invoices/{inv['id']}/pdf")
            assert r.status_code == 200 and r.content.startswith(b"%PDF-") and name in r.content
        assert root.get("/api/platform/billing/invoices/999999/pdf").status_code == 404


# ---- database rules for the app role

def test_app_role_reads_only_its_company_and_may_only_set_read_at(owner_engine):
    with owner_engine.begin() as c:
        a = company_with_units(c, "Acme", 2)
        b = company_with_units(c, "Beta", 2)
        tenant = c.execute(text("insert into tenants (company_id, full_name, phone) "
                                "values (:c, 'T', '0700000000') returning id"), {"c": a}).scalar()
    run_platform_billing(TODAY)
    engine = create_engine(get_settings().database_url)
    try:
        with Session(engine) as db:
            set_context(db, company_id=a, user_id=None)
            assert db.execute(text("select distinct company_id from platform_invoices")).scalars().all() == [a]
            assert db.execute(text("update platform_invoices set read_at = now()")).rowcount == 1
            db.rollback()
        with Session(engine) as db:  # a tenant of the company sees none
            set_context(db, company_id=a, user_id=None, tenant_id=tenant)
            assert db.execute(text("select count(*) from platform_invoices")).scalar() == 0
        for sql in ("update platform_invoices set status = 'paid'",
                    "update platform_invoices set total = 0, subscription = 0, onboarding_fee = 0",
                    "delete from platform_invoices",
                    ("insert into platform_invoices (company_id, number, period, unit_count, unit_rate, "
                     "subscription, total, issued_on, due_on) values "
                     f"({a}, 'X', '2027-01-01', 0, 0, 0, 0, '2027-01-01', '2027-01-01')"),
                    "select * from platform_plans",
                    f"insert into platform_plans (company_id) values ({a})"):
            with Session(engine) as db:
                set_context(db, company_id=a, user_id=None)
                with pytest.raises(DBAPIError):
                    db.execute(text(sql))
        assert Decimal(invoices(owner_engine, b)[0]["total"]) == 6000
    finally:
        engine.dispose()
