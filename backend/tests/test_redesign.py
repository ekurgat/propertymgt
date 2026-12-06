"""Dashboard months/trend, suspense suggested matches and global search."""

from datetime import date

import pytest

from app.payments.matching import fold, reason
from app.reports.service import collected_trend
from tests import test_payments as tp
from tests.test_payments import CLOCK, _pay


def _suspense(client, ref_acc, ref="QKX1", amount="1500.00", day="2026-10-07"):
    csv = (
        "Organization Name,Palasy Ltd\nOrganization Short Code,4131959\n"
        "Time Period,01-10-2026 to 31-10-2026\n\n"
        "Receipt No.,Completion Time,Initiation Time,Details,Transaction Status,Paid In,"
        "Withdrawn,Balance,Balance Confirmed,Reason Type,Other Party Info,Linked Transaction ID,"
        "A/C No.\n"
        f"{ref},{day} 18:01:45,{day} 18:01:45,Pay Bill from 254733000333 - PETER OTIENO "
        f"Acc. {ref_acc},Completed,\"{amount}\",,\"1.00\",true,Pay Bill Online,"
        f"254733000333 - PETER OTIENO,,{ref_acc}\n")
    imp = client.post("/api/statements", files={"file": ("s.csv", csv.encode(), "text/csv")})
    assert imp.status_code == 201, imp.text
    assert client.post(f"/api/statements/{imp.json()['id']}/commit").status_code == 200


# ------------------------------------------------------------------ dashboard

def test_dashboard_months_param(client, co):
    d = client.get("/api/dashboard").json()
    assert len(d["collections_by_month"]) == 6
    assert d["collections_by_month"][-1]["month"] == "2026-10-01"
    d12 = client.get("/api/dashboard?months=12").json()
    assert len(d12["collections_by_month"]) == 12
    assert d12["collections_by_month"][0]["month"] == "2025-11-01"
    assert len(client.get("/api/dashboard?months=6").json()["collections_by_month"]) == 6
    for bad in ("5", "0", "24", "abc"):
        assert client.get(f"/api/dashboard?months={bad}").status_code == 422


def test_collected_trend(client, co):
    s = co["steve"]["tenancy_id"]
    CLOCK["today"] = date(2026, 10, 15)
    assert client.get("/api/dashboard").json()["collected_trend"] == {
        "this_month_to_date": "0.00", "last_month_same_period": "0.00", "change_pct": None}
    assert _pay(client, s, "1000", paid_at="2026-09-10T10:00:00").status_code == 201
    assert _pay(client, s, "9999", paid_at="2026-09-20T10:00:00").status_code == 201  # after 15th
    assert _pay(client, s, "1500", paid_at="2026-10-15T23:00:00").status_code == 201
    assert _pay(client, s, "700", paid_at="2026-10-16T10:00:00").status_code == 201  # tomorrow
    assert client.get("/api/dashboard").json()["collected_trend"] == {
        "this_month_to_date": "1500.00", "last_month_same_period": "1000.00", "change_pct": 50}


def test_collected_trend_rounding_and_clamp(client, co):
    from app.db import AppSession, set_context
    s = co["steve"]["tenancy_id"]
    assert _pay(client, s, "300", paid_at="2026-02-28T10:00:00").status_code == 201
    assert _pay(client, s, "199", paid_at="2026-03-31T10:00:00").status_code == 201
    with AppSession() as db:
        set_context(db, company_id=co["company"], user_id=co["user"])
        # 31 Mar vs Feb clamped to 28 Feb: 199 vs 300 -> -33.67 -> -34
        assert collected_trend(db, date(2026, 3, 31))["change_pct"] == -34
        assert collected_trend(db, date(2026, 3, 31))["last_month_same_period"] == 300


# ----------------------------------------------------------- suggested matches

def test_fold_and_reason():
    assert fold("a-10 0.1") == "A1001" == fold("AlOO1")
    assert reason("00I5080106", "0015080106") == "Typed I for 1"
    assert reason("OOI5O8O1O6", "0015080106") == "Typed O for 0, I for 1"
    assert reason("0015080", "0015080106") == "Similar account number"


def test_suggested_match(client, co):
    s = co["steve"]["tenancy_id"]
    _suspense(client, "OO15O8O1O6", ref="QKX1")        # letters O for zeros
    _suspense(client, "HOUSE 12", ref="QKX2")           # no similar tenancy
    _suspense(client, "a 1001", ref="QKX3")             # raw equal to A1001 -> matched, not suspense
    pays = {p["reference"]: p for p in client.get("/api/payments").json()}
    sm = pays["QKX1"]["suggested_match"]
    assert pays["QKX1"]["status"] == "unmatched"
    assert sm == {"tenant_id": co["steve"]["tenant_id"], "tenant_name": "Stephen Kosgey",
                  "account_number": "0015080106", "unit_label": "508",
                  "invoice_id": co["steve"]["invoice_id"], "invoice_number": sm["invoice_number"],
                  "reason": "Typed O for 0"}
    assert sm["invoice_number"]
    assert pays["QKX2"]["suggested_match"] is None
    assert pays["QKX3"]["status"] == "matched" and pays["QKX3"]["suggested_match"] is None
    # matched payment rows never carry a suggestion
    assert _pay(client, s, "10", ref="M1").json()["suggested_match"] is None
    tab = client.get("/api/payments?status=unmatched").json()
    assert [p["reference"] for p in tab if p["suggested_match"]] == ["QKX1"]
    recent = client.get("/api/dashboard").json()["recent_payments"]
    assert any(p["reference"] == "QKX1" and p["suggested_match"] for p in recent)


def test_suggested_match_ambiguous_is_none(client, co, owner_engine):
    from sqlalchemy import text
    with owner_engine.begin() as c:  # make Jane's account fold-equal to Steve's
        c.execute(text("update tenancies set account_number = 'OO15080106' "
                       "where id = :t"), {"t": co["jane"]["tenancy_id"]})
    _suspense(client, "0O15080106", ref="QKA1")
    p = next(p for p in client.get("/api/payments").json() if p["reference"] == "QKA1")
    assert p["status"] == "unmatched" and p["suggested_match"] is None


# --------------------------------------------------------------------- search

def test_search(client, co):
    s = co["steve"]["tenancy_id"]
    _pay(client, s, "250", ref="SRCH100")
    _suspense(client, "HOUSE 12", ref="SRCH200")
    r = client.get("/api/search?q=%20kosgey ")
    assert r.status_code == 200
    res = r.json()["results"]
    assert res == [{"kind": "tenant", "id": co["steve"]["tenant_id"], "title": "Stephen Kosgey",
                    "subtitle": "0015080106 · 508 · Elim Springs",
                    "url": f"/tenants/{co['steve']['tenant_id']}"}]
    assert client.get("/api/search?q=k").json() == {"results": []}
    assert client.get("/api/search").json() == {"results": []}
    assert [x["title"] for x in client.get("/api/search?q=a1001").json()["results"]] == [
        "Jane Wanjiku"]
    assert [x["title"] for x in client.get("/api/search?q=508").json()["results"]] == [
        "Stephen Kosgey"]
    pay = client.get("/api/search?q=srch").json()["results"]
    assert [(x["kind"], x["title"], x["subtitle"], x["url"]) for x in pay] == [
        ("payment", "SRCH200", "Suspense · KSh 1,500.00", "/payments?q=SRCH200"),
        ("payment", "SRCH100", "Stephen Kosgey · KSh 250.00", "/payments?q=SRCH100")]
    props = client.get("/api/search?q=elim").json()["results"]
    assert [(x["kind"], x["title"], x["subtitle"]) for x in props] == [
        ("property", "Elim Springs", "3 units")]
    inv = client.get(f"/api/invoices/{co['steve']['invoice_id']}").json()
    got = client.get(f"/api/search?q={inv['number']}").json()["results"]
    assert got[0]["kind"] == "invoice" and got[0]["url"] == f"/invoices/{inv['id']}"
    assert got[0]["subtitle"] == "Stephen Kosgey · Oct 2026"


def test_search_wildcards_literal_and_limit(client, co):
    assert client.get("/api/search?q=%25%25").json() == {"results": []}
    assert client.get("/api/search?q=__").json() == {"results": []}
    for i in range(7):
        client.post("/api/properties", json={"name": f"Zed Court {i}"})
    res = client.get("/api/search?q=zed").json()["results"]
    assert len(res) == 5 and {x["kind"] for x in res} == {"property"}


def test_search_requires_staff(client):
    assert client.get("/api/search?q=abc").status_code in (401, 403)


@pytest.mark.parametrize("path", ["/api/dashboard?months=12"])
def test_dashboard_requires_login(client, path):
    assert client.get(path).status_code in (401, 403)


co = tp.co
fixed_today = tp.fixed_today
