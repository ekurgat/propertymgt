"""M-Pesa Daraja C2B (Task 11): settings, URL registration and confirmation callbacks."""

import base64
import json
from datetime import date
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import clock, crypto
from app.billing import service as billing
from app.emailer import ConsoleEmailSender, get_email_sender
from app.main import app
from app.mpesa import daraja
from tests.factories import add_membership, login, make_company, make_user

KEY, SECRET = "ck_live_abc123", "cs_live_xyz789"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 10, 1))


@pytest.fixture
def sender():
    s = ConsoleEmailSender()
    app.dependency_overrides[get_email_sender] = lambda: s
    yield s
    app.dependency_overrides.pop(get_email_sender, None)


@pytest.fixture
def safaricom():
    """A client with no session and no CSRF token, as Safaricom calls."""
    with TestClient(app) as c:
        yield c


def _setup_company(owner_engine, client, name, email):
    with owner_engine.begin() as c:
        cid = make_company(c, name)
        user = make_user(c, email)
        add_membership(c, cid, user, "company_admin")
    login(client, email)
    pid = client.post("/api/properties", json={"name": f"{name} Court"}).json()["id"]
    uid = client.post(f"/api/properties/{pid}/units", json={
        "label": "508", "unit_type": "two_bedroom", "default_rent": "19000"}).json()["id"]
    r = client.post("/api/tenants/enrol", json={
        "full_name": "Stephen Kosgey", "email": f"steve@{name.lower()}.ke", "unit_id": uid,
        "start_date": "2026-10-01", "deposit_amount": "0", "account_number": "0015080106"})
    assert r.status_code == 201, r.text
    return {"company": cid, "tenancy": r.json()}


def _configure(client, shortcode="600999") -> dict:
    r = client.put("/api/company/mpesa", json={
        "shortcode": shortcode, "environment": "sandbox",
        "consumer_key": KEY, "consumer_secret": SECRET})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def co(owner_engine, client):
    w = _setup_company(owner_engine, client, "Palasy", "a@palasy.co.ke")
    cfg = _configure(client)
    w["token"] = cfg["confirmation_url"].split("/")[-2]
    return w


def _confirmation(trans_id="TKL1ABCD23", amount="5000.00", account=" 0015080106 ", **kw):
    return {"TransactionType": "Pay Bill", "TransID": trans_id, "TransTime": "20261002233000",
            "TransAmount": amount, "BusinessShortCode": "600999", "BillRefNumber": account,
            "InvoiceNumber": "", "OrgAccountBalance": "", "ThirdPartyTransID": "",
            "MSISDN": "254722685065", "FirstName": "STEPHEN", "MiddleName": "",
            "LastName": "KOSGEY", **kw}


def _post(safaricom, token, body, kind="confirmation"):
    return safaricom.post(f"/api/daraja/{token}/{kind}", json=body)


def _q(owner_engine, sql, **params):
    with owner_engine.connect() as c:
        return [tuple(r) for r in c.execute(text(sql), params)]


ACK = {"ResultCode": 0, "ResultDesc": "Accepted"}


# ---------------------------------------------------------------- settings

def test_config_is_encrypted_and_secrets_never_returned(client, co, owner_engine):
    out = client.get("/api/company/mpesa").json()
    token = co["token"]
    assert len(token) == 64 and int(token, 16) >= 0  # 256-bit hex
    assert out == {
        "configured": True, "shortcode": "600999", "environment": "sandbox",
        "consumer_key_set": True, "consumer_secret_set": True,
        "confirmation_url": f"https://tenms.test/api/daraja/{token}/confirmation",
        "validation_url": f"https://tenms.test/api/daraja/{token}/validation",
        "registered_at": None,
    }
    body = json.dumps(out)
    assert KEY not in body and SECRET not in body
    [(key_enc, secret_enc)] = _q(owner_engine,
                                 "select consumer_key_enc, consumer_secret_enc from daraja_configs")
    assert KEY not in key_enc and SECRET not in secret_enc
    assert (crypto.decrypt(key_enc), crypto.decrypt(secret_enc)) == (KEY, SECRET)

    # blank secrets keep the stored ones; the token never changes
    r = client.put("/api/company/mpesa", json={
        "shortcode": "600999", "environment": "production", "consumer_key": "", })
    assert r.status_code == 200, r.text
    assert r.json()["confirmation_url"] == out["confirmation_url"]
    assert _q(owner_engine, "select consumer_key_enc, consumer_secret_enc, environment "
              "from daraja_configs") == [(key_enc, secret_enc, "production")]
    audit = _q(owner_engine, "select data::text from audit_log "
               "where action = 'mpesa.settings.updated'")
    assert len(audit) == 2 and all(KEY not in a and SECRET not in a for (a,) in audit)


def test_first_save_needs_credentials_and_admin(client, owner_engine):
    with owner_engine.begin() as c:
        cid = make_company(c, "Co")
        add_membership(c, cid, make_user(c, "admin@co.ke"), "company_admin")
        add_membership(c, cid, make_user(c, "staff@co.ke"), "company_staff")
    login(client, "admin@co.ke")
    assert client.get("/api/company/mpesa").json()["configured"] is False
    r = client.put("/api/company/mpesa", json={"shortcode": "600999",
                                               "environment": "sandbox", "consumer_key": KEY})
    assert (r.status_code, r.json()) == (422, {"detail": "mpesa_credentials_required"})
    r = client.put("/api/company/mpesa", json={"shortcode": "60x", "environment": "sandbox"})
    assert r.status_code == 422
    r = client.post("/api/company/mpesa/register")
    assert (r.status_code, r.json()) == (409, {"detail": "mpesa_not_configured"})
    login(client, "staff@co.ke")
    for method, path in (("GET", ""), ("PUT", ""), ("POST", "/register"), ("GET", "/callbacks")):
        r = client.request(method, f"/api/company/mpesa{path}",
                           json={"shortcode": "600999", "environment": "sandbox"})
        assert (r.status_code, r.json()) == (403, {"detail": "forbidden"}), (method, path)


def _mock_daraja(monkeypatch, handler):
    calls: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request)

    monkeypatch.setattr(daraja, "client",
                        lambda: httpx.Client(transport=httpx.MockTransport(record)))
    return calls


def test_register_calls_daraja_with_the_right_payload(client, co, monkeypatch, owner_engine):
    def handler(request):
        if request.url.path == "/oauth/v1/generate":
            return httpx.Response(200, json={"access_token": "tok123", "expires_in": "3599"})
        return httpx.Response(200, json={"OriginatorCoversationID": "x", "ResponseCode": "0",
                                         "ResponseDescription": "Success"})

    calls = _mock_daraja(monkeypatch, handler)
    r = client.post("/api/company/mpesa/register")
    assert r.status_code == 200, r.text
    assert r.json()["message"] == "Success" and r.json()["registered_at"]
    oauth, register = calls
    assert str(oauth.url) == ("https://sandbox.safaricom.co.ke/oauth/v1/generate"
                              "?grant_type=client_credentials")
    assert oauth.method == "GET"
    assert oauth.headers["authorization"] == "Basic " + base64.b64encode(
        f"{KEY}:{SECRET}".encode()).decode()
    assert (register.method, str(register.url)) == (
        "POST", "https://sandbox.safaricom.co.ke/mpesa/c2b/v1/registerurl")
    assert register.headers["authorization"] == "Bearer tok123"
    token = co["token"]
    assert json.loads(register.content) == {
        "ShortCode": "600999", "ResponseType": "Completed",
        "ConfirmationURL": f"https://tenms.test/api/daraja/{token}/confirmation",
        "ValidationURL": f"https://tenms.test/api/daraja/{token}/validation",
    }
    assert client.get("/api/company/mpesa").json()["registered_at"]
    assert _q(owner_engine, "select count(*) from audit_log "
              "where action = 'mpesa.urls.registered'") == [(1,)]
    # changing the shortcode means registering again
    _configure(client, shortcode="600111")
    assert client.get("/api/company/mpesa").json()["registered_at"] is None


def test_register_failures_are_reported(client, co, monkeypatch):
    _mock_daraja(monkeypatch, lambda req: httpx.Response(
        400, json={"errorCode": "400.008.01", "errorMessage": "Invalid Authentication"}))
    r = client.post("/api/company/mpesa/register")
    assert (r.status_code, r.json()) == (
        502, {"detail": "mpesa_auth_failed", "message": "Invalid Authentication"})

    def refuse(request):
        if request.url.path == "/oauth/v1/generate":
            return httpx.Response(200, json={"access_token": "tok"})
        return httpx.Response(400, json={"errorMessage": "Duplicate notification info"})

    _mock_daraja(monkeypatch, refuse)
    r = client.post("/api/company/mpesa/register")
    assert (r.status_code, r.json()) == (
        502, {"detail": "mpesa_register_failed", "message": "Duplicate notification info"})

    def down(request):
        raise httpx.ConnectTimeout("timed out")

    _mock_daraja(monkeypatch, down)
    r = client.post("/api/company/mpesa/register")
    assert (r.status_code, r.json()) == (502, {"detail": "mpesa_unreachable"})
    assert client.get("/api/company/mpesa").json()["registered_at"] is None


# ---------------------------------------------------------------- callbacks

def test_confirmation_creates_a_matched_payment(client, co, safaricom, owner_engine, sender):
    tenancy = co["tenancy"]
    assert _post(safaricom, co["token"], {"x": 1}, "validation").json() == ACK
    r = _post(safaricom, co["token"], _confirmation(amount=5000))  # a number, not a string
    assert (r.status_code, r.json()) == (200, ACK)

    [(pid, status, source, method, ref, amount, invoice_id, account_ref, name, phone,
      paid_at)] = _q(owner_engine,
                     "select id, status, source, method, reference, amount, invoice_id, "
                     "account_ref, payer_name, payer_phone, "
                     "to_char(paid_at at time zone 'Africa/Nairobi', 'YYYY-MM-DD HH24:MI') "
                     "from payments")
    assert (status, source, method, ref, amount, invoice_id, account_ref, name, phone,
            paid_at) == ("matched", "daraja", "mpesa", "TKL1ABCD23", Decimal("5000.00"),
                         tenancy["invoice_id"], "0015080106", "STEPHEN KOSGEY",
                         "254722685065", "2026-10-02 23:30")
    assert _q(owner_engine, "select entry_type, amount, entry_date, payment_id from "
              "ledger_entries where tenancy_id = :t and entry_type = 'payment'",
              t=tenancy["tenancy_id"]) == [("payment", Decimal("-5000.00"), date(2026, 10, 2),
                                            pid)]
    [(raw, processed_at, error, cb_payment)] = _q(
        owner_engine, "select raw, processed_at, error, payment_id from daraja_callbacks")
    assert raw["TransID"] == "TKL1ABCD23" and processed_at and error is None
    assert cb_payment == pid
    assert [e.subject for e in sender.sent] == ["Payment received: KSh 5,000.00"]

    rows = client.get("/api/company/mpesa/callbacks").json()
    assert [(c["trans_id"], c["amount"], c["account"], c["status"], c["payment_id"],
             c["payment_status"]) for c in rows] == [
        ("TKL1ABCD23", "5000", " 0015080106 ", "recorded", pid, "matched")]


def test_unknown_account_goes_to_suspense(client, co, safaricom, owner_engine):
    r = _post(safaricom, co["token"], _confirmation(account="WRONG-ACC"))
    assert r.json() == ACK
    assert _q(owner_engine, "select status, tenancy_id, invoice_id, account_ref, source "
              "from payments") == [("unmatched", None, None, "WRONG-ACC", "daraja")]
    assert _q(owner_engine, "select count(*) from ledger_entries "
              "where entry_type = 'payment'") == [(0,)]
    unmatched = client.get("/api/payments?status=unmatched").json()
    assert [p["reference"] for p in unmatched] == ["TKL1ABCD23"]


def test_duplicate_trans_id_is_acknowledged_without_a_second_payment(
    client, co, safaricom, owner_engine
):
    assert _post(safaricom, co["token"], _confirmation()).json() == ACK
    # the same TransID again (Safaricom retries), and one already entered from a statement
    assert _post(safaricom, co["token"], _confirmation(trans_id="tkl1abcd23")).json() == ACK
    assert _q(owner_engine, "select count(*) from payments") == [(1,)]
    assert _q(owner_engine, "select error, payment_id is null, processed_at is not null "
              "from daraja_callbacks order by id") == [
        (None, False, True), ("duplicate_reference", True, True)]
    assert _q(owner_engine, "select count(*) from ledger_entries "
              "where entry_type = 'payment'") == [(1,)]
    statuses = [c["status"] for c in client.get("/api/company/mpesa/callbacks").json()]
    assert statuses == ["duplicate", "recorded"]


def test_processing_error_is_logged_and_acknowledged(
    client, co, safaricom, owner_engine, monkeypatch
):
    def boom(*a, **kw):
        raise RuntimeError("database exploded")

    monkeypatch.setattr(billing, "record_payment", boom)
    r = _post(safaricom, co["token"], _confirmation())
    assert (r.status_code, r.json()) == (200, ACK)
    assert _q(owner_engine, "select count(*) from payments") == [(0,)]
    [(raw, error, processed_at)] = _q(
        owner_engine, "select raw, error, processed_at from daraja_callbacks")
    assert (raw["TransID"], error, processed_at) == ("TKL1ABCD23", "RuntimeError", None)
    monkeypatch.undo()

    # bad data is kept too, with the reason
    for body, reason in ((_confirmation(trans_id="B1", amount="abc"), "invalid_amount"),
                         (_confirmation(trans_id="B2", TransTime="2026-10-02"),
                          "invalid_trans_time"),
                         ({"TransAmount": "10"}, "invalid_callback")):
        assert _post(safaricom, co["token"], body).json() == ACK
        assert _q(owner_engine, "select error from daraja_callbacks order by id desc "
                  "limit 1") == [(reason,)]
    r = safaricom.post(f"/api/daraja/{co['token']}/confirmation", content=b"not json")
    assert r.json() == ACK
    assert _q(owner_engine, "select raw, error from daraja_callbacks order by id desc "
              "limit 1") == [({"_unparsed": "not json"}, "invalid_callback")]
    assert _q(owner_engine, "select count(*) from payments") == [(0,)]
    statuses = {c["status"] for c in client.get("/api/company/mpesa/callbacks").json()}
    assert statuses == {"failed"}


def test_unknown_token_is_404(co, safaricom, owner_engine):
    for kind in ("confirmation", "validation"):
        r = _post(safaricom, "0" * 64, _confirmation(), kind)
        assert (r.status_code, r.json()) == (404, {"detail": "not_found"})
        assert _post(safaricom, "x" * 500, _confirmation(), kind).status_code == 404
    assert _q(owner_engine, "select count(*) from daraja_callbacks") == [(0,)]


def test_callbacks_bypass_csrf_but_settings_do_not(co, safaricom):
    assert "tenms_csrf" not in safaricom.cookies
    assert _post(safaricom, co["token"], _confirmation()).status_code == 200
    r = safaricom.put("/api/company/mpesa", json={"shortcode": "600999",
                                                  "environment": "sandbox"})
    assert (r.status_code, r.json()) == (403, {"detail": "csrf_failed"})


def test_other_company_token_cannot_post_into_this_company(
    client, co, safaricom, owner_engine
):
    with TestClient(app) as other_client:
        b = _setup_company(owner_engine, other_client, "Bravo", "a@bravo.co.ke")
        b_token = _configure(other_client)["confirmation_url"].split("/")[-2]
    assert b_token != co["token"]
    # same account number exists in both companies: B's token pays B's tenancy only
    assert _post(safaricom, b_token, _confirmation(trans_id="BRAVO1")).json() == ACK
    assert _q(owner_engine, "select company_id, tenancy_id from payments") == [
        (b["company"], b["tenancy"]["tenancy_id"])]
    assert _q(owner_engine, "select company_id from daraja_callbacks") == [(b["company"],)]
    assert client.get("/api/company/mpesa/callbacks").json() == []
    assert client.get("/api/payments").json() == []
