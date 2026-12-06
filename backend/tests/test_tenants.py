from datetime import date

import pytest
from sqlalchemy import text

from app import clock
from app.emailer import ConsoleEmailSender, get_email_sender
from app.main import app
from tests.factories import add_membership, login, make_company, make_user

TODAY = date(2026, 11, 16)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: TODAY)


@pytest.fixture
def sender():
    s = ConsoleEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: s
    yield s
    app.dependency_overrides.pop(get_email_sender, None)


def _setup(owner_engine, client, name="Acme", email="a@acme.co.ke"):
    with owner_engine.begin() as c:
        co = make_company(c, name)
        c.execute(text("update companies set water_rate = 180 where id = :c"), {"c": co})
        u = make_user(c, email)
        add_membership(c, co, u, "company_admin")
    login(client, email)
    pid = client.post("/api/properties", json={"name": "Elim Springs"}).json()["id"]
    uid = client.post(f"/api/properties/{pid}/units", json={
        "label": "508", "unit_type": "two_bedroom", "default_rent": "19000"}).json()["id"]
    return co, pid, uid


def _enrol(client, uid, **kw):
    body = {"full_name": "Steve Otieno", "email": "steve@x.com", "phone": "0712345678",
            "unit_id": uid, "start_date": "2026-11-16", "deposit_amount": "19000", **kw}
    return client.post("/api/tenants/enrol", json=body)


def _lines(owner_engine, invoice_id):
    with owner_engine.begin() as c:
        return [tuple(r) for r in c.execute(text(
            "select category, amount::text, description from invoice_lines "
            "where invoice_id = :i order by id"), {"i": invoice_id})]


def _pay(owner_engine, co, tenancy_id, amount):
    """Matched payment against the tenancy's open invoice + its ledger entry (Task 4 does this
    through the API)."""
    with owner_engine.begin() as c:
        inv = c.execute(text("select id from invoices where tenancy_id = :t and status = 'open'"),
                        {"t": tenancy_id}).scalar()
        pay = c.execute(text(
            "insert into payments (company_id, tenancy_id, invoice_id, amount, paid_at, method, "
            "source, status) values (:c, :t, :i, :a, now(), 'mpesa', 'manual', 'matched') "
            "returning id"), {"c": co, "t": tenancy_id, "i": inv, "a": amount}).scalar_one()
        c.execute(text(
            "insert into ledger_entries (company_id, tenancy_id, entry_date, entry_type, "
            "category, amount, payment_id) values (:c, :t, '2026-11-16', 'payment', 'payment', "
            ":a, :p)"), {"c": co, "t": tenancy_id, "a": -amount, "p": pay})


def test_enrol_prorated_move_in_invoice(client, owner_engine):
    _, pid, uid = _setup(owner_engine, client)
    r = _enrol(client, uid, opening_reading="100", charges=[
        {"category": "internet", "name": "Internet", "amount": "2000"},
        {"category": "service_charge", "name": "Service charge", "amount": "800"}])
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["account_number"] == "A1001"
    assert out["invoice_number"] == "INV1001KE"
    assert out["invitation_id"] is None
    lines = _lines(owner_engine, out["invoice_id"])
    # 2026-11-16 in a 30-day month: 15/30 of rent and each recurring charge
    assert [(c, a) for c, a, _ in lines] == [
        ("deposit", "19000.00"), ("rent", "9500.00"), ("internet", "1000.00"),
        ("service_charge", "400.00")]
    assert lines[1][2] == "Rent November 2026 (16–30 Nov, 15/30 days)"
    with owner_engine.begin() as c:
        inv = c.execute(text("select kind, status, period, billed_on, due_on, balance_bf::text "
                             "from invoices where id = :i"), {"i": out["invoice_id"]}).one()
        reading = c.execute(text("select reading_date, value::text from meter_readings")).one()
    # due a week after it is billed (never before the move-in date)
    assert tuple(inv) == ("move_in", "open", date(2026, 11, 1), TODAY, date(2026, 11, 23),
                          "0.00")
    assert tuple(reading) == (date(2026, 11, 16), "100.00")

    units = client.get(f"/api/properties/{pid}/units").json()
    assert units[0]["occupied"] is True
    assert units[0]["tenant_name"] == "Steve Otieno"
    assert units[0]["tenant_id"] == out["tenant_id"]
    assert units[0]["tenancy_id"] == out["tenancy_id"]
    assert client.get(f"/api/properties/{pid}").json()["occupied_count"] == 1
    assert client.get("/api/properties").json()[0]["occupied_count"] == 1


def test_enrol_full_mode(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    with owner_engine.begin() as c:
        c.execute(text("update companies set move_in_charge_mode = 'full' where id = :c"),
                  {"c": co})
    out = _enrol(client, uid, deposit_amount="0").json()
    assert [(c, a) for c, a, _ in _lines(owner_engine, out["invoice_id"])] == [
        ("rent", "19000.00")]


def test_prorating_rounds_half_up(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    # 2026-12-11 in a 31-day month: 21/31 × 1000 = 677.419… → 677.42
    out = _enrol(client, uid, start_date="2026-12-11", monthly_rent="1000",
                 deposit_amount="0").json()
    assert _lines(owner_engine, out["invoice_id"])[0][1] == "677.42"


def test_february_leap_year_prorating(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    # 2028-02-15 in a 29-day February: 15/29 × 19000 = 9827.586… → 9827.59
    out = _enrol(client, uid, start_date="2028-02-15", deposit_amount="0").json()
    rent = _lines(owner_engine, out["invoice_id"])[0]
    assert rent[1] == "9827.59"
    assert rent[2] == "Rent February 2028 (15–29 Feb, 15/29 days)"


def test_backdated_move_in_adds_every_issued_month(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    with owner_engine.begin() as c:
        c.execute(text("insert into billing_runs (company_id, period, status) values "
                       "(:c, '2026-11-01', 'issued'), (:c, '2026-12-01', 'issued'), "
                       "(:c, '2027-01-01', 'draft')"), {"c": co})
    out = _enrol(client, uid, start_date="2026-10-16", deposit_amount="0").json()
    lines = _lines(owner_engine, out["invoice_id"])
    # October: 16/31 × 19000 = 9806.45…; Nov and Dec in full; Jan's run is only a draft
    assert [(c, a) for c, a, _ in lines] == [
        ("rent", "9806.45"), ("rent", "19000.00"), ("rent", "19000.00")]
    assert [d for _, _, d in lines[1:]] == [
        "Rent November 2026 (billing run already issued)",
        "Rent December 2026 (billing run already issued)"]


def test_next_month_added_when_its_run_is_issued(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    with owner_engine.begin() as c:
        c.execute(text("insert into billing_runs (company_id, period, status) "
                       "values (:c, '2026-12-01', 'issued')"), {"c": co})
    out = _enrol(client, uid, deposit_amount="0", charges=[
        {"category": "internet", "name": "Internet", "amount": "2000"}]).json()
    lines = _lines(owner_engine, out["invoice_id"])
    assert [(c, a) for c, a, _ in lines] == [
        ("rent", "9500.00"), ("internet", "1000.00"), ("rent", "19000.00"),
        ("internet", "2000.00")]
    assert lines[2][2] == "Rent December 2026 (billing run already issued)"


def test_unit_occupied_409(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    assert _enrol(client, uid).status_code == 201
    r = _enrol(client, uid, email="other@x.com", full_name="Other")
    assert r.status_code == 409
    assert r.json() == {"detail": "unit_occupied"}


def test_account_number_allocation_and_duplicates(client, owner_engine):
    _, pid, uid = _setup(owner_engine, client)
    uids = [uid] + [
        client.post(f"/api/properties/{pid}/units", json={
            "label": str(n), "unit_type": "studio", "default_rent": "8000"}).json()["id"]
        for n in (509, 510, 511)]
    # a manually entered number is normalised (strip + upper)
    first = _enrol(client, uids[0], email="a@x.com", account_number=" a1002 ").json()
    assert first["account_number"] == "A1002"
    # allocation uses A{n} and skips numbers already taken
    assert _enrol(client, uids[1], email="b@x.com").json()["account_number"] == "A1001"
    assert _enrol(client, uids[2], email="c@x.com").json()["account_number"] == "A1003"
    r = _enrol(client, uids[3], email="d@x.com", account_number="a1003")
    assert r.status_code == 409
    assert r.json() == {"detail": "duplicate_account_number"}
    assert client.get("/api/tenants").status_code == 200  # transaction still usable


def test_ledger_balance_and_invoices_after_move_in(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    out = _enrol(client, uid).json()
    tid = out["tenancy_id"]
    ledger = client.get(f"/api/tenancies/{tid}/ledger").json()
    assert [(e["entry_type"], e["category"], e["amount"], e["balance"]) for e in ledger] == [
        ("charge", "deposit", "19000.00", "19000.00"),
        ("charge", "rent", "9500.00", "28500.00")]
    assert all(e["invoice_id"] == out["invoice_id"] for e in ledger)
    invs = client.get(f"/api/tenancies/{tid}/invoices").json()
    assert len(invs) == 1
    assert {k: invs[0][k] for k in ("number", "charges", "balance_bf", "total", "paid",
                                    "balance_due", "status")} == {
        "number": "INV1001KE", "charges": "28500.00", "balance_bf": "0.00",
        "total": "28500.00", "paid": "0.00", "balance_due": "28500.00", "status": "open"}
    detail = client.get(f"/api/tenants/{out['tenant_id']}").json()
    assert detail["tenancies"][0]["balance"] == "28500.00"
    assert detail["tenancies"][0]["deposit_held"] == "0.00"  # nothing paid yet
    listed = client.get("/api/tenants").json()
    assert listed[0]["balance"] == "28500.00"
    assert listed[0]["account_number"] == "A1001"
    assert listed[0]["unit_label"] == "508"
    assert listed[0]["property_name"] == "Elim Springs"


def test_end_tenancy_final_invoice_and_deposit_application(client, owner_engine):
    co, pid, uid = _setup(owner_engine, client)
    out = _enrol(client, uid, opening_reading="100").json()
    tid = out["tenancy_id"]
    _pay(owner_engine, co, tid, 20000)  # balance 28500 − 20000 = 8500
    detail = client.get(f"/api/tenants/{out['tenant_id']}").json()
    assert detail["tenancies"][0]["deposit_held"] == "19000.00"  # min(19000, 20000)

    r = client.post(f"/api/tenancies/{tid}/end",
                    json={"end_date": "2026-11-30", "final_reading": "110",
                          "apply_deposit": True})
    assert r.status_code == 200, r.text
    end = r.json()
    lines = _lines(owner_engine, end["final_invoice_id"])
    # 10 m³ × 180, and the whole deposit held credited on the invoice itself
    assert [(c, a, d) for c, a, d in lines][1:] == [("deposit", "-19000.00", "Deposit applied")]
    assert [(c, a) for c, a, _ in lines] == [("water", "1800.00"), ("deposit", "-19000.00")]
    # balance before deposit: 8500 + 1800 = 10300; the whole deposit held (19000) is
    # credited, leaving a tenant credit of 8700
    assert end["deposit_applied"] == "19000.00"
    assert end["tenancy"]["status"] == "ended"
    assert end["tenancy"]["end_date"] == "2026-11-30"
    assert end["tenancy"]["balance"] == "-8700.00"
    assert end["tenancy"]["deposit_held"] == "0.00"
    invs = {i["kind"]: i for i in client.get(f"/api/tenancies/{tid}/invoices").json()}
    assert invs["move_in"]["status"] == "closed"
    assert invs["final"]["status"] == "open"
    assert invs["final"]["balance_bf"] == "8500.00"
    assert invs["final"]["number"] == "INV1002KE"
    # the invoice's due amount is the ledger balance (no separate application entry)
    assert invs["final"]["balance_due"] == "-8700.00"
    ledger = client.get(f"/api/tenancies/{tid}/ledger").json()
    assert [(e["entry_type"], e["category"], e["amount"]) for e in ledger[-2:]] == [
        ("charge", "water", "1800.00"), ("charge", "deposit", "-19000.00")]
    assert not [e for e in ledger if e["category"] == "deposit_applied"]
    readings = client.get(f"/api/tenancies/{tid}/readings").json()
    assert [(x["reading_date"], x["value"]) for x in readings] == [
        ("2026-11-16", "100.00"), ("2026-11-30", "110.00")]
    payments = client.get(f"/api/tenancies/{tid}/payments").json()
    assert [p["amount"] for p in payments] == ["20000.00"]
    with owner_engine.begin() as c:
        actions = set(c.execute(text("select action from audit_log where company_id = :c"),
                                {"c": co}).scalars())
    assert {"invoice.issued", "tenancy.enrolled", "tenancy.deposit_applied",
            "tenancy.ended"} <= actions

    # the credit is paid back to the tenant
    r = client.post(f"/api/tenancies/{tid}/refund",
                    json={"amount": "8700", "reason": "Deposit balance refunded"})
    assert r.status_code == 201, r.text
    assert r.json()["balance"] == "0.00"

    # unit is vacant again; the tenancy cannot be ended twice
    assert client.get(f"/api/properties/{pid}/units").json()[0]["occupied"] is False
    assert client.post(f"/api/tenancies/{tid}/end",
                       json={"end_date": "2026-11-30"}).json() == {"detail": "tenancy_ended"}
    assert _enrol(client, uid, email="next@x.com", start_date="2026-11-30").status_code == 201
    assert client.get("/api/tenants?status=ended").json()[0]["tenancy_id"] == tid


def test_end_without_lines_issues_no_final_invoice(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    r = client.post(f"/api/tenancies/{tid}/end", json={"end_date": "2026-11-30"})
    assert r.status_code == 200, r.text
    assert (r.json()["final_invoice_id"], r.json()["final_invoice_number"]) == (None, None)
    assert [i["kind"] for i in client.get(f"/api/tenancies/{tid}/invoices").json()] == [
        "move_in"]


def test_final_reading_needs_a_previous_reading(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]  # no opening reading
    r = client.post(f"/api/tenancies/{tid}/end",
                    json={"end_date": "2026-11-30", "final_reading": "110"})
    assert r.status_code == 422
    assert r.json() == {"detail": "no_previous_reading"}


def test_billed_reading_is_never_overwritten(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid, opening_reading="100").json()["tenancy_id"]
    end = client.post(f"/api/tenancies/{tid}/end",
                      json={"end_date": "2026-11-30", "final_reading": "110"})
    assert end.status_code == 200, end.text
    # B moves in the same day; A's final reading (110) is billed and must not change
    r = _enrol(client, uid, email="b@x.com", start_date="2026-11-30", opening_reading="112")
    assert r.status_code == 409
    assert r.json() == {"detail": "reading_already_billed"}
    # below the unit's previous reading
    r = _enrol(client, uid, email="b@x.com", start_date="2026-12-01", opening_reading="105")
    assert r.status_code == 422
    assert r.json() == {"detail": "reading_below_previous"}
    # the same value is accepted and the billed reading is kept
    r = _enrol(client, uid, email="b@x.com", start_date="2026-11-30", opening_reading="110")
    assert r.status_code == 201, r.text
    with owner_engine.begin() as c:
        rows = c.execute(text("select reading_date, value::text from meter_readings "
                              "order by reading_date")).all()
    assert [tuple(x) for x in rows] == [(date(2026, 11, 16), "100.00"),
                                        (date(2026, 11, 30), "110.00")]


def test_enrol_before_previous_tenancy_ended_is_409(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    client.post(f"/api/tenancies/{tid}/end", json={"end_date": "2026-11-30"})
    r = _enrol(client, uid, email="b@x.com", start_date="2026-11-20")
    assert r.status_code == 409
    assert r.json() == {"detail": "tenancy_overlap"}


def test_archiving_occupied_unit_or_property_is_409(client, owner_engine):
    _, pid, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    assert client.post(f"/api/units/{uid}/archive").json() == {"detail": "unit_occupied"}
    assert client.post(f"/api/properties/{pid}/archive").json() == {"detail": "unit_occupied"}
    client.post(f"/api/tenancies/{tid}/end", json={"end_date": "2026-11-30"})
    assert client.post(f"/api/units/{uid}/archive").status_code == 200


def test_deposit_held_ignores_void_invoices(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    out = _enrol(client, uid).json()
    tid = out["tenancy_id"]
    _pay(owner_engine, co, tid, 30000)
    assert client.get(f"/api/tenants/{out['tenant_id']}").json()["tenancies"][0][
        "deposit_held"] == "19000.00"
    with owner_engine.begin() as c:  # Task 3's void does this through the API
        c.execute(text("update payments set invoice_id = null"))
        c.execute(text("update invoices set status = 'void' where id = :i"),
                  {"i": out["invoice_id"]})
    assert client.get(f"/api/tenants/{out['tenant_id']}").json()["tenancies"][0][
        "deposit_held"] == "0.00"


def test_issue_invoice_twice_is_409(client, owner_engine):
    """A stale draft object (another request issued it meanwhile) cannot be posted again."""
    from app.billing import service
    from app.db import AppSession, set_context
    from app.errors import DomainError
    from app.models import Invoice, Tenancy

    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    with owner_engine.begin() as c:
        user = c.execute(text("select id from users")).scalar()
    with AppSession() as s1:
        set_context(s1, company_id=co, user_id=user)
        draft = service.create_invoice(s1, s1.get(Tenancy, tid), kind="monthly",
                                       period=date(2026, 12, 1),
                                       lines=[service.LineSpec("rent", "Rent", 19000)])
        s1.commit()
        draft_id = draft.id
        set_context(s1, company_id=co, user_id=user)
        stale = s1.get(Invoice, draft_id)
        with AppSession() as s2:
            set_context(s2, company_id=co, user_id=user)
            service.issue_invoice(s2, s2.get(Invoice, draft_id), actor_user_id=user)
            s2.commit()
        assert stale.status == "draft"  # in-memory copy is stale
        with pytest.raises(DomainError) as e:
            service.issue_invoice(s1, stale, actor_user_id=user)
        assert e.value.code == "invoice_not_draft"
        s1.rollback()
    with owner_engine.begin() as c:
        n = c.execute(text("select count(*) from ledger_entries where invoice_id = :i"),
                      {"i": draft_id}).scalar()
    assert n == 1


def test_final_reading_below_previous_rejected(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid, opening_reading="100").json()["tenancy_id"]
    r = client.post(f"/api/tenancies/{tid}/end",
                    json={"end_date": "2026-11-30", "final_reading": "90"})
    assert r.status_code == 422
    assert r.json() == {"detail": "reading_below_previous"}


def test_refund_moves_credit_toward_zero(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid, deposit_amount="0").json()["tenancy_id"]
    _pay(owner_engine, co, tid, 11000)  # 9500 charged → credit 1500
    r = client.post(f"/api/tenancies/{tid}/refund", json={"amount": "1500", "reason": "Overpaid"})
    assert r.status_code == 201, r.text
    assert (r.json()["entry_type"], r.json()["amount"], r.json()["balance"]) == (
        "refund", "1500.00", "0.00")
    bad = client.post(f"/api/tenancies/{tid}/refund", json={"amount": "0", "reason": "x"})
    assert bad.status_code == 422
    with owner_engine.begin() as c:
        assert c.execute(text("select count(*) from audit_log where action = 'tenancy.refund'")
                         ).scalar() == 1


def test_update_tenancy_and_tenant(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    out = _enrol(client, uid, charges=[
        {"category": "internet", "name": "Internet", "amount": "2000"}]).json()
    tid = out["tenancy_id"]
    r = client.patch(f"/api/tenancies/{tid}", json={
        "monthly_rent": "20000",
        "charges": [{"category": "garbage", "name": "Garbage", "amount": "300"}]})
    assert r.status_code == 200, r.text
    assert r.json()["monthly_rent"] == "20000.00"
    assert [(c["category"], c["amount"]) for c in r.json()["charges"]] == [
        ("garbage", "300.00")]
    # issued invoice untouched
    assert client.get(f"/api/tenancies/{tid}/invoices").json()[0]["charges"] == "29500.00"

    r = client.patch(f"/api/tenants/{out['tenant_id']}",
                     json={"phone": "0700000000", "email": " Steve.O@X.com "})
    assert r.status_code == 200, r.text
    assert (r.json()["phone"], r.json()["email"]) == ("0700000000", "steve.o@x.com")


def test_enrol_reuses_tenant_by_email(client, owner_engine):
    _, pid, uid = _setup(owner_engine, client)
    uid2 = client.post(f"/api/properties/{pid}/units", json={
        "label": "509", "unit_type": "shop", "default_rent": "5000"}).json()["id"]
    a = _enrol(client, uid).json()
    b = _enrol(client, uid2, email="STEVE@x.com ", full_name="Steve O").json()
    assert a["tenant_id"] == b["tenant_id"]
    assert len(client.get(f"/api/tenants/{a['tenant_id']}").json()["tenancies"]) == 2
    assert [t["full_name"] for t in client.get("/api/tenants?q=steve").json()] == [
        "Steve Otieno"]
    assert client.get("/api/tenants?q=nobody").json() == []


def test_enrol_with_invite_and_accept_links_user(client, owner_engine, sender):
    _, _, uid = _setup(owner_engine, client)
    out = _enrol(client, uid, invite=True).json()
    assert out["invitation_id"] is not None
    assert sender.sent[-1].to == "steve@x.com"
    token = sender.sent[-1].body.split("/invite/")[1].split()[0]
    anon = client.__class__(client.app)
    r = anon.post(f"/api/invitations/{token}/accept", json={"password": "password123"})
    assert r.status_code == 200, r.text
    with owner_engine.begin() as c:
        user_id = c.execute(text("select id from users where email = 'steve@x.com'")).scalar()
        linked = c.execute(text("select user_id from tenants where id = :t"),
                           {"t": out["tenant_id"]}).scalar()
        role = c.execute(text("select role from memberships where user_id = :u"),
                         {"u": user_id}).scalar()
    assert linked == user_id
    assert role == "tenant"
    detail = client.get(f"/api/tenants/{out['tenant_id']}").json()
    assert detail["has_portal_account"] is True
    r = client.post(f"/api/tenants/{out['tenant_id']}/invite")
    assert r.json() == {"detail": "already_member"}


def test_accept_tenant_invite_as_existing_user(client, owner_engine, sender):
    _, _, uid = _setup(owner_engine, client)
    with owner_engine.begin() as c:
        existing = make_user(c, "steve@x.com", password="hunter2hunter2")
    out = _enrol(client, uid, invite=True).json()
    token = sender.sent[-1].body.split("/invite/")[1].split()[0]
    anon = client.__class__(client.app)
    assert anon.post(f"/api/invitations/{token}/accept",
                     json={"password": "wrong-password"}).status_code == 401
    r = anon.post(f"/api/invitations/{token}/accept", json={"password": "hunter2hunter2"})
    assert r.status_code == 200, r.text
    with owner_engine.begin() as c:
        linked = c.execute(text("select user_id from tenants where id = :t"),
                           {"t": out["tenant_id"]}).scalar()
        inv_tenant = c.execute(text("select tenant_id from invitations")).scalar()
    assert linked == existing
    assert inv_tenant == out["tenant_id"]


def test_invite_requires_email(client, owner_engine, sender):
    _, _, uid = _setup(owner_engine, client)
    r = _enrol(client, uid, email=None, invite=True)
    assert r.status_code == 422
    assert r.json() == {"detail": "tenant_email_required"}
    tenant_id = _enrol(client, uid, email=None).json()["tenant_id"]
    r = client.post(f"/api/tenants/{tenant_id}/invite")
    assert r.json() == {"detail": "tenant_email_required"}


def test_other_company_ids_are_404(client, owner_engine):
    _, _, uid_a = _setup(owner_engine, client)
    a = _enrol(client, uid_a).json()
    client.cookies.clear()
    _, _, uid_b = _setup(owner_engine, client, name="Beta", email="b@beta.co.ke")
    r = _enrol(client, uid_a, email="x@x.com")
    assert r.status_code == 404
    assert r.json() == {"detail": "unit_not_found"}
    assert client.get(f"/api/tenants/{a['tenant_id']}").status_code == 404
    assert client.patch(f"/api/tenants/{a['tenant_id']}",
                        json={"phone": "1"}).status_code == 404
    tid = a["tenancy_id"]
    for path in ("ledger", "invoices", "payments", "readings"):
        assert client.get(f"/api/tenancies/{tid}/{path}").status_code == 404
    assert client.post(f"/api/tenancies/{tid}/end",
                       json={"end_date": "2026-11-30"}).status_code == 404
    assert client.post(f"/api/tenancies/{tid}/refund",
                       json={"amount": "1", "reason": "x"}).status_code == 404
    assert client.post(f"/api/tenancies/{tid}/apply-deposit", json={}).status_code == 404
    assert client.get("/api/tenants?status=all").json() == []
    # company B's own allocation starts at its own A1001 / INV1001KE
    b = _enrol(client, uid_b).json()
    assert (b["account_number"], b["invoice_number"]) == ("A1001", "INV1001KE")


def test_refund_is_capped_at_the_credit(client, owner_engine):
    """A refund pays back a credit; more than the credit would invent arrears."""
    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid, deposit_amount="0").json()["tenancy_id"]
    _pay(owner_engine, co, tid, 11000)  # 9500 charged → credit 1500
    r = client.post(f"/api/tenancies/{tid}/refund", json={"amount": "1500.01", "reason": "x"})
    assert (r.status_code, r.json()) == (409, {"detail": "refund_exceeds_credit"})
    assert client.post(f"/api/tenancies/{tid}/refund",
                       json={"amount": "1000", "reason": "x"}).status_code == 201
    r = client.post(f"/api/tenancies/{tid}/refund", json={"amount": "600", "reason": "x"})
    assert (r.status_code, r.json()) == (409, {"detail": "refund_exceeds_credit"})
    # owing (no credit): nothing can be refunded
    tid2 = _enrol(client, _second_unit(client), email="b@x.com").json()["tenancy_id"]
    r = client.post(f"/api/tenancies/{tid2}/refund", json={"amount": "1", "reason": "x"})
    assert (r.status_code, r.json()) == (409, {"detail": "refund_exceeds_credit"})


def _second_unit(client) -> int:
    pid = client.get("/api/properties").json()[0]["id"]
    return client.post(f"/api/properties/{pid}/units", json={
        "label": "509", "unit_type": "two_bedroom", "default_rent": "19000"}).json()["id"]


def test_deposit_not_applied_at_move_out_can_be_applied_then_refunded(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]  # 19000 deposit + 9500 rent
    _pay(owner_engine, co, tid, 28500)  # all paid: balance 0, deposit held 19000
    end = client.post(f"/api/tenancies/{tid}/end", json={"end_date": "2026-11-30"}).json()
    assert (end["tenancy"]["balance"], end["tenancy"]["deposit_held"]) == ("0.00", "19000.00")
    # refunding the deposit directly would create arrears: refused
    r = client.post(f"/api/tenancies/{tid}/refund", json={"amount": "19000", "reason": "x"})
    assert (r.status_code, r.json()) == (409, {"detail": "refund_exceeds_credit"})
    # more than held is refused; part, then the rest by default
    r = client.post(f"/api/tenancies/{tid}/apply-deposit", json={"amount": "19000.01"})
    assert (r.status_code, r.json()) == (409, {"detail": "deposit_exceeds_held"})
    r = client.post(f"/api/tenancies/{tid}/apply-deposit", json={"amount": "4000"})
    assert r.status_code == 201, r.text
    assert (r.json()["entry_type"], r.json()["category"], r.json()["amount"],
            r.json()["balance"]) == ("adjustment", "deposit_applied", "-4000.00", "-4000.00")
    r = client.post(f"/api/tenancies/{tid}/apply-deposit", json={})
    assert r.status_code == 201, r.text
    assert (r.json()["amount"], r.json()["balance"]) == ("-15000.00", "-19000.00")
    t = client.get(f"/api/tenants/{end['tenancy']['tenant_id']}").json()["tenancies"][0]
    assert (t["balance"], t["deposit_held"]) == ("-19000.00", "0.00")
    r = client.post(f"/api/tenancies/{tid}/apply-deposit", json={})
    assert (r.status_code, r.json()) == (409, {"detail": "no_deposit_held"})
    r = client.post(f"/api/tenancies/{tid}/refund",
                    json={"amount": "19000", "reason": "Deposit returned"})
    assert r.status_code == 201, r.text
    assert r.json()["balance"] == "0.00"
    with owner_engine.begin() as c:
        audited = c.execute(text(
            "select data->>'amount' from audit_log where action = 'tenancy.deposit_applied' "
            "order by id")).scalars().all()
    assert audited == ["4000.00", "15000.00"]


def test_apply_deposit_on_active_tenancy(client, owner_engine):
    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]
    r = client.post(f"/api/tenancies/{tid}/apply-deposit", json={})
    assert (r.status_code, r.json()) == (409, {"detail": "no_deposit_held"})  # unpaid
    _pay(owner_engine, co, tid, 28500)
    r = client.post(f"/api/tenancies/{tid}/apply-deposit", json={"amount": "5000"})
    assert r.status_code == 201, r.text
    assert r.json()["balance"] == "-5000.00"


def test_final_reading_of_imported_tenancy_uses_latest_unit_reading(client, owner_engine):
    """No billed water and no reading on/before the start (imported, last reading dated
    later): the final water is measured from the unit's latest reading."""
    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid, start_date="2026-11-01", deposit_amount="0").json()["tenancy_id"]
    with owner_engine.begin() as c:  # like an import: reading dated after the start
        c.execute(text("insert into meter_readings (company_id, unit_id, reading_date, value) "
                       "values (:c, :u, '2026-11-10', 120)"), {"c": co, "u": uid})
    r = client.post(f"/api/tenancies/{tid}/end",
                    json={"end_date": "2026-11-30", "final_reading": "125"})
    assert r.status_code == 200, r.text
    water = _lines(owner_engine, r.json()["final_invoice_id"])
    assert [(c, a) for c, a, _ in water] == [("water", "900.00")]  # 5 m³ × 180


def test_deposit_line_of_final_invoice_counts_as_applied(client, owner_engine):
    """deposit_held: a partly paid deposit (min(charged, paid)) applied at move-out by the
    final invoice's negative 'deposit' line is gone; voiding that invoice restores it."""
    co, _, uid = _setup(owner_engine, client)
    tid = _enrol(client, uid).json()["tenancy_id"]  # 19000 deposit + 9500 rent
    _pay(owner_engine, co, tid, 5000)
    end = client.post(f"/api/tenancies/{tid}/end",
                      json={"end_date": "2026-11-30", "apply_deposit": True}).json()
    assert end["deposit_applied"] == "5000.00"
    assert (end["tenancy"]["balance"], end["tenancy"]["deposit_held"]) == ("18500.00", "0.00")
    inv = client.get(f"/api/invoices/{end['final_invoice_id']}").json()
    assert [(ln["category"], ln["amount"]) for ln in inv["lines"]] == [("deposit", "-5000.00")]
    assert inv["balance_due"] == "18500.00"  # = the ledger balance
    r = client.post(f"/api/invoices/{end['final_invoice_id']}/void", json={"reason": "redo"})
    assert r.status_code == 200, r.text
    t = client.get(f"/api/tenants/{end['tenancy']['tenant_id']}").json()["tenancies"][0]
    assert (t["balance"], t["deposit_held"]) == ("23500.00", "5000.00")


def test_enrol_records_vehicles_and_patch_replaces_them(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    r = _enrol(client, uid, vehicles=[{"reg_number": " kda  123a ", "color": "White"},
                                      {"reg_number": "KCB 9X", "color": " Dark  blue "}])
    assert r.status_code == 201, r.text
    tid = r.json()["tenant_id"]
    assert client.get(f"/api/tenants/{tid}").json()["vehicles"] == [
        {"reg_number": "KDA 123A", "color": "White"}, {"reg_number": "KCB 9X", "color": "Dark blue"}]
    r = client.patch(f"/api/tenants/{tid}", json={"vehicles": [{"reg_number": "KDD 1", "color": "Red"}]})
    assert r.status_code == 200 and r.json()["vehicles"] == [{"reg_number": "KDD 1", "color": "Red"}]
    assert client.patch(f"/api/tenants/{tid}", json={"phone": "0700"}).json()["vehicles"] == [
        {"reg_number": "KDD 1", "color": "Red"}]  # omitted: unchanged
    assert client.patch(f"/api/tenants/{tid}", json={"vehicles": []}).json()["vehicles"] == []
    reg = client.get("/api/reports/tenant-register").json()
    assert reg[0]["vehicles"] == ""


def test_vehicle_validation(client, owner_engine):
    _, _, uid = _setup(owner_engine, client)
    dup = [{"reg_number": "KDA 1A", "color": "White"}, {"reg_number": "kda 1a", "color": "Red"}]
    assert _enrol(client, uid, vehicles=dup).status_code == 422
    assert _enrol(client, uid, vehicles=[{"reg_number": "KDA 1A", "color": ""}]).status_code == 422
    many = [{"reg_number": f"KDA {n}A", "color": "Grey"} for n in range(11)]
    assert _enrol(client, uid, vehicles=many).status_code == 422
    tid = _enrol(client, uid).json()["tenant_id"]
    assert client.get(f"/api/tenants/{tid}").json()["vehicles"] == []
    assert client.patch(f"/api/tenants/{tid}", json={"vehicles": None}).status_code == 422
