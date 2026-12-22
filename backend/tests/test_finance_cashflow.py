"""Cashflow statement and the opening cash balance (expenses and financial reports, task 4)."""

from datetime import date, datetime
from decimal import Decimal as D

import pytest
from sqlalchemy import text

from app import clock
from app.billing import service as billing
from app.db import AppSession, set_context
from tests.expense_helpers import make_expense
from tests.finance_helpers import (
    CLOCK,
    DEC,
    NOV,
    STAFF_HIDDEN,
    enrol,
    make_property,
    set_hr,
    staff_with,
)
from tests.finance_helpers import by_code as _by_code
from tests.hr_helpers import as_user
from tests.test_billing import _pdf_text

pytestmark = pytest.mark.usefixtures("finance_clock")
NO_OPENING = "Add an opening cash balance in Company settings to see opening and closing cash."
WHOLE_COMPANY = "Opening and closing cash are shown for the whole company only."


def _cf(admin, query=NOV):  # any logged-in client
    r = admin.get(f"/api/reports/cashflow?{query}")
    assert r.status_code == 200, r.text
    return r.json()


def _receive(world, tenancy_id, amount, method="mpesa", when=datetime(2026, 11, 6, 9, 0,
                                                                          tzinfo=clock.TZ)):
    with AppSession() as db:
        set_context(db, company_id=world["company"], user_id=None)
        p = billing.record_payment(db, tenancy_id=tenancy_id, amount=D(amount), paid_at=when,
                                   method=method, reference=f"{method}-{amount}-{when:%d%H%M}",
                                   actor_user_id=None)
        db.commit()
        return p.id


def _unmatched(owner_engine, world, amount, when="2026-11-07 10:00+03", status="unmatched"):
    with owner_engine.begin() as c:
        c.execute(text(
            "insert into payments (company_id, amount, paid_at, method, source, status) "
            "values (:c, :a, :w, 'mpesa', 'daraja', :s)"),
            {"c": world["company"], "a": amount, "w": when, "s": status})


def _set_opening(admin, balance="100000", on="2026-11-01"):
    body = admin.get("/api/company").json()
    body.update(opening_cash_balance=balance, opening_cash_date=on)
    r = admin.put("/api/company", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_received_matches_collections_report(admin, billed, world, owner_engine):
    _receive(world, billed["tenancy_id"], "10000", "mpesa")
    _receive(world, billed["tenancy_id"], "5000", "bank")
    _receive(world, billed["tenancy_id"], "3000", "cash")
    _receive(world, billed["tenancy_id"], "200", "other")
    _unmatched(owner_engine, world, "700")
    _unmatched(owner_engine, world, "999", status="reversed")
    out = _cf(admin)
    assert _by_code(out["money_in"]) == {"mpesa": "10000.00", "bank": "5000.00",
                                         "cash": "3000.00", "other": "200.00",
                                         "unallocated": "700.00"}
    assert [x["label"] for x in out["money_in"]][:2] == ["Received from tenants: M-Pesa",
                                                         "Received from tenants: bank"]
    assert out["money_in"][-1]["label"] == "Received, not yet allocated"
    methods = sum(D(out["money_in"][i]["amount"]) for i in range(4))
    coll = admin.get("/api/reports/collections?from=2026-11-01&to=2026-11-30").json()
    assert methods == sum(D(r["collected"]) for r in coll) == D(18200)
    assert D(out["in_total"]) == methods + D(700)  # the reversed 999 is nowhere
    # unmatched money belongs to no property
    one = _cf(admin, f"{NOV}&property_id={billed['property']}")
    assert "unallocated" not in _by_code(one["money_in"])
    assert D(one["in_total"]) == methods


def test_payment_reversed_after_the_period_leaves_it(admin, billed, world):
    kept = _receive(world, billed["tenancy_id"], "5000", "mpesa")
    gone = _receive(world, billed["tenancy_id"], "3000", "bank")
    assert _cf(admin)["in_total"] == "8000.00"
    CLOCK["today"] = date(2026, 12, 3)  # bounced, found out the next month
    r = admin.post(f"/api/payments/{gone}/reverse", json={"reason": "bounced"})
    assert r.status_code == 200, r.text
    nov = _cf(admin)
    assert _by_code(nov["money_in"]) == {"mpesa": "5000.00"}
    coll = admin.get("/api/reports/collections?from=2026-11-01&to=2026-11-30").json()
    assert D(nov["in_total"]) == sum(D(x["collected"]) for x in coll) == D(5000)
    assert kept != gone and _cf(admin, DEC)["money_in"] == []


def test_refund_only_under_its_own_property(admin, billed, world):
    p2, _ = make_property(admin, "Amani Court", ("1A",))
    _receive(world, billed["tenancy_id"], "43000")  # 41,000 billed: a 2,000 credit
    r = admin.post(f"/api/tenancies/{billed['tenancy_id']}/refund",
                   json={"amount": "2000", "reason": "Overpaid"})
    assert r.status_code == 201, r.text
    one = _cf(admin, f"{NOV}&property_id={billed['property']}")
    assert _by_code(one["money_out"]) == {"refunds": "2000.00"}
    assert _cf(admin, f"{NOV}&property_id={p2}")["money_out"] == []


def test_payment_date_is_the_nairobi_date(admin, billed, world):
    # 23:30 UTC on 30 Nov is 02:30 on 1 Dec in Nairobi
    _receive(world, billed["tenancy_id"], "4000",
             when=datetime.fromisoformat("2026-11-30T23:30:00+00:00"))
    assert _cf(admin)["money_in"] == []
    assert _by_code(_cf(admin, DEC)["money_in"]) == {"mpesa": "4000.00"}


def test_unpaid_expense_absent_until_paid_on_paid_date(admin, billed):
    e = make_expense(admin, category="repairs", amount="1500", expense_date="2026-10-28")
    assert _cf(admin)["money_out"] == []
    r = admin.post(f"/api/expenses/{e['id']}/pay",
                   json={"paid_on": "2026-11-03", "pay_method": "cash"})
    assert r.status_code == 200, r.text
    nov = _cf(admin)
    assert _by_code(nov["money_out"]) == {"exp_repairs": "1500.00"}
    assert nov["money_out"][0]["label"] == "Repairs"
    assert _cf(admin, "date_from=2026-10-01&date_to=2026-10-31")["money_out"] == []


def test_voided_paid_expense_is_not_money_out(admin, billed):
    e = make_expense(admin, category="repairs", amount="1500", status="paid",
                     paid_on="2026-11-03", pay_method="cash")
    assert admin.post(f"/api/expenses/{e['id']}/void", json={"reason": "dup"}).status_code == 200
    assert _cf(admin)["money_out"] == []


def test_statutory_remittance_is_money_out(admin, billed):
    make_expense(admin, category="statutory_remittance", amount="3000", status="paid",
                 paid_on="2026-11-04", pay_method="bank")
    out = _cf(admin)
    assert _by_code(out["money_out"]) == {"exp_statutory_remittance": "3000.00"}
    assert out["out_total"] == "3000.00" and out["net_movement"] == "-3000.00"


def _mark_paid(admin, owner_engine, run, when="2026-11-28 10:00+03"):
    r = admin.post(f"/api/payroll/runs/{run}/mark-paid", json={"method": "cash"})
    assert r.status_code == 200, r.text
    with owner_engine.begin() as c:  # the route stamps the real time; pin it to November
        c.execute(text("update payroll_lines set paid_at = :w where paid_at is not null"),
                  {"w": when})


def test_net_pay_counts_when_marked_paid(admin, approved, owner_engine):
    run = admin.get("/api/payroll/runs").json()[0]["id"]
    assert "net_pay" not in _by_code(_cf(admin)["money_out"])  # approved is not cash yet
    _mark_paid(admin, owner_engine, run)
    nets = sum(D(l["net"]) for l in admin.get(f"/api/payroll/runs/{run}").json()["lines"])
    out = _cf(admin)
    assert _by_code(out["money_out"]) == {"net_pay": f"{nets:.2f}"}
    assert out["money_out"][0]["label"] == "Net pay to staff"
    assert "net_pay" not in _by_code(_cf(admin, DEC)["money_out"])


def test_net_pay_skips_skipped_lines_and_follows_property(admin, billed, approved, owner_engine):
    run = admin.get("/api/payroll/runs").json()[0]["id"]
    _mark_paid(admin, owner_engine, run)
    lines = admin.get(f"/api/payroll/runs/{run}").json()["lines"]
    anne = next(l for l in lines if l["employee_id"] == approved["a"])
    bob = next(l for l in lines if l["employee_id"] == approved["b"])
    one = _cf(admin, f"{NOV}&property_id={billed['property']}")
    assert _by_code(one["money_out"]) == {"net_pay": f"{D(anne['net']):.2f}"}  # not head office
    with owner_engine.begin() as c:
        c.execute(text("update payroll_lines set skipped = true where id = :i"),
                  {"i": bob["id"]})
    assert _by_code(_cf(admin)["money_out"]) == {"net_pay": f"{D(anne['net']):.2f}"}


def test_property_staff_lines_need_payroll_view(admin, approved, billed, world, client,
                                                 owner_engine):
    run = admin.get("/api/payroll/runs").json()[0]["id"]
    _mark_paid(admin, owner_engine, run)
    assert admin.post(f"/api/hr/employees/{approved['a']}/loans", json={
        "kind": "advance", "principal": "10000", "instalment": "5000",
        "start_month": "2026-12-01"}).status_code == 201
    with owner_engine.begin() as c:
        c.execute(text("update employee_loans set created_at = '2026-11-12 09:00+03'"))
    one_q = f"{NOV}&property_id={billed['property']}"
    staff = as_user(client, "staff@acme.co.ke")  # default Staff role: reports.view, no payroll
    one = _cf(staff, one_q)
    codes = _by_code(one["money_out"])
    assert "net_pay" not in codes and "staff_loans" not in codes
    assert STAFF_HIDDEN in one["notes"]
    assert D(one["out_total"]) == sum((D(x["amount"]) for x in one["money_out"]), D(0))
    assert D(one["net_movement"]) == D(one["in_total"]) - D(one["out_total"])
    whole = _cf(staff)  # the whole company keeps them
    assert {"net_pay", "staff_loans"} <= set(_by_code(whole["money_out"]))
    assert STAFF_HIDDEN not in whole["notes"]
    payroll = staff_with(admin, client, world, ["reports.view", "payroll.view"])
    one = _cf(payroll, one_q)
    assert {"net_pay", "staff_loans"} <= set(_by_code(one["money_out"]))
    assert STAFF_HIDDEN not in one["notes"]


def test_refund_and_deposits_memo(admin, billed, world):
    _receive(world, billed["tenancy_id"], "43000")  # 41,000 billed: a 2,000 credit
    r = admin.post(f"/api/tenancies/{billed['tenancy_id']}/refund",
                   json={"amount": "2000", "reason": "Overpaid"})
    assert r.status_code == 201, r.text
    out = _cf(admin)
    assert _by_code(out["money_out"]) == {"refunds": "2000.00"}
    assert out["money_out"][0]["label"] == "Refunds to tenants"
    held = sum(D(x["deposit_held"]) for x in admin.get("/api/reports/deposits").json())
    assert held > 0 and out["deposits_held"] == f"{held:.2f}"
    one = _cf(admin, f"{NOV}&property_id={billed['property']}")
    assert one["deposits_held"] == out["deposits_held"]
    assert _cf(admin, DEC)["money_out"] == []


def test_imported_loans_are_not_money_out(admin, approved, world, owner_engine):
    emp = approved["a"]
    given = admin.post(f"/api/hr/employees/{emp}/loans", json={
        "kind": "advance", "principal": "10000", "instalment": "5000",
        "start_month": "2026-12-01"})
    assert given.status_code == 201, given.text
    with owner_engine.begin() as c:
        for notes, recovered in (("Opening balance (import)", 0), ("Old loan", 4000)):
            c.execute(text(
                "insert into employee_loans (company_id, employee_id, kind, principal, "
                "instalment, opening_recovered, start_month, notes) values (:c, :e, 'loan', "
                "7000, 1000, :r, '2026-01-01', :n)"),
                {"c": world["company"], "e": emp, "r": recovered, "n": notes})
        c.execute(text("update employee_loans set created_at = '2026-11-12 09:00+03'"))
    out = _cf(admin)
    assert _by_code(out["money_out"]) == {"staff_loans": "10000.00"}  # only the one given
    assert out["money_out"][0]["label"] == "Staff loans and advances given"


def test_hr_switched_off_keeps_past_net_pay(admin, approved, world, owner_engine):
    run = admin.get("/api/payroll/runs").json()[0]["id"]
    _mark_paid(admin, owner_engine, run)
    nets = sum(D(l["net"]) for l in admin.get(f"/api/payroll/runs/{run}").json()["lines"])
    set_hr(owner_engine, world["company"], False)  # cash that left is cash that left
    assert _by_code(_cf(admin)["money_out"]) == {"net_pay": f"{nets:.2f}"}


def test_opening_and_closing(admin, billed, world):
    _set_opening(admin)
    _receive(world, billed["tenancy_id"], "21000")
    make_expense(admin, category="repairs", amount="2000", status="paid",
                 paid_on="2026-11-04", pay_method="cash")
    CLOCK["today"] = date(2026, 12, 10)
    make_expense(admin, category="supplies", amount="500", status="paid",
                 paid_on="2026-12-04", pay_method="cash")
    nov = _cf(admin)
    assert nov["opening"] == "100000.00" and nov["closing"] == "119000.00"
    dec = _cf(admin, DEC)
    assert dec["opening"] == "119000.00"
    assert dec["net_movement"] == "-500.00" and dec["closing"] == "118500.00"
    assert D(dec["closing"]) == D(dec["opening"]) + D(dec["net_movement"])
    assert dec["notes"] == []
    # a month before the balance date has no opening
    assert _cf(admin, "date_from=2026-10-01&date_to=2026-10-31")["opening"] is None
    # one property: whole-company figures only
    one = _cf(admin, f"{DEC}&property_id={billed['property']}")
    assert one["opening"] is None and one["closing"] is None
    assert WHOLE_COMPANY in one["notes"]


def test_opening_dated_mid_period(admin, billed, world):
    _set_opening(admin, "50000", "2026-11-15")
    _receive(world, billed["tenancy_id"], "21000")
    out = _cf(admin)
    assert out["opening"] is None and out["closing"] is None
    assert out["notes"] == [("Opening cash balance starts on 15 Nov 2026; "
                            "this period begins before it.")]
    assert out["net_movement"] == "21000.00"  # the movement is still shown


def test_opening_date_movements_included(admin, billed, world):
    _set_opening(admin, "100000", "2026-11-06")
    _receive(world, billed["tenancy_id"], "21000")  # on the balance date itself
    make_expense(admin, category="repairs", amount="2000", status="paid",
                 paid_on="2026-11-04", pay_method="cash")  # before it: already in the balance
    assert _cf(admin, DEC)["opening"] == "121000.00"
    assert _cf(admin, "date_from=2026-11-06&date_to=2026-11-06")["opening"] == "100000.00"


def test_no_opening_balance_note(admin, billed):
    out = _cf(admin)
    assert out["opening"] is None and out["closing"] is None
    assert out["notes"] == [NO_OPENING]
    one = _cf(admin, f"{NOV}&property_id={billed['property']}")
    assert one["notes"] == [WHOLE_COMPANY, NO_OPENING]


def test_totals_are_the_sum_of_their_lines(admin, billed, world, owner_engine):
    _receive(world, billed["tenancy_id"], "10000", "mpesa")
    _receive(world, billed["tenancy_id"], "5000", "bank")
    _unmatched(owner_engine, world, "700")
    make_expense(admin, category="repairs", amount="1500", status="paid", paid_on="2026-11-04",
                 pay_method="cash")
    make_expense(admin, category="supplies", amount="500", status="paid", paid_on="2026-11-05",
                 pay_method="cash")
    out = _cf(admin)
    assert out["in_total"] == "15700.00" and out["out_total"] == "2000.00"
    assert D(out["in_total"]) == sum(D(x["amount"]) for x in out["money_in"])
    assert D(out["out_total"]) == sum(D(x["amount"]) for x in out["money_out"])
    assert all(D(x["amount"]) > 0 for x in out["money_out"])
    assert D(out["net_movement"]) == D(out["in_total"]) - D(out["out_total"])


def test_property_filter_adds_up(admin, billed, world):
    p2, (u2,) = make_property(admin, "Amani Court", ("1A",))
    t2 = enrol(admin, u2, full_name="Mary Achieng", email="mary@x.com", phone="0711000111",
                monthly_rent="8000", deposit_amount="8000")
    _receive(world, billed["tenancy_id"], "7000")
    _receive(world, t2["tenancy_id"], "3000", "bank")
    make_expense(admin, category="repairs", amount="1500", property_id=p2, status="paid",
                 paid_on="2026-11-04", pay_method="cash")
    make_expense(admin, category="utilities", amount="300", status="paid",
                 paid_on="2026-11-04", pay_method="cash")  # company level
    whole = _cf(admin)
    one = _cf(admin, f"{NOV}&property_id={billed['property']}")
    two = _cf(admin, f"{NOV}&property_id={p2}")
    assert _by_code(one["money_in"]) == {"mpesa": "7000.00"}
    assert _by_code(two["money_in"]) == {"bank": "3000.00"}
    assert _by_code(two["money_out"]) == {"exp_repairs": "1500.00"}
    assert one["money_out"] == []
    assert D(whole["in_total"]) == D(one["in_total"]) + D(two["in_total"])
    assert D(whole["out_total"]) - D(one["out_total"]) - D(two["out_total"]) == D(300)


def test_opening_cash_needs_both_fields(admin, world):
    body = admin.get("/api/company").json()
    for partial in ({"opening_cash_balance": "1000", "opening_cash_date": None},
                    {"opening_cash_balance": None, "opening_cash_date": "2026-11-01"}):
        r = admin.put("/api/company", json={**body, **partial})
        assert (r.status_code, r.json()) == (422, {"detail": "opening_cash_incomplete"})
    r = admin.put("/api/company", json={k: v for k, v in body.items()
                                        if k != "opening_cash_date"} | {
        "opening_cash_balance": "1000"})
    assert (r.status_code, r.json()["detail"]) == (422, "opening_cash_incomplete")
    r = admin.put("/api/company", json={**body, "opening_cash_balance": "-1",
                                        "opening_cash_date": "2026-11-01"})
    assert r.status_code == 200 and r.json()["opening_cash_balance"] == "-1.00"  # overdrawn
    out = _set_opening(admin, "1000", "2026-11-01")
    assert out["opening_cash_balance"] == "1000.00" and out["opening_cash_date"] == "2026-11-01"
    # omitted keeps the pair; explicit nulls clear it
    kept = {k: v for k, v in body.items() if not k.startswith("opening_cash")}
    assert admin.put("/api/company", json=kept).json()["opening_cash_balance"] == "1000.00"
    cleared = admin.put("/api/company", json={**body, "opening_cash_balance": None,
                                              "opening_cash_date": None}).json()
    assert cleared["opening_cash_balance"] is None and cleared["opening_cash_date"] is None


def test_opening_cash_is_audited(admin, world, owner_engine):
    _set_opening(admin, "5000.50", "2026-11-01")
    _set_opening(admin, "5000.50", "2026-11-01")  # unchanged: no second row
    with owner_engine.connect() as c:
        rows = c.execute(text("select data from audit_log where action = "
                              "'company.opening_cash_set' and company_id = :c"),
                         {"c": world["company"]}).scalars().all()
        other = c.execute(text("select count(*) from audit_log where action = "
                               "'company.settings.updated' and company_id = :c"),
                          {"c": world["company"]}).scalar()
    assert rows == [{"opening_cash_balance": "5000.50", "opening_cash_date": "2026-11-01"}]
    assert other == 0  # not part of the general settings audit


def test_staff_without_settings_company_cannot_set_it(admin, world, client):
    body = admin.get("/api/company").json()
    staff = as_user(client, "staff@acme.co.ke")
    r = staff.put("/api/company", json={**body, "opening_cash_balance": "1000",
                                        "opening_cash_date": "2026-11-01"})
    assert r.status_code == 403
    assert admin.get("/api/company").json()["opening_cash_balance"] is None


def test_empty_company_is_all_zero(admin, world, owner_engine):
    out = _cf(admin)
    assert out["money_in"] == [] and out["money_out"] == []
    assert (out["in_total"], out["out_total"], out["net_movement"], out["deposits_held"]
            ) == ("0.00", "0.00", "0.00", "0.00")


def test_default_period_is_current_nairobi_month(admin, billed, world):
    _receive(world, billed["tenancy_id"], "1000")
    out = admin.get("/api/reports/cashflow").json()
    assert out["date_from"] == "2026-11-01" and out["date_to"] == "2026-11-30"
    assert out["in_total"] == "1000.00"


def test_invalid_period(admin):
    for q in ("date_from=2026-12-01&date_to=2026-11-01", "date_from=2025-01-01&date_to=2026-02-04"):
        r = admin.get(f"/api/reports/cashflow?{q}")
        assert (r.status_code, r.json()) == (422, {"detail": "invalid_report_period"}), q
    assert admin.get(f"/api/reports/cashflow?{NOV}&property_id=999999").status_code == 404


def test_pdf_and_csv(admin, billed, world):
    _set_opening(admin)
    _receive(world, billed["tenancy_id"], "21000")
    make_expense(admin, category="repairs", amount="2000", status="paid",
                 paid_on="2026-11-04", pay_method="cash")
    r = admin.get(f"/api/reports/cashflow?{NOV}&format=pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert "cashflow-" in r.headers["content-disposition"]
    body = _pdf_text(r.content)
    assert "Cashflow statement" in body and "Net cash movement" in body
    assert "Tenant deposits held today" in body and "at period end" not in body
    assert "Total money in" in body and "21,000.00" in body and "19,000.00" in body
    r = admin.get(f"/api/reports/cashflow?{NOV}&format=csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = [line.split(",") for line in r.text.strip().splitlines()]
    assert rows[0] == ["section", "code", "label", "amount"]
    assert ["memo", "deposits_held", "Tenant deposits held today", "20000.00"] in rows
    assert ["in", "mpesa", "Received from tenants: M-Pesa", "21000.00"] in rows
    assert ["out", "exp_repairs", "Repairs", "2000.00"] in rows
    assert ["total", "net_movement", "Net cash movement", "19000.00"] in rows
    assert ["total", "closing", "Closing cash", "119000.00"] in rows


def test_pdf_brackets_negative_movement_and_cash(admin, billed, world):
    _set_opening(admin, "-1000", "2026-11-01")  # an overdrawn company
    make_expense(admin, category="repairs", amount="2000", status="paid",
                 paid_on="2026-11-04", pay_method="cash")
    out = _cf(admin)
    assert (out["net_movement"], out["opening"], out["closing"]) == (
        "-2000.00", "-1000.00", "-3000.00")
    body = _pdf_text(admin.get(f"/api/reports/cashflow?{NOV}&format=pdf").content)
    for shown in ("\\(2,000.00\\)", "\\(1,000.00\\)", "\\(3,000.00\\)"):
        assert shown in body
    assert "-2,000.00" not in body and "-1,000.00" not in body
    rows = admin.get(f"/api/reports/cashflow?{NOV}&format=csv").text.splitlines()
    assert "total,net_movement,Net cash movement,-2000.00" in rows


def test_needs_reports_view(admin, world, client):
    staff = as_user(client, "staff@acme.co.ke")
    assert staff.get("/api/reports/cashflow").status_code == 200
    r = admin.post("/api/roles", json={"name": "Nobody"})
    role_id = next(x["id"] for x in r.json()["roles"] if x["name"] == "Nobody")
    assert admin.put("/api/roles/permissions", json={"roles": [
        {"id": role_id, "permissions": ["tenants.view"]}]}).status_code == 200
    assert admin.put(f"/api/staff/{world['staff_m']}/role", json={"role_id": role_id}
                     ).status_code == 204
    staff = as_user(client, "staff@acme.co.ke")
    assert staff.get("/api/reports/cashflow").status_code == 403
