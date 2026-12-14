"""Tenant portal API (Task 5): read-only, own data only, under the RLS tenant context."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import clock
from app.emailer import ConsoleEmailSender, get_email_sender
from app.main import app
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


def _company(owner_engine, client, name, admin_email):
    """Company with paybill and water rate 180, property 'Elim Springs', units 508 and 509."""
    with owner_engine.begin() as c:
        co = make_company(c, name)
        c.execute(text("update companies set water_rate = 180, paybill = '4131959', "
                       "token_paybill = '4576560' where id = :c"), {"c": co})
        add_membership(c, co, make_user(c, admin_email), "company_admin")
    login(client, admin_email)
    pid = client.post("/api/properties", json={"name": f"{name} Springs"}).json()["id"]
    units = [client.post(f"/api/properties/{pid}/units", json={
        "label": label, "unit_type": "two_bedroom", "default_rent": "19000"}).json()["id"]
        for label in ("508", "509")]
    return co, units


def _enrol(client, uid, full_name, email, **kw):
    r = client.post("/api/tenants/enrol", json={
        "full_name": full_name, "email": email, "unit_id": uid, "start_date": "2026-10-01",
        "deposit_amount": "0", **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _pay(client, tenancy_id, amount, ref, paid_at):
    r = client.post("/api/payments", json={"tenancy_id": tenancy_id, "amount": amount,
                                           "paid_at": paid_at, "method": "mpesa",
                                           "reference": ref})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _reading(client, uid, on, value):
    r = client.post("/api/readings/bulk", json={
        "reading_date": on, "readings": [{"unit_id": uid, "value": value}]})
    assert r.status_code == 200, r.text


def _portal_user(owner_engine, company_id, tenant_id, email):
    """A user with a tenant membership, linked to the tenant record (as accepting does)."""
    with owner_engine.begin() as c:
        u = c.execute(text("select id from users where email = :e"), {"e": email}).scalar()
        if u is None:
            u = make_user(c, email)
        add_membership(c, company_id, u, "tenant")
        c.execute(text("update tenants set user_id = :u where id = :t"),
                  {"u": u, "t": tenant_id})
    return u


def _client(email):
    c = TestClient(app)
    login(c, email)
    return c


@pytest.fixture
def estate(owner_engine, client):
    """Steve (unit 508): Oct move-in paid, Nov issued and part paid, Dec draft.
    Jane (unit 509, reading 5 from the previous tenant on 1 Sep): Oct move-in open, Nov voided,
    Dec draft."""
    co, (u1, u2) = _company(owner_engine, client, "Palasy", "a@palasy.co.ke")
    CLOCK["today"] = date(2026, 9, 1)
    _reading(client, u2, "2026-09-01", "5")
    CLOCK["today"] = date(2026, 10, 1)
    steve = _enrol(client, u1, "Stephen Kosgey", "steve@x.com", opening_reading="117",
                   account_number="0015080106",
                   charges=[{"category": "internet", "name": "Internet", "amount": "2000"},
                            {"category": "garbage", "name": "Garbage", "amount": "300"}])
    jane = _enrol(client, u2, "Jane Wanjiru", "jane@x.com", opening_reading="40")
    p1 = _pay(client, steve["tenancy_id"], "21300", "MOVEIN1", "2026-10-02T10:00:00+03:00")

    CLOCK["today"] = date(2026, 10, 27)
    _reading(client, u1, "2026-10-27", "127")
    _reading(client, u2, "2026-10-27", "45")
    nov_run = client.post("/api/billing-runs", json={}).json()
    assert client.post(f"/api/billing-runs/{nov_run['id']}/issue").status_code == 200
    nov = {i["tenancy_id"]: i["id"] for i in nov_run["invoices"]}
    p2 = _pay(client, steve["tenancy_id"], "20300", "QKR123", "2026-11-05T09:00:00+03:00")
    r = client.post(f"/api/invoices/{nov[jane['tenancy_id']]}/void", json={"reason": "wrong"})
    assert r.status_code == 200, r.text

    CLOCK["today"] = date(2026, 11, 27)
    _reading(client, u1, "2026-11-27", "129")
    dec_run = client.post("/api/billing-runs", json={}).json()
    dec = {i["tenancy_id"]: i["id"] for i in dec_run["invoices"]}

    steve_user = _portal_user(owner_engine, co, steve["tenant_id"], "steve@x.com")
    _portal_user(owner_engine, co, jane["tenant_id"], "jane@x.com")
    return {"company": co, "units": (u1, u2), "steve": steve, "jane": jane,
            "steve_user": steve_user, "nov": nov, "dec": dec, "payments": (p1, p2)}


def test_overview_invoices_payments_and_water(estate, client):
    s = estate["steve"]
    nov_id = estate["nov"][s["tenancy_id"]]
    tc = _client("steve@x.com")

    ov = tc.get("/api/portal/overview")
    assert ov.status_code == 200, ov.text
    ov = ov.json()
    assert ov["tenant"]["full_name"] == "Stephen Kosgey"
    assert ov["company"]["paybill"] == "4131959"
    (ty,) = ov["tenancies"]
    assert (ty["id"], ty["property_name"], ty["unit_label"], ty["monthly_rent"],
            ty["start_date"], ty["account_number"], ty["paybill"], ty["status"]) == (
        s["tenancy_id"], "Palasy Springs", "508", "19000.00", "2026-10-01", "0015080106",
        "4131959", "active")
    # Nov: 19000 + water 1800 + 2000 + 300 = 23100; paid 20300 -> 2800
    assert ty["balance"] == ov["balance"] == "2800.00"
    assert [i["id"] for i in ov["open_invoices"]] == [nov_id]
    assert [p["reference"] for p in ov["recent_payments"]] == ["QKR123", "MOVEIN1"]

    inv = tc.get("/api/portal/invoices").json()
    rows = inv["invoices"]
    assert [r["status"] for r in rows] == ["open", "closed"]  # the Dec draft is hidden
    nov = rows[0]
    assert (nov["id"], nov["number"], nov["period"], nov["rent"], nov["water"],
            nov["internet"], nov["service_charge"], nov["other"], nov["charges"],
            nov["balance_bf"], nov["total"], nov["paid"], nov["balance_due"]) == (
        nov_id, "INV1003KE", "2026-11-01", "19000.00", "1800.00", "2000.00", "0.00",
        "300.00", "23100.00", "0.00", "23100.00", "20300.00", "2800.00")
    oct_charges = rows[1]["charges"]
    assert oct_charges == "21300.00"
    assert inv["total_invoiced"] == "44400.00"  # new charges only (21300 + 23100)
    assert inv["total_paid"] == "41600.00"
    assert inv["outstanding"] == "2800.00"

    d = tc.get(f"/api/portal/invoices/{nov_id}")
    assert d.status_code == 200, d.text
    d = d.json()
    assert (d["number"], d["tenant_name"], d["unit_label"], d["paybill"], d["total"],
            d["paid"], d["balance_due"]) == ("INV1003KE", "Stephen Kosgey", "508", "4131959",
                                             "23100.00", "20300.00", "2800.00")
    assert [ln["category"] for ln in d["lines"]] == ["rent", "water", "internet", "garbage"]
    assert "meta" not in d["lines"][0]
    assert [p["reference"] for p in d["payments"]] == ["QKR123"]
    pdf = tc.get(f"/api/portal/invoices/{nov_id}/pdf")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")
    assert pdf.headers["content-disposition"] == 'inline; filename="INV1003KE.pdf"'
    # a receipt only once the invoice is paid in full: November still owes 2,800
    r = tc.get(f"/api/portal/invoices/{nov_id}/receipt")
    assert (r.status_code, r.json()) == (409, {"detail": "invoice_not_paid"})
    paid_row = next(x for x in rows if x["id"] != nov_id)
    assert (paid_row["balance_due"], paid_row["paid"]) == ("0.00", "21300.00")
    r = tc.get(f"/api/portal/invoices/{paid_row['id']}/receipt")
    assert r.status_code == 200, r.text
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"] == f'inline; filename="RCT-{paid_row["number"]}.pdf"'
    assert client.get(f"/api/invoices/{paid_row['id']}/receipt").content.startswith(b"%PDF")
    assert client.get(f"/api/invoices/{nov_id}/receipt").status_code == 409
    dec_id = estate["dec"][s["tenancy_id"]]
    assert tc.get(f"/api/portal/invoices/{dec_id}").json() == {"detail": "not_found"}
    assert tc.get(f"/api/portal/invoices/{dec_id}/receipt").status_code == 404
    assert tc.get(f"/api/portal/invoices/{dec_id}/pdf").status_code == 404

    pays = tc.get("/api/portal/payments").json()
    assert (pays["total"], pays["count"]) == ("41600.00", 2)
    first = pays["payments"][0]
    assert (first["amount"], first["reference"], first["invoice_number"], first["for_month"],
            first["property_name"], first["unit_label"]) == (
        "20300.00", "QKR123", "INV1003KE", "2026-11-01", "Palasy Springs", "508")

    w = tc.get("/api/portal/water").json()
    (wt,) = w["tenancies"]
    assert [(r["reading_date"], r["value"], r["consumption"]) for r in wt["readings"]] == [
        ("2026-10-01", "117.00", None), ("2026-10-27", "127.00", "10.00"),
        ("2026-11-27", "129.00", "2.00")]
    assert wt["total_consumption"] == w["total_consumption"] == "12.00"


def test_tenant_sees_only_own_data(estate):
    s, j = estate["steve"], estate["jane"]
    steve_nov = estate["nov"][s["tenancy_id"]]
    jane_nov = estate["nov"][j["tenancy_id"]]
    tc = _client("jane@x.com")

    ov = tc.get("/api/portal/overview").json()
    assert [t["id"] for t in ov["tenancies"]] == [j["tenancy_id"]]
    assert ov["recent_payments"] == []
    inv = tc.get("/api/portal/invoices").json()
    # only the move-in invoice: Nov is void, Dec is draft
    assert [(r["id"], r["status"]) for r in inv["invoices"]] == [(j["invoice_id"], "open")]
    assert inv["total_paid"] == "0.00"
    for path in (f"/api/portal/invoices/{steve_nov}", f"/api/portal/invoices/{steve_nov}/pdf",
                 f"/api/portal/invoices/{s['invoice_id']}",
                 f"/api/portal/invoices/{jane_nov}"):  # own but void
        r = tc.get(path)
        assert (r.status_code, r.json()) == (404, {"detail": "not_found"}), path
    pays = tc.get("/api/portal/payments").json()
    assert (pays["count"], pays["total"], pays["payments"]) == (0, "0.00", [])
    # water: from her opening reading (the previous tenant's 1 Sep reading is not hers)
    w = tc.get("/api/portal/water").json()
    assert [(r["reading_date"], r["consumption"]) for r in w["tenancies"][0]["readings"]] == [
        ("2026-10-01", None), ("2026-10-27", "5.00")]
    for path in ("/api/portal/overview", "/api/portal/invoices", "/api/portal/payments",
                 "/api/portal/water"):
        body = tc.get(path).text
        assert "Stephen" not in body and "QKR123" not in body and "0015080106" not in body


def test_staff_routes_reject_tenant_and_portal_rejects_staff(client, estate):
    s = estate["steve"]
    tc = _client("steve@x.com")
    for method, path in (
        ("GET", "/api/tenants"), ("GET", f"/api/tenants/{s['tenant_id']}"),
        ("GET", "/api/invoices"), ("GET", f"/api/invoices/{s['invoice_id']}"),
        ("GET", f"/api/invoices/{s['invoice_id']}/pdf"), ("GET", "/api/payments"),
        ("GET", "/api/billing-runs"), ("GET", "/api/dashboard"),
        ("GET", "/api/reports/arrears"), ("GET", f"/api/tenancies/{s['tenancy_id']}/ledger"),
        ("GET", "/api/properties"), ("GET", "/api/staff"),
        ("POST", f"/api/invoices/{s['invoice_id']}/void"),
    ):
        r = tc.request(method, path, json={"reason": "x"} if method == "POST" else None)
        assert (r.status_code, r.json()) == (403, {"detail": "forbidden"}), path
    # staff are not tenants
    assert client.get("/api/portal/overview").json() == {"detail": "forbidden"}
    # GET only
    assert tc.post("/api/portal/overview").status_code == 405


def test_tenant_membership_without_linked_record(owner_engine, client):
    co, _ = _company(owner_engine, client, "Palasy", "a@palasy.co.ke")
    with owner_engine.begin() as c:
        add_membership(c, co, make_user(c, "lost@x.com"), "tenant")
    r = _client("lost@x.com").get("/api/portal/overview")
    assert (r.status_code, r.json()) == (403, {"detail": "tenant_not_linked"})


def test_accepted_invitation_gives_tenant_session(owner_engine, client, sender):
    _, (u1, _) = _company(owner_engine, client, "Palasy", "a@palasy.co.ke")
    out = _enrol(client, u1, "Stephen Kosgey", "steve@x.com", invite=True)
    token = sender.sent[-1].body.split("/invite/")[1].split()[0]
    tc = TestClient(app)
    r = tc.post(f"/api/invitations/{token}/accept", json={"password": "password123"})
    assert r.status_code == 200, r.text
    me = tc.get("/api/auth/me").json()
    assert [(c["name"], c["role"]) for c in me["companies"]] == [("Palasy", "tenant")]
    assert me["active_company_id"] == me["companies"][0]["id"]
    ov = tc.get("/api/portal/overview").json()
    assert [t["id"] for t in ov["tenancies"]] == [out["tenancy_id"]]
    # a fresh login lands on the same tenant session
    tc2 = _client("steve@x.com")
    assert tc2.get("/api/auth/me").json()["companies"][0]["role"] == "tenant"
    assert tc2.get("/api/portal/overview").status_code == 200


def test_tenant_of_two_companies_sees_only_active_company(owner_engine, estate):
    s = estate["steve"]
    other = TestClient(app)
    co2, (v1, _) = _company(owner_engine, other, "Zebra", "a@zebra.co.ke")
    z = _enrol(other, v1, "Stephen Kosgey", "steve@x.com", account_number="ZEB-1")
    _pay(other, z["tenancy_id"], "19000", "ZEBPAY", "2026-10-03T10:00:00+03:00")
    _portal_user(owner_engine, co2, z["tenant_id"], "steve@x.com")

    tc = _client("steve@x.com")
    me = tc.get("/api/auth/me").json()
    assert {(c["id"], c["role"]) for c in me["companies"]} == {
        (estate["company"], "tenant"), (co2, "tenant")}
    assert tc.post("/api/auth/switch-company",
                   json={"company_id": estate["company"]}).status_code == 200
    ov = tc.get("/api/portal/overview").json()
    assert [t["id"] for t in ov["tenancies"]] == [s["tenancy_id"]]
    assert "ZEBPAY" not in tc.get("/api/portal/payments").text
    assert tc.get(f"/api/portal/invoices/{z['invoice_id']}").status_code == 404

    assert tc.post("/api/auth/switch-company", json={"company_id": co2}).status_code == 200
    ov = tc.get("/api/portal/overview").json()
    assert [t["account_number"] for t in ov["tenancies"]] == ["ZEB-1"]
    assert ov["company"]["name"] == "Zebra"
    assert [p["reference"] for p in tc.get("/api/portal/payments").json()["payments"]] == [
        "ZEBPAY"]
    assert [r["id"] for r in tc.get("/api/portal/invoices").json()["invoices"]] == [
        z["invoice_id"]]
    assert tc.get(f"/api/portal/invoices/{s['invoice_id']}").status_code == 404


def test_your_details_and_matched_payments_only(owner_engine, client, estate):
    s = estate["steve"]
    nov_id = estate["nov"][s["tenancy_id"]]
    r = client.patch(f"/api/tenants/{s['tenant_id']}", json={
        "id_number": "12345678", "emergency_name": "Mary K", "emergency_phone": "0711000000"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/payments/{estate['payments'][1]}/reverse", json={"reason": "bounced"})
    assert r.status_code == 200, r.text
    tc = _client("steve@x.com")
    t = tc.get("/api/portal/overview").json()["tenant"]
    assert (t["id_number"], t["emergency_name"], t["emergency_phone"]) == (
        "12345678", "Mary K", "0711000000")
    d = tc.get(f"/api/portal/invoices/{nov_id}").json()
    assert (d["payments"], d["paid"], d["balance_due"]) == ([], "0.00", "23100.00")
    # the staff view still lists the reversed payment
    staff = client.get(f"/api/invoices/{nov_id}").json()
    assert [p["status"] for p in staff["payments"]] == ["reversed"]


def test_staff_who_is_also_a_tenant_gets_both(owner_engine, client, estate):
    """A staff member renting a unit in the same company: staff routes and the portal both
    work, and /auth/me lists the company once with both roles."""
    s = estate["steve"]
    with owner_engine.begin() as c:
        add_membership(c, estate["company"], estate["steve_user"], "company_staff")
    tc = _client("steve@x.com")
    me = tc.get("/api/auth/me").json()
    assert [(c["id"], c["role"], c["roles"]) for c in me["companies"]] == [
        (estate["company"], "company_staff", ["company_staff", "tenant"])]
    assert tc.get("/api/tenants").status_code == 200
    assert tc.get(f"/api/invoices/{estate['nov'][estate['jane']['tenancy_id']]}").status_code \
        == 200  # staff see the whole company
    ov = tc.get("/api/portal/overview")
    assert ov.status_code == 200, ov.text
    assert [t["id"] for t in ov.json()["tenancies"]] == [s["tenancy_id"]]
    assert tc.put("/api/company", json={}).json() == {"detail": "forbidden"}  # admin only
    # admin role wins when present, and admin-only routes pass the role check
    with owner_engine.begin() as c:
        add_membership(c, estate["company"], estate["steve_user"], "company_admin")
    me = tc.get("/api/auth/me").json()
    assert [(c["role"], c["roles"]) for c in me["companies"]] == [
        ("company_admin", ["company_admin", "company_staff", "tenant"])]
    assert tc.put("/api/company", json={}).status_code == 422  # past the role check


def test_second_tenant_record_cannot_link_same_user(owner_engine, client, estate, sender):
    s = estate["steve"]
    # Steve's record changes email; a new record with his old email is invited
    assert client.patch(f"/api/tenants/{s['tenant_id']}",
                        json={"email": "steve.old@x.com"}).status_code == 200
    pid = client.get("/api/properties").json()[0]["id"]
    uid = client.post(f"/api/properties/{pid}/units", json={
        "label": "510", "unit_type": "studio", "default_rent": "9000"}).json()["id"]
    out = _enrol(client, uid, "Steve Again", "steve@x.com", invite=True)
    token = sender.sent[-1].body.split("/invite/")[1].split()[0]
    r = TestClient(app).post(f"/api/invitations/{token}/accept",
                             json={"password": "password123"})
    assert (r.status_code, r.json()) == (409, {"detail": "tenant_already_linked"})
    with owner_engine.begin() as c:
        linked = c.execute(text("select id from tenants where user_id = :u order by id"),
                           {"u": estate["steve_user"]}).scalars().all()
        accepted = c.execute(text("select accepted_at from invitations where tenant_id = :t"),
                             {"t": out["tenant_id"]}).scalar()
    assert linked == [s["tenant_id"]]
    assert accepted is None
    # the database backstop
    with pytest.raises(Exception, match="uq_tenants_company_user"), owner_engine.begin() as c:
        c.execute(text("update tenants set user_id = :u where id = :t"),
                  {"u": estate["steve_user"], "t": out["tenant_id"]})


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture
def storage(tmp_path, monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_portal_company_logo(owner_engine, client, estate, storage):
    tc = _client("steve@x.com")
    assert tc.get("/api/portal/overview").json()["company"]["has_logo"] is False
    assert tc.get("/api/portal/company/logo").json() == {"detail": "not_found"}

    # The admin (client) uploads the logo; the tenant now sees it.
    assert client.post("/api/company/logo",
                       files={"file": ("l.png", PNG, "image/png")}).status_code == 200
    assert tc.get("/api/portal/overview").json()["company"]["has_logo"] is True
    g = tc.get("/api/portal/company/logo")
    assert g.status_code == 200
    assert g.headers["content-type"] == "image/png"
    assert g.content == PNG

    # Staff are not tenants; the route is tenant-scoped like the rest of the portal.
    assert client.get("/api/portal/company/logo").json() == {"detail": "forbidden"}

    # A tenant of another company (no logo) gets that company's answer, never Palasy's logo.
    other = TestClient(app)
    co2, (v1, _) = _company(owner_engine, other, "Zebra", "a@zebra.co.ke")
    z = _enrol(other, v1, "Zed Tenant", "zed@x.com", account_number="ZEB-9")
    _portal_user(owner_engine, co2, z["tenant_id"], "zed@x.com")
    zc = _client("zed@x.com")
    assert zc.get("/api/portal/overview").json()["company"]["has_logo"] is False
    assert zc.get("/api/portal/company/logo").status_code == 404


def test_overview_query_count_does_not_grow_with_tenancies(owner_engine, client, sender):
    from sqlalchemy import event

    from app.db import app_engine

    co, (u1, u2) = _company(owner_engine, client, "Palasy", "a@palasy.co.ke")
    pid = client.get("/api/properties").json()[0]["id"]
    u3 = client.post(f"/api/properties/{pid}/units", json={
        "label": "510", "unit_type": "two_bedroom", "default_rent": "19000"}).json()["id"]
    first = _enrol(client, u1, "Stephen Kosgey", "steve@x.com", account_number="A-1")
    _portal_user(owner_engine, co, first["tenant_id"], "steve@x.com")
    tc = _client("steve@x.com")

    def statements() -> int:
        seen: list[str] = []

        def count(conn, cursor, statement, *a):
            seen.append(statement)

        event.listen(app_engine, "before_cursor_execute", count)
        try:
            assert tc.get("/api/portal/overview").status_code == 200
        finally:
            event.remove(app_engine, "before_cursor_execute", count)
        return len(seen)

    one = statements()
    for uid, acct in ((u2, "A-2"), (u3, "A-3")):
        again = _enrol(client, uid, "Stephen Kosgey", "steve@x.com", account_number=acct)
        assert again["tenant_id"] == first["tenant_id"]
    assert len(tc.get("/api/portal/overview").json()["tenancies"]) == 3
    assert statements() == one
