"""Payroll runs: monthly and supplementary runs, draft editing, approve, reopen."""

from decimal import ROUND_HALF_UP
from decimal import Decimal as D

import pytest
from sqlalchemy import text

from app.payroll.calc import Item, PayInput, compute
from tests.factories import login
from tests.hr_helpers import as_user, employee_body, hr_world
from tests.test_payroll_calc import seed_rules


@pytest.fixture
def world(owner_engine):
    return hr_world(owner_engine)


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


def _emp(c, amount="30000", start="2026-01-01", basis="gross", **kw):
    r = c.post("/api/hr/employees", json=employee_body(start_date=start, **kw))
    assert r.status_code == 201, r.text
    eid = r.json()["id"]
    if amount is not None:
        r = c.post(f"/api/hr/employees/{eid}/pay",
                   json={"effective_from": "2026-01-01", "pay_basis": basis, "amount": amount})
        assert r.status_code == 201, r.text
    return eid


def _run(c, year=2026, month=11, kind="regular"):
    return c.post("/api/payroll/runs", json={"year": year, "month": month, "kind": kind})


def _line(detail, emp):
    return next(l for l in detail["lines"] if l["employee_id"] == emp)


def _item(line, code):
    return next(i for i in line["items"] if i["code"] == code)


def _whole(v) -> D:
    """Net pay as paid: rounded half-up to a whole shilling."""
    return D(v).quantize(D(1), rounding=ROUND_HALF_UP)


def _audit(owner_engine, action):
    with owner_engine.connect() as c:
        return c.execute(text("select count(*) from audit_log where action = :a"),
                         {"a": action}).scalar()


def _add_rate(owner_engine, effective_from, bands=None, shif="0.0275"):
    """A copy of the seed rule set from `effective_from` (optionally other bands / SHIF rate)."""
    with owner_engine.begin() as c:
        return c.execute(text(
            "insert into statutory_rates (effective_from, paye_bands, personal_relief, "
            "disability_exemption, nssf_rate, nssf_lel, nssf_uel, shif_rate, shif_min, "
            "levy_employee_rate, levy_employer_rate, pension_cap, insurance_relief_rate, "
            "insurance_relief_cap) select :e, coalesce(cast(:b as jsonb), paye_bands), "
            "personal_relief, disability_exemption, nssf_rate, nssf_lel, nssf_uel, :s, shif_min, "
            "levy_employee_rate, levy_employer_rate, pension_cap, insurance_relief_rate, "
            "insurance_relief_cap from statutory_rates where effective_from = '2026-02-01' "
            "returning id"), {"e": effective_from, "b": bands, "s": shif}).scalar_one()


@pytest.fixture
def three(admin):
    """A full-month 30k employee, a joiner on 2026-11-16, and an October leaver."""
    full = _emp(admin, full_name="Full Month")
    joiner = _emp(admin, amount="60000", start="2026-11-16", full_name="New Joiner")
    leaver = _emp(admin, full_name="Old Leaver")
    r = admin.post(f"/api/hr/employees/{leaver}/exit", json={"end_date": "2026-10-31"})
    assert r.status_code == 200, r.text
    return {"full": full, "joiner": joiner, "leaver": leaver}


# --- Review Focus 1: who is on the run and for how many days --------------------------------


def test_regular_run_lines_and_proration(admin, three, owner_engine):
    r = _run(admin)
    assert r.status_code == 201, r.text
    run = r.json()
    assert (run["kind"], run["sequence"], run["status"]) == ("regular", 1, "draft")
    assert run["statutory_rate_id"] is not None
    d = admin.get(f"/api/payroll/runs/{run['id']}").json()
    emps = {l["employee_id"] for l in d["lines"]}
    assert emps == {three["full"], three["joiner"]}  # the October leaver is absent
    j = _line(d, three["joiner"])
    assert (j["days_worked"], j["days_in_month"]) == (15, 30)
    assert j["basic"] == "30000.00" and _item(j, "BASIC")["source"] == "basic"
    f = _line(d, three["full"])
    assert (f["days_worked"], f["days_in_month"]) == (30, 30)
    assert f["snapshot"]["full_name"] == "Full Month" and f["snapshot"]["pay_method"] == "cash"
    assert _audit(owner_engine, "payroll.run.created") == 1


def test_30k_line_matches_calculator(admin, three):
    run = _run(admin).json()
    f = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), three["full"])
    assert (f["gross"], f["nssf"], f["shif"], f["levy"]) == ("30000.25", "1800.00", "825.00", "450.00")
    assert (f["taxable"], f["paye"], f["total_deductions"], f["net"]) == (
        "26925.00", "731.25", "3806.25", "26194.00")  # net rounded: +0.25
    assert _item(f, "NSSF_ER")["amount"] == "1800.00" and _item(f, "LEVY_ER")["kind"] == "employer"
    assert _item(f, "PAYE")["kind"] == "statutory"
    assert f["low_net_warning"] is False and f["warnings"] == []


def test_employee_without_pay_row_is_flagged(admin):
    e = _emp(admin, amount=None)
    run = _run(admin).json()
    line = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), e)
    assert line["basic"] == "0.00" and line["warnings"] == ["no_pay_set"]
    assert line["paye"] == "0.00" and line["taxable"] == "0.00"  # never a negative taxable


def test_net_basis_grosses_up_to_agreed_net(admin):
    e = _emp(admin, amount="26193.75", basis="net")
    run = _run(admin).json()
    line = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), e)
    assert line["basic"] == "30000.00" and line["net"] == "26194.00"  # rounded


def test_second_regular_run_is_refused(admin, three):
    assert _run(admin).status_code == 201
    r = _run(admin)
    assert r.status_code == 409 and r.json()["detail"] == "run_exists"


# --- draft editing ---------------------------------------------------------------------------


def test_loan_due_appears_as_deduction(admin, three):
    r = admin.post(f"/api/hr/employees/{three['full']}/loans",
                   json={"kind": "loan", "principal": "5000", "instalment": "2000",
                         "start_month": "2026-11-01"})
    assert r.status_code == 201, r.text
    run = _run(admin).json()
    f = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), three["full"])
    loan = _item(f, "LOAN")
    assert (loan["kind"], loan["source"], loan["amount"]) == ("deduction", "loan", "2000.00")
    assert f["net"] == "24194.00" and f["paye"] == "731.25"


def test_manual_allowance_recomputes_paye_and_delete(admin, three, owner_engine):
    run = _run(admin).json()
    f = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), three["full"])
    r = admin.post(f"/api/payroll/lines/{f['id']}/items",
                   json={"kind": "earning", "name": "Overtime", "amount": "10000"})
    assert r.status_code == 201, r.text
    line = r.json()
    expected = compute(PayInput(D(40000), (), False, False), seed_rules())
    assert D(line["gross"]) - D(_item(line, "ROUNDING")["amount"]) == D(40000)
    assert line["paye"] == f"{expected.paye:.2f}"
    assert D(line["net"]) == _whole(expected.net)
    manual = _item(line, "MANUAL")
    assert manual["source"] == "manual"
    r = admin.delete(f"/api/payroll/line-items/{_item(line, 'PAYE')['id']}")
    assert r.status_code == 409 and r.json()["detail"] == "item_not_manual"
    r = admin.delete(f"/api/payroll/line-items/{manual['id']}")
    assert r.status_code == 200 and r.json()["paye"] == "731.25"
    assert _audit(owner_engine, "payroll.item.added") == 1
    assert _audit(owner_engine, "payroll.item.deleted") == 1


def test_skip_removes_from_totals(admin, three, owner_engine):
    run = _run(admin).json()
    d = admin.get(f"/api/payroll/runs/{run['id']}").json()
    assert d["totals"]["headcount"] == 2 and d["totals"]["gross"] == "60000.50"  # 2 x 0.25 rounding
    j = _line(d, three["joiner"])
    r = admin.patch(f"/api/payroll/lines/{j['id']}", json={"skipped": True})
    assert r.status_code == 200 and r.json()["skipped"] is True
    t = admin.get(f"/api/payroll/runs/{run['id']}").json()["totals"]
    assert t["headcount"] == 1 and t["gross"] == "30000.25" and t["paye"] == "731.25"
    assert t["net"] == "26194.00" and t["employer_nssf"] == "1800.00"
    assert _audit(owner_engine, "payroll.line.skipped") == 1


def test_loan_override_capped_at_balance(admin, three):
    r = admin.post(f"/api/hr/employees/{three['full']}/loans",
                   json={"kind": "loan", "principal": "5000", "instalment": "2000",
                         "start_month": "2026-11-01"})
    run = _run(admin).json()
    f = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), three["full"])
    loan = _item(f, "LOAN")
    r = admin.patch(f"/api/payroll/line-items/{loan['id']}", json={"amount": "6000"})
    assert r.status_code == 422 and r.json()["detail"] == "amount_exceeds_balance"
    r = admin.patch(f"/api/payroll/line-items/{loan['id']}", json={"amount": "5000"})
    assert r.status_code == 200 and _item(r.json(), "LOAN")["amount"] == "5000.00"
    # refresh keeps the override and the skip flag
    r = admin.post(f"/api/payroll/runs/{run['id']}/refresh")
    assert r.status_code == 200, r.text
    f = _line(r.json(), three["full"])
    assert _item(f, "LOAN")["amount"] == "5000.00"
    r = admin.patch(f"/api/payroll/line-items/{_item(f, 'BASIC')['id']}", json={"amount": "1"})
    assert r.status_code == 409 and r.json()["detail"] == "item_not_editable"


def test_refresh_picks_up_new_employee_and_keeps_manual(admin, three, owner_engine):
    run = _run(admin).json()
    f = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), three["full"])
    admin.post(f"/api/payroll/lines/{f['id']}/items",
               json={"kind": "earning", "name": "Bonus", "amount": "1000"})
    late = _emp(admin, full_name="Late Add")
    r = admin.post(f"/api/payroll/runs/{run['id']}/refresh")
    assert r.status_code == 200
    d = r.json()
    assert late in {l["employee_id"] for l in d["lines"]}
    f = _line(d, three["full"])
    assert D(f["gross"]) - D(_item(f, "ROUNDING")["amount"]) == D(31000)
    assert _audit(owner_engine, "payroll.run.refreshed") == 1


# --- Review Focus 2: approve, locking, net-negative guard ------------------------------------


def test_approve_settles_loans_and_locks(admin, three, owner_engine):
    a = admin.post(f"/api/hr/employees/{three['full']}/loans",
                   json={"kind": "advance", "principal": "3000", "start_month": "2026-11-01"}).json()
    b = admin.post(f"/api/hr/employees/{three['full']}/loans",
                   json={"kind": "loan", "principal": "10000", "instalment": "4000",
                         "start_month": "2026-11-01"}).json()
    run = _run(admin).json()
    d = admin.get(f"/api/payroll/runs/{run['id']}").json()
    f = _line(d, three["full"])
    r = admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "approved" and out["approved_at"]
    t = out["totals"]
    assert t["headcount"] == 2 and t["other_deductions"] == "7000.00"
    assert set(t) == {"headcount", "gross", "nssf", "shif", "levy", "paye", "other_deductions",
                      "net", "employer_nssf", "employer_levy"}
    loans = {l["id"]: l for l in admin.get(f"/api/hr/employees/{three['full']}/loans").json()}
    assert loans[a["id"]]["status"] == "cleared" and loans[a["id"]]["balance"] == "0.00"
    assert loans[b["id"]]["status"] == "active" and loans[b["id"]]["balance"] == "6000.00"
    assert _audit(owner_engine, "payroll.run.approved") == 1

    rid = run["id"]
    for method, path, body in [
        ("POST", f"/api/payroll/runs/{rid}/refresh", None),
        ("POST", f"/api/payroll/runs/{rid}/approve", None),
        ("PATCH", f"/api/payroll/lines/{f['id']}", {"skipped": True}),
        ("POST", f"/api/payroll/lines/{f['id']}/items",
         {"kind": "earning", "name": "x", "amount": "1"}),
        ("PATCH", f"/api/payroll/line-items/{_item(f, 'LOAN')['id']}", {"amount": "1"}),
        ("DELETE", f"/api/payroll/line-items/{_item(f, 'LOAN')['id']}", None),
    ]:
        r = admin.request(method, path, json=body)
        assert (r.status_code, r.json()["detail"]) == (409, "run_locked"), (method, path, r.text)


def test_net_negative_blocks_approve(admin, three):
    run = _run(admin).json()
    f = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), three["full"])
    r = admin.post(f"/api/payroll/lines/{f['id']}/items",
                   json={"kind": "deduction", "name": "Damages", "amount": "40000"})
    assert r.status_code == 201 and D(r.json()["net"]) < 0
    assert r.json()["low_net_warning"] is True
    r = admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert r.status_code == 409
    assert r.json()["detail"] == "net_negative" and r.json()["employee_id"] == three["full"]


def test_written_off_loan_blocks_approve_until_refresh(admin, three):
    loan = admin.post(f"/api/hr/employees/{three['full']}/loans",
                      json={"kind": "loan", "principal": "5000", "instalment": "2000",
                            "start_month": "2026-11-01"}).json()
    run = _run(admin).json()
    assert admin.post(f"/api/hr/loans/{loan['id']}/write-off").status_code == 200
    r = admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert r.status_code == 409 and r.json()["detail"] == "loan_not_active"
    assert r.json()["employee_id"] == three["full"]
    d = admin.post(f"/api/payroll/runs/{run['id']}/refresh").json()
    assert not [i for i in _line(d, three["full"])["items"] if i["source"] == "loan"]
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200


def test_permissions(admin, three, world):
    run = _run(admin).json()
    staff = as_user(admin, "staff@acme.co.ke")
    assert staff.get("/api/payroll/runs").status_code == 403
    r = admin.post("/api/roles", json={"name": "Payroll clerk"})
    role_id = next(x["id"] for x in r.json()["roles"] if x["name"] == "Payroll clerk")
    r = admin.put("/api/roles/permissions", json={"roles": [
        {"id": role_id, "permissions": ["payroll.view", "payroll.run"]}]})
    assert r.status_code == 200, r.text
    assert admin.put(f"/api/staff/{world['staff_m']}/role",
                     json={"role_id": role_id}).status_code == 204
    assert staff.get(f"/api/payroll/runs/{run['id']}").status_code == 200
    assert staff.post(f"/api/payroll/runs/{run['id']}/refresh").status_code == 200
    assert staff.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 403


# --- Review Focus 5: supplementary runs ------------------------------------------------------


def test_supplementary_run(admin, three):
    r = _run(admin, kind="supplementary")
    assert r.status_code == 409 and r.json()["detail"] == "regular_not_approved"
    reg = _run(admin).json()
    r = _run(admin, kind="supplementary")
    assert r.status_code == 409 and r.json()["detail"] == "regular_not_approved"
    assert admin.post(f"/api/payroll/runs/{reg['id']}/approve").status_code == 200

    r = _run(admin, kind="supplementary")
    assert r.status_code == 201, r.text
    sup = r.json()
    assert (sup["sequence"], sup["kind"]) == (2, "supplementary")
    assert sup["statutory_rate_id"] == reg["statutory_rate_id"]
    assert admin.get(f"/api/payroll/runs/{sup['id']}").json()["lines"] == []

    r = admin.post(f"/api/payroll/runs/{sup['id']}/lines", json={"employee_id": three["full"]})
    assert r.status_code == 201, r.text
    line = r.json()
    r = admin.post(f"/api/payroll/runs/{sup['id']}/lines", json={"employee_id": three["full"]})
    assert r.status_code == 409 and r.json()["detail"] == "line_exists"
    r = admin.post(f"/api/payroll/runs/{reg['id']}/lines", json={"employee_id": three["full"]})
    assert r.status_code == 409  # regular run is approved (locked)

    r = admin.post(f"/api/payroll/lines/{line['id']}/items",
                   json={"kind": "earning", "name": "Bonus", "amount": "10000"})
    assert r.status_code == 201, r.text
    b = r.json()
    rules = seed_rules()
    combined = compute(PayInput(D(30000), (Item("earning", "MANUAL", "Bonus", D(10000)),),
                                False, False), rules)
    single = compute(PayInput(D(30000), (), False, False), rules)
    assert D(b["gross"]) - D(_item(b, "ROUNDING")["amount"]) == D(10000)
    assert D(b["paye"]) == combined.paye - single.paye
    assert D(b["nssf"]) == combined.nssf - single.nssf
    assert D(b["shif"]) == combined.shif - single.shif
    assert D(b["levy"]) == combined.levy - single.levy
    assert D(b["net"]) == _whole(D(10000) - (combined.paye - single.paye) - (
        combined.nssf - single.nssf) - (combined.shif - single.shif) - (combined.levy - single.levy))

    assert admin.post(f"/api/payroll/runs/{sup['id']}/approve").status_code == 200
    # a later supplementary run blocks reopening the regular run
    r = admin.post(f"/api/payroll/runs/{reg['id']}/reopen")
    assert r.status_code == 409 and r.json()["detail"] == "later_run_exists"
    third = _run(admin, kind="supplementary").json()
    assert third["sequence"] == 3
    listed = admin.get("/api/payroll/runs").json()
    assert [x["sequence"] for x in listed if x["month"] == 11] == [3, 2, 1]


# --- Review Focus 3: approved figures never change -------------------------------------------


def test_new_rate_row_leaves_approved_run_unchanged(admin, three, owner_engine):
    run = _run(admin).json()
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200
    before = admin.get(f"/api/payroll/runs/{run['id']}").json()
    _add_rate(owner_engine, "2026-11-01", bands='[{"upto": null, "rate": "0.5"}]', shif="0.05")
    after = admin.get(f"/api/payroll/runs/{run['id']}").json()
    assert after == before
    assert after["statutory_rate_id"] == run["statutory_rate_id"]


def test_draft_with_changed_rates_must_be_refreshed(admin, three, owner_engine):
    rate = _add_rate(owner_engine, "2026-11-01")  # the test's own row: clean_db keeps the seed
    run = _run(admin).json()
    assert run["statutory_rate_id"] == rate
    with owner_engine.begin() as c:
        c.execute(text("update statutory_rates set shif_rate = 0.03 where id = :i"), {"i": rate})
    r = admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert r.status_code == 409 and r.json()["detail"] == "run_stale"
    admin.post(f"/api/payroll/runs/{run['id']}/refresh")
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200


# --- reopen ----------------------------------------------------------------------------------


def test_reopen(admin, three, owner_engine):
    adv = admin.post(f"/api/hr/employees/{three['full']}/loans",
                     json={"kind": "advance", "principal": "3000", "start_month": "2026-11-01"}).json()
    run = _run(admin).json()
    r = admin.post(f"/api/payroll/runs/{run['id']}/reopen")
    assert r.status_code == 409 and r.json()["detail"] == "run_not_approved"
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200
    r = admin.post(f"/api/payroll/runs/{run['id']}/reopen")
    assert r.status_code == 200 and r.json()["status"] == "draft"
    assert r.json()["approved_at"] is None
    loans = admin.get(f"/api/hr/employees/{three['full']}/loans").json()
    assert loans[0]["id"] == adv["id"] and loans[0]["status"] == "active"
    assert loans[0]["balance"] == "3000.00"
    assert _audit(owner_engine, "payroll.run.reopened") == 1

    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200
    with owner_engine.begin() as c:
        c.execute(text("update payroll_lines set paid_at = now() where run_id = :r and "
                       "employee_id = :e"), {"r": run["id"], "e": three["full"]})
    r = admin.post(f"/api/payroll/runs/{run['id']}/reopen")
    assert r.status_code == 409 and r.json()["detail"] == "run_has_payments"


def test_unknown_run_is_404(admin):
    assert admin.get("/api/payroll/runs/999999").status_code == 404
    assert admin.post("/api/payroll/runs/999999/approve").status_code == 404


def test_supplementary_refused_while_a_run_is_draft(admin, three):
    reg = _run(admin).json()
    assert admin.post(f"/api/payroll/runs/{reg['id']}/approve").status_code == 200
    assert _run(admin, kind="supplementary").status_code == 201
    r = _run(admin, kind="supplementary")
    assert r.status_code == 409 and r.json()["detail"] == "draft_run_exists"


def test_prior_ignores_later_runs(admin, three, owner_engine, world):
    reg = _run(admin).json()
    assert admin.post(f"/api/payroll/runs/{reg['id']}/approve").status_code == 200
    sup = _run(admin, kind="supplementary").json()
    line = admin.post(f"/api/payroll/runs/{sup['id']}/lines",
                      json={"employee_id": three["full"]}).json()
    admin.post(f"/api/payroll/lines/{line['id']}/items",
               json={"kind": "earning", "name": "Bonus", "amount": "10000"})
    # a hypothetical approved run with a higher sequence, holding a big bonus and its PAYE
    with owner_engine.begin() as c:
        later = c.execute(text(
            "insert into payroll_runs (company_id, year, month, kind, sequence, status, "
            "statutory_rate_id) values (:c, 2026, 11, 'supplementary', 3, 'approved', :s) "
            "returning id"), {"c": world["company"], "s": reg["statutory_rate_id"]}).scalar_one()
        ln = c.execute(text("insert into payroll_lines (company_id, run_id, employee_id) "
                            "values (:c, :r, :e) returning id"),
                       {"c": world["company"], "r": later, "e": three["full"]}).scalar_one()
        for kind, code, amount, src in (("earning", "MANUAL", 100000, "manual"),
                                        ("statutory", "PAYE", 30000, "statutory")):
            c.execute(text("insert into payroll_line_items (company_id, line_id, kind, code, "
                           "name, amount, taxable, source) values (:c, :l, :k, :code, 'x', :a, "
                           "true, :s)"), {"c": world["company"], "l": ln, "k": kind,
                                          "code": code, "a": amount, "s": src})
    d = admin.post(f"/api/payroll/runs/{sup['id']}/refresh").json()
    rules = seed_rules()
    combined = compute(PayInput(D(30000), (Item("earning", "MANUAL", "Bonus", D(10000)),),
                                False, False), rules)
    single = compute(PayInput(D(30000), (), False, False), rules)
    assert D(_line(d, three["full"])["paye"]) == combined.paye - single.paye


# --- final review fixes: I-1 rates changed, I-5 rounding, I-6 certificate expiry, M-7 ---------


def test_newer_rate_row_blocks_approve_until_refresh(admin, three, owner_engine):
    run = _run(admin).json()
    newer = _add_rate(owner_engine, "2026-11-01")  # e.g. a corrected rate set for the month
    assert newer != run["statutory_rate_id"]
    r = admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert r.status_code == 409, r.text
    assert (r.json()["detail"], r.json()["reason"]) == ("run_stale", "rates_changed")
    d = admin.post(f"/api/payroll/runs/{run['id']}/refresh").json()
    assert d["statutory_rate_id"] == newer
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200


def test_supplementary_approve_keeps_regular_rates(admin, three, owner_engine):
    reg = _run(admin).json()
    assert admin.post(f"/api/payroll/runs/{reg['id']}/approve").status_code == 200
    sup = _run(admin, kind="supplementary").json()
    admin.post(f"/api/payroll/runs/{sup['id']}/lines", json={"employee_id": three["full"]})
    _add_rate(owner_engine, "2026-11-01")
    assert admin.post(f"/api/payroll/runs/{sup['id']}/approve").status_code == 200


def test_net_pay_rounded_up_with_a_rounding_earning(admin, three):
    run = _run(admin).json()
    f = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), three["full"])
    rounding = _item(f, "ROUNDING")
    assert (rounding["kind"], rounding["source"], rounding["name"], rounding["amount"]) == (
        "earning", "rounding", "Rounding", "0.25")
    assert rounding["taxable"] is False
    # statutory figures are those of the unrounded 30k payslip
    assert (f["paye"], f["nssf"], f["shif"], f["levy"], f["taxable"]) == (
        "731.25", "1800.00", "825.00", "450.00", "26925.00")
    assert (f["gross"], f["total_deductions"], f["net"]) == ("30000.25", "3806.25", "26194.00")


def test_net_pay_rounded_down_with_a_rounding_deduction(admin, three):
    run = _run(admin).json()
    f = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), three["full"])
    r = admin.post(f"/api/payroll/lines/{f['id']}/items",
                   json={"kind": "deduction", "name": "Canteen", "amount": "0.30"})
    assert r.status_code == 201, r.text
    line = r.json()
    rounds = [i for i in line["items"] if i["code"] == "ROUNDING"]
    assert len(rounds) == 1  # replaced, never stacked
    assert (rounds[0]["kind"], rounds[0]["amount"]) == ("deduction", "0.45")
    assert rounds[0]["reduces_taxable"] is False
    assert (line["gross"], line["net"], line["paye"]) == ("30000.00", "26193.00", "731.25")
    r = admin.patch(f"/api/payroll/line-items/{rounds[0]['id']}", json={"amount": "1"})
    assert r.status_code == 409 and r.json()["detail"] == "item_not_editable"
    r = admin.delete(f"/api/payroll/line-items/{rounds[0]['id']}")
    assert r.status_code == 409 and r.json()["detail"] == "item_not_manual"
    # approve still matches (the stored rounding item is part of the stored figures)
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200


def test_whole_net_needs_no_rounding_item(admin):
    e = _emp(admin, amount="26194", basis="net")
    run = _run(admin).json()
    line = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), e)
    assert line["net"] == "26194.00"
    assert not [i for i in line["items"] if i["code"] == "ROUNDING"]


def test_run_totals_and_payment_list_are_whole_shillings(admin, three):
    run = _run(admin).json()
    d = admin.get(f"/api/payroll/runs/{run['id']}").json()
    assert all(D(l["net"]) == D(l["net"]).to_integral_value() for l in d["lines"])
    assert d["totals"]["net"] == "52388.00"
    assert D(d["totals"]["gross"]) - D(d["totals"]["nssf"]) - D(d["totals"]["shif"]) - D(
        d["totals"]["levy"]) - D(d["totals"]["paye"]) - D(d["totals"]["other_deductions"]) == D(
        d["totals"]["net"])


def test_supplementary_net_is_rounded_and_prior_rounding_ignored(admin, three):
    reg = _run(admin).json()
    assert admin.post(f"/api/payroll/runs/{reg['id']}/approve").status_code == 200
    sup = _run(admin, kind="supplementary").json()
    line = admin.post(f"/api/payroll/runs/{sup['id']}/lines",
                      json={"employee_id": three["full"]}).json()
    b = admin.post(f"/api/payroll/lines/{line['id']}/items",
                   json={"kind": "earning", "name": "Bonus", "amount": "10000"}).json()
    rules = seed_rules()
    combined = compute(PayInput(D(30000), (Item("earning", "MANUAL", "Bonus", D(10000)),),
                                False, False), rules)
    single = compute(PayInput(D(30000), (), False, False), rules)
    assert D(b["paye"]) == combined.paye - single.paye
    unrounded = D(10000) - (combined.paye - single.paye) - (combined.nssf - single.nssf) - (
        combined.shif - single.shif) - (combined.levy - single.levy)
    assert D(b["net"]) == _whole(unrounded)
    assert D(b["net"]) == D(b["net"]).to_integral_value()
    assert admin.post(f"/api/payroll/runs/{sup['id']}/approve").status_code == 200


def test_expired_disability_certificate_is_not_exempt(admin):
    expired = _emp(admin, amount="200000", full_name="Expired Cert", disability_exempt=True,
                   disability_cert_number="NCPWD/1", disability_cert_expiry="2026-10-31")
    valid = _emp(admin, amount="200000", full_name="Valid Cert", disability_exempt=True,
                 disability_cert_number="NCPWD/2", disability_cert_expiry="2026-11-01")
    plain = _emp(admin, amount="200000", full_name="Not Disabled")
    run = _run(admin).json()
    d = admin.get(f"/api/payroll/runs/{run['id']}").json()
    x, v, p = _line(d, expired), _line(d, valid), _line(d, plain)
    assert x["snapshot"]["disability_exempt"] is False
    assert x["warnings"] == ["disability_cert_expired"]
    assert x["paye"] == p["paye"]
    assert v["snapshot"]["disability_exempt"] is True and v["warnings"] == []
    assert D(v["paye"]) < D(x["paye"])


def test_over_recovery_at_approve_is_loan_balance_exceeded(admin, three):
    r = admin.post(f"/api/hr/employees/{three['full']}/loans",
                   json={"kind": "loan", "principal": "3000", "instalment": "2000",
                         "start_month": "2026-10-01"})
    assert r.status_code == 201, r.text
    oct_run = _run(admin, month=10).json()
    nov_run = _run(admin, month=11).json()  # both drafts carry a 2,000 instalment
    assert admin.post(f"/api/payroll/runs/{oct_run['id']}/approve").status_code == 200
    r = admin.post(f"/api/payroll/runs/{nov_run['id']}/approve")
    assert r.status_code == 409 and r.json()["detail"] == "loan_balance_exceeded"
    assert r.json()["employee_id"] == three["full"]
