"""End-to-end API smoke test against a running TenMS server (ENV=dev, console email).

    python scripts/smoke_e2e.py [http://localhost:8000]

Flow: signup -> platform admin approves -> settings -> property -> units -> enrol a tenant ->
meter readings -> billing run -> issue -> manual payment -> M-Pesa statement upload/commit ->
invite the tenant, accept -> portal overview, invoices and PDF. Money figures are asserted at
every step; one PASS/FAIL line is printed per step. Each run creates its own uniquely named
company, so it can be re-run. Platform admin credentials: see devapi.platform_admin(); they
and the generated passwords are never printed.
"""

import secrets
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from devapi import Api, ApiFailure, invitation_token, outbox_mark, platform_admin

D = Decimal


def prev_month_start(d: date) -> date:
    first = d.replace(day=1)
    return (first - timedelta(days=1)).replace(day=1)


class Smoke:
    def __init__(self, base: str) -> None:
        self.base = base
        self.failed = 0
        self.passed = 0

    def step(self, name: str, fn) -> None:
        try:
            detail = fn()
        except (AssertionError, ApiFailure, KeyError) as e:
            self.failed += 1
            print(f"FAIL  {name}: {e}")
            raise SystemExit(self.summary()) from None
        self.passed += 1
        print(f"PASS  {name}" + (f"  ({detail})" if detail else ""))

    def summary(self) -> int:
        print(f"\n{self.passed} passed, {self.failed} failed")
        return 1 if self.failed else 0


def eq(actual, expected, what: str) -> None:
    a = D(str(actual)) if not isinstance(actual, int) else actual
    e = D(str(expected)) if not isinstance(expected, int) else expected
    assert a == e, f"{what}: expected {e}, got {a}"


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
    tag = secrets.token_hex(3)
    today = datetime.now(ZoneInfo("Africa/Nairobi")).date()
    start = prev_month_start(today)  # a full month: no pro-rating
    company_name = f"Smoke Co {tag}"
    admin_email = f"smoke-{tag}@smoke.test"
    admin_pw = secrets.token_urlsafe(16)
    tenant_email = f"tenant-{tag}@smoke.test"
    tenant_pw = secrets.token_urlsafe(16)
    account = f"SMK{tag.upper()}"

    staff, platform, portal = Api(base), Api(base), Api(base)
    s = Smoke(base)
    st: dict = {}
    print(f"TenMS smoke against {base} - company '{company_name}'\n")

    def health():
        assert staff.get("/health")["status"] == "ok"

    def signup():
        me = staff.post("/signup", {"company_name": company_name, "full_name": "Smoke Admin",
                                    "email": admin_email, "phone": "0700000000",
                                    "password": admin_pw}, expect=201)
        st["company_id"] = me["active_company_id"]
        assert me["companies"][0]["status"] == "pending"
        return f"company {st['company_id']} pending"

    def approve():
        email, pw = platform_admin()
        me = platform.login(email, pw)
        assert me["user"]["is_platform_admin"], "not a platform admin"
        out = platform.post(f"/platform/companies/{st['company_id']}/approve")
        assert out["status"] == "active"
        staff.post("/auth/refresh")
        assert staff.get("/company")["status"] == "active"

    def settings():
        c = staff.get("/company")
        c.update(water_rate="150.00", paybill="400200", due_day=5,
                 move_in_charge_mode="prorated")
        for k in ("id", "status"):
            c.pop(k)
        out = staff.put("/company", c)
        eq(out["water_rate"], "150.00", "water rate")

    def property_units():
        p = staff.post("/properties", {"name": f"Smoke Court {tag}", "location": "Nairobi"},
                       expect=201)
        st["unit_a"] = staff.post(f"/properties/{p['id']}/units", {
            "label": "A1", "unit_type": "two_bedroom", "default_rent": "15000"}, expect=201)["id"]
        staff.post(f"/properties/{p['id']}/units", {
            "label": "A2", "unit_type": "bedsitter", "default_rent": "8000"}, expect=201)
        st["property_id"] = p["id"]
        units = staff.get(f"/properties/{p['id']}/units")
        assert len(units) == 2
        return "2 units"

    def enrol():
        out = staff.post("/tenants/enrol", {
            "full_name": "Wanjiru Kamau", "email": tenant_email, "phone": "0711000111",
            "unit_id": st["unit_a"], "start_date": start.isoformat(),
            "deposit_amount": "15000", "account_number": account,
            "charges": [{"category": "internet", "name": "Internet", "amount": "2000"}],
            "opening_reading": "100",
        }, expect=201)
        st.update(tenant_id=out["tenant_id"], tenancy_id=out["tenancy_id"])
        inv = staff.get(f"/invoices/{out['invoice_id']}")
        # deposit 15,000 + rent 15,000 + internet 2,000 (full month: start on the 1st)
        eq(inv["charges"], "32000.00", "move-in charges")
        eq(inv["balance_bf"], "0.00", "move-in B/F")
        eq(inv["total"], "32000.00", "move-in total")
        assert inv["status"] == "open" and inv["number"], "move-in invoice not issued"
        return f"move-in {inv['number']} KSh 32,000.00"

    def readings():
        on = today if today > start else start + timedelta(days=1)
        saved = staff.post("/readings/bulk", {"reading_date": on.isoformat(), "readings": [
            {"unit_id": st["unit_a"], "value": "112.5"}]})
        eq(saved[0]["value"], "112.50", "reading")
        grid = staff.get(f"/properties/{st['property_id']}/readings-grid?date={on.isoformat()}")
        row = next(r for r in grid if r["unit_id"] == st["unit_a"])
        if row.get("consumption") is not None:
            eq(row["consumption"], "12.50", "consumption")
        return "12.5 m3"

    def run():
        r = staff.post("/billing-runs", {}, expect=201)
        st["run_id"] = r["id"]
        assert r["status"] == "draft" and r["invoice_count"] == 1, r
        inv = r["invoices"][0]
        # rent 15,000 + water 12.5 m3 x 150 = 1,875 + internet 2,000
        eq(inv["charges"], "18875.00", "run charges")
        eq(inv["balance_bf"], "32000.00", "provisional B/F")
        eq(r["charges"], "18875.00", "run total")
        st["run_invoice"] = inv["id"]
        return f"period {r['period']}, 1 draft KSh 18,875.00"

    def issue():
        r = staff.post(f"/billing-runs/{st['run_id']}/issue")
        assert r["status"] == "issued", r["status"]
        inv = staff.get(f"/invoices/{st['run_invoice']}")
        assert inv["status"] == "open" and inv["number"]
        eq(inv["balance_bf"], "32000.00", "B/F")
        eq(inv["total"], "50875.00", "invoice total")
        eq(inv["balance_due"], "50875.00", "balance due")
        st["run_number"] = inv["number"]
        return f"{inv['number']} total KSh 50,875.00"

    def manual_payment():
        p = staff.post("/payments", {
            "tenancy_id": st["tenancy_id"], "amount": "30000", "method": "cash",
            "paid_at": f"{today.isoformat()}T09:30:00", "reference": f"CASH{tag.upper()}"},
            expect=201)
        assert p["status"] == "matched" and p["invoice_id"] == st["run_invoice"], p
        inv = staff.get(f"/invoices/{st['run_invoice']}")
        eq(inv["paid"], "30000.00", "paid")
        eq(inv["balance_due"], "20875.00", "balance due")
        return "KSh 30,000.00 -> balance KSh 20,875.00"

    def statement():
        ref = f"SM{tag.upper()}"
        csv = ("Receipt No.,Completion Time,Details,Transaction Status,Paid In,Withdrawn,"
               "Balance,A/C No.,Other Party Info\n"
               f"{ref}1,{today.isoformat()} 10:15:00,Pay Bill from 254711000111,Completed,"
               f"\"20,875.00\",,,{account.lower()},254711000111 - WANJIRU KAMAU\n"
               f"{ref}2,{today.isoformat()} 11:00:00,Pay Bill from 254722000222,Completed,"
               f"500.00,,,NOSUCH-{tag},254722000222 - JOHN DOE\n"
               f"{ref}3,{today.isoformat()} 12:00:00,Business charge,Completed,,30.00,,,\n")
        res = staff.request("POST", "/statements", files={
            "file": ("statement.csv", csv.encode(), "text/csv")}, expect=201).json()
        c = res["counts"]
        assert (c["total"], c["matched"], c["unmatched"]) == (2, 1, 1), c
        out = staff.post(f"/statements/{res['id']}/commit")
        assert out["status"] == "committed"
        inv = staff.get(f"/invoices/{st['run_invoice']}")
        eq(inv["paid"], "50875.00", "paid after statement")
        eq(inv["balance_due"], "0.00", "balance due after statement")
        suspense = staff.get(f"/payments?status=unmatched&q=NOSUCH-{tag}")
        assert len(suspense) == 1, "unmatched payment not in suspense"
        eq(suspense[0]["amount"], "500.00", "suspense amount")
        t = staff.get(f"/tenants/{st['tenant_id']}")
        eq(t["tenancies"][0]["balance"], "0.00", "tenancy balance")
        return "1 matched, 1 in suspense, balance KSh 0.00"

    def invite_accept():
        mark = outbox_mark()
        staff.post(f"/tenants/{st['tenant_id']}/invite", expect=201)
        token = invitation_token(tenant_email, mark)
        info = portal.get(f"/invitations/{token}")
        assert info["role"] == "tenant" and info["email"] == tenant_email
        me = portal.post(f"/invitations/{token}/accept",
                         {"full_name": "Wanjiru Kamau", "password": tenant_pw})
        assert me["active_company_id"] == st["company_id"]
        # and the password works for a fresh login
        fresh = Api(base)
        try:
            fresh.login(tenant_email, tenant_pw)
        finally:
            fresh.close()

    def portal_overview():
        o = portal.get("/portal/overview")
        eq(o["balance"], "0.00", "portal balance")
        assert o["tenancies"][0]["account_number"] == account
        assert o["company"]["paybill"] == "400200"
        assert len(o["recent_payments"]) == 2, len(o["recent_payments"])
        return "balance KSh 0.00, 2 payments"

    def portal_invoices():
        inv = portal.get("/portal/invoices")
        eq(inv["total_invoiced"], "50875.00", "total invoiced (new charges only)")
        eq(inv["total_paid"], "50875.00", "total paid")
        eq(inv["outstanding"], "0.00", "outstanding")
        assert len(inv["invoices"]) == 2, len(inv["invoices"])
        d = portal.get(f"/portal/invoices/{st['run_invoice']}")
        eq(d["total"], "50875.00", "portal invoice total")
        return "2 invoices, KSh 50,875.00 invoiced and paid"

    def portal_pdf():
        res = portal.request("GET", f"/portal/invoices/{st['run_invoice']}/pdf")
        assert res.headers["content-type"].startswith("application/pdf")
        assert res.content.startswith(b"%PDF"), "not a PDF"
        return f"{len(res.content) // 1024} KB"

    def isolation():
        # the tenant session cannot use staff endpoints
        res = portal.request("GET", "/tenants", expect=(401, 403))
        assert res.status_code in (401, 403)

    try:
        for name, fn in [
            ("health", health), ("signup", signup), ("platform approve", approve),
            ("company settings", settings), ("property + units", property_units),
            ("enrol tenant (move-in invoice)", enrol), ("meter readings", readings),
            ("billing run (draft)", run), ("issue run", issue),
            ("manual payment", manual_payment), ("statement upload + commit", statement),
            ("invite tenant + accept", invite_accept), ("portal overview", portal_overview),
            ("portal invoices", portal_invoices), ("portal invoice PDF", portal_pdf),
            ("portal cannot reach staff API", isolation),
        ]:
            s.step(name, fn)
    finally:
        for c in (staff, platform, portal):
            c.close()
    return s.summary()


if __name__ == "__main__":
    sys.exit(main())
