"""Standing cross-company isolation suite.

Company A's admin must never see or change company B's data. Guessing a numeric id that
belongs to B yields 404. Later plans extend COMPANY_SCOPED_ROUTES whenever they add a route
with a path parameter; test_route_list_is_complete fails until they do.
"""

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from tests.factories import add_membership, login, make_company, make_user

# (method, path_template, body). Templates use {property_id}, {unit_id}, {membership_id},
# {tenant_id}, {tenancy_id}, {run_id}, {invoice_id}, {line_id}, {payment_id} (matched),
# {unmatched_payment_id}, {import_id} (statement), {portfolio_import_id}, {request_id}
# (maintenance request), {penalty_id}, {move_out_charge_id}, {expense_id}.
# Body marker: send a multipart `file` (a valid PDF) instead of JSON.
FILE = {"__file__": ("a.pdf", b"%PDF-1.7 x", "application/pdf")}

COMPANY_SCOPED_ROUTES: list[tuple[str, str, dict | None]] = [
    ("GET", "/api/properties/{property_id}", None),
    ("PATCH", "/api/properties/{property_id}", {"name": "Hijacked"}),
    ("POST", "/api/properties/{property_id}/archive", None),
    ("GET", "/api/properties/{property_id}/units", None),
    (
        "POST",
        "/api/properties/{property_id}/units",
        {"label": "999", "unit_type": "studio", "default_rent": "1000"},
    ),
    (
        "POST",
        "/api/properties/{property_id}/units/bulk",
        {"prefix": "Z", "start": 1, "count": 2, "unit_type": "studio", "default_rent": "1000"},
    ),
    ("PATCH", "/api/units/{unit_id}", {"label": "Hijacked"}),
    ("POST", "/api/units/{unit_id}/archive", None),
    ("POST", "/api/staff/{membership_id}/deactivate", None),
    ("PUT", "/api/staff/{membership_id}/role", {"role_id": None}),
    ("PATCH", "/api/roles/{role_id}", {"name": "Hijacked"}),
    ("DELETE", "/api/roles/{role_id}", None),
    ("GET", "/api/tenants/{tenant_id}", None),
    ("PATCH", "/api/tenants/{tenant_id}", {"full_name": "Hijacked"}),
    ("POST", "/api/tenants/{tenant_id}/invite", None),
    ("PATCH", "/api/tenancies/{tenancy_id}", {"monthly_rent": "1"}),
    ("POST", "/api/tenancies/{tenancy_id}/end", {"end_date": "2026-12-31", "apply_deposit": True}),
    ("POST", "/api/tenancies/{tenancy_id}/refund", {"amount": "1", "reason": "x"}),
    ("POST", "/api/tenancies/{tenancy_id}/apply-deposit", {}),
    ("GET", "/api/tenancies/{tenancy_id}/ledger", None),
    ("GET", "/api/tenancies/{tenancy_id}/invoices", None),
    ("GET", "/api/tenancies/{tenancy_id}/payments", None),
    ("GET", "/api/tenancies/{tenancy_id}/readings", None),
    ("GET", "/api/properties/{property_id}/readings-grid", None),
    ("GET", "/api/units/{unit_id}/readings", None),
    ("GET", "/api/billing-runs/{run_id}", None),
    ("POST", "/api/billing-runs/{run_id}/issue", None),
    ("POST", "/api/billing-runs/{run_id}/refresh", None),
    ("GET", "/api/invoices/{invoice_id}", None),
    ("GET", "/api/invoices/{invoice_id}/pdf", None),
    ("GET", "/api/invoices/{invoice_id}/receipt", None),
    ("POST", "/api/invoices/{invoice_id}/void", {"reason": "x"}),
    ("POST", "/api/invoices/{invoice_id}/lines",
     {"category": "other", "description": "x", "amount": "1"}),
    ("PATCH", "/api/invoice-lines/{line_id}", {"amount": "1"}),
    ("DELETE", "/api/invoice-lines/{line_id}", None),
    ("POST", "/api/payments/{payment_id}/assign", {"tenancy_id": 999999}),
    ("POST", "/api/payments/{payment_id}/reverse", {"reason": "x"}),
    ("POST", "/api/payments/{unmatched_payment_id}/assign", {"tenancy_id": 999999}),
    ("GET", "/api/statements/{import_id}", None),
    ("POST", "/api/statements/{import_id}/commit", None),
    ("GET", "/api/imports/{portfolio_import_id}", None),
    ("POST", "/api/imports/{portfolio_import_id}/commit", None),
    ("POST", "/api/imports/{portfolio_import_id}/rollback", None),
    ("GET", "/api/tenancies/{tenancy_id}/statement", None),
    ("GET", "/api/tenancies/{tenancy_id}/statement?format=pdf", None),
    ("PATCH", "/api/maintenance/{request_id}", {"status": "closed", "assigned_to": "Evil"}),
    ("POST", "/api/penalties/{penalty_id}/waive", {"reason": "x"}),
    ("GET", "/api/tenancies/{tenancy_id}/move-out-charges", None),
    ("POST", "/api/tenancies/{tenancy_id}/move-out-charges",
     {"category": "damages", "description": "x", "amount": "1"}),
    ("PATCH", "/api/move-out-charges/{move_out_charge_id}", {"amount": "1"}),
    ("DELETE", "/api/move-out-charges/{move_out_charge_id}", None),
    ("GET", "/api/tenancies/{tenancy_id}/agreement", None),
    ("PUT", "/api/tenancies/{tenancy_id}/agreement", FILE),
    ("DELETE", "/api/tenancies/{tenancy_id}/agreement", None),
    ("PATCH", "/api/hr/grades/{grade_id}", {"name": "Hijacked"}),
    ("DELETE", "/api/hr/grades/{grade_id}", None),
    ("GET", "/api/hr/employees/{employee_id}", None),
    ("PATCH", "/api/hr/employees/{employee_id}", {"job_title": "Hijacked"}),
    ("POST", "/api/hr/employees/{employee_id}/exit", {"end_date": "2026-12-31"}),
    ("GET", "/api/hr/employees/{employee_id}/pay", None),
    ("POST", "/api/hr/employees/{employee_id}/pay",
     {"effective_from": "2026-12-01", "pay_basis": "gross", "amount": "1"}),
    ("GET", "/api/hr/employees/{employee_id}/items", None),
    ("POST", "/api/hr/employees/{employee_id}/items",
     {"kind": "earning", "name": "x", "amount": "1", "from_month": "2026-12-01"}),
    ("PATCH", "/api/hr/items/{item_id}", {"amount": "1"}),
    ("DELETE", "/api/hr/items/{item_id}", None),
    ("GET", "/api/hr/employees/{employee_id}/loans", None),
    ("POST", "/api/hr/employees/{employee_id}/loans",
     {"kind": "advance", "principal": "1", "start_month": "2026-12-01"}),
    ("POST", "/api/hr/loans/{loan_id}/write-off", None),
    ("GET", "/api/payroll/runs/{payroll_run_id}", None),
    ("POST", "/api/payroll/runs/{payroll_run_id}/refresh", None),
    ("POST", "/api/payroll/runs/{payroll_run_id}/lines", {"employee_id": 1}),
    ("POST", "/api/hr/import/{employee_import_id}/commit", None),
    ("POST", "/api/payroll/runs/{payroll_run_id}/approve", None),
    ("POST", "/api/payroll/runs/{payroll_run_id}/reopen", None),
    ("PUT", "/api/hr/employees/{employee_id}/user", {"user_id": None}),
    ("GET", "/api/my/payslips/{payroll_line_id}", None),
    ("GET", "/api/payroll/lines/{payroll_line_id}/payslip", None),
    ("GET", "/api/payroll/runs/{payroll_run_id}/payslips", None),
    ("POST", "/api/payroll/runs/{payroll_run_id}/email-payslips", None),
    ("GET", "/api/payroll/runs/{payroll_run_id}/payment-list?method=cash", None),
    ("POST", "/api/payroll/runs/{payroll_run_id}/mark-paid", {"method": "cash"}),
    ("PATCH", "/api/payroll/lines/{payroll_line_id}", {"skipped": True}),
    ("POST", "/api/payroll/lines/{payroll_line_id}/items",
     {"kind": "earning", "name": "x", "amount": "1"}),
    ("PATCH", "/api/payroll/line-items/{line_item_id}", {"amount": "1"}),
    ("DELETE", "/api/payroll/line-items/{line_item_id}", None),
    ("GET", "/api/payroll/p9/{employee_id}?year=2026", None),
    ("PATCH", "/api/expenses/{expense_id}", {"description": "Hijacked"}),
    ("POST", "/api/expenses/{expense_id}/pay", {"paid_on": "2026-11-01", "pay_method": "cash"}),
    ("POST", "/api/expenses/{expense_id}/void", {"reason": "x"}),
    ("GET", "/api/expenses/{expense_id}/receipt", None),
    ("PUT", "/api/expenses/{expense_id}/receipt", FILE),
    ("DELETE", "/api/expenses/{expense_id}/receipt", None),
]

# Tenant portal routes with a path parameter: run as company A's portal tenant against B's
# ids (B's invoice is made `open`, so only company/tenant scoping can hide it).
PORTAL_SCOPED_ROUTES: list[tuple[str, str, dict | None]] = [
    ("GET", "/api/portal/invoices/{invoice_id}", None),
    ("GET", "/api/portal/invoices/{invoice_id}/pdf", None),
    ("GET", "/api/portal/invoices/{invoice_id}/receipt", None),
]

# Names used in app route paths -> canonical names used in COMPANY_SCOPED_ROUTES.
PARAM_ALIASES = {"pid": "property_id", "uid": "unit_id",
                 "unmatched_payment_id": "payment_id", "charge_id": "move_out_charge_id"}
# /api/daraja/{token}: public Safaricom callbacks, scoped by token (tests/test_mpesa.py)
EXCLUDED_PREFIXES = ("/api/platform/", "/api/invitations/", "/api/auth/", "/api/daraja/")


def _canonical(path: str) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: "{" + PARAM_ALIASES.get(m.group(1), m.group(1)) + "}", path)


@pytest.fixture
def world(owner_engine, client):
    ids: dict[str, dict] = {}
    with owner_engine.begin() as c:
        for key, name in (("a", "Alpha Ltd"), ("b", "Bravo Ltd")):
            co = make_company(c, name)
            admin = make_user(c, f"admin@{key}.co.ke", full_name=f"{name} Admin")
            admin_m = add_membership(c, co, admin, "company_admin")
            staff = make_user(c, f"staff@{key}.co.ke", full_name=f"{name} Staffer")
            staff_m = add_membership(c, co, staff, "company_staff")
            role = c.execute(
                text("insert into company_roles (company_id, name) values (:c, 'Clerk') "
                     "returning id"), {"c": co}).scalar_one()
            c.execute(text("update memberships set role_id = :r where id = :m"),
                      {"r": role, "m": staff_m})
            prop = c.execute(
                text(
                    "insert into properties (company_id, name, location) "
                    "values (:c, :n, 'Nairobi') returning id"
                ),
                {"c": co, "n": f"{name} Towers"},
            ).scalar_one()
            unit = c.execute(
                text(
                    "insert into units (company_id, property_id, label, unit_type, default_rent) "
                    "values (:c, :p, :l, 'studio', 5000) returning id"
                ),
                {"c": co, "p": prop, "l": f"{key.upper()}-101"},
            ).scalar_one()
            tenant = c.execute(
                text(
                    "insert into tenants (company_id, full_name, email) "
                    "values (:c, :n, :e) returning id"
                ),
                {"c": co, "n": f"{name} Tenant", "e": f"tenant@{key}.co.ke"},
            ).scalar_one()
            tenancy = c.execute(
                text(
                    "insert into tenancies (company_id, tenant_id, unit_id, start_date, "
                    "monthly_rent, account_number) values (:c, :t, :u, '2026-11-01', 5000, "
                    ":a) returning id"
                ),
                {"c": co, "t": tenant, "u": unit, "a": f"ACC-{key.upper()}"},
            ).scalar_one()
            run = c.execute(
                text("insert into billing_runs (company_id, period) values (:c, '2026-12-01') "
                     "returning id"), {"c": co},
            ).scalar_one()
            invoice = c.execute(
                text(
                    "insert into invoices (company_id, tenancy_id, billing_run_id, kind, period) "
                    "values (:c, :t, :r, 'monthly', '2026-12-01') returning id"
                ),
                {"c": co, "t": tenancy, "r": run},
            ).scalar_one()
            line = c.execute(
                text(
                    "insert into invoice_lines (company_id, invoice_id, category, description, "
                    "amount) values (:c, :i, 'rent', 'Rent December 2026', 5000) returning id"
                ),
                {"c": co, "i": invoice},
            ).scalar_one()
            c.execute(
                text("insert into meter_readings (company_id, unit_id, reading_date, value) "
                     "values (:c, :u, '2026-11-01', 10)"), {"c": co, "u": unit},
            )
            imp = c.execute(
                text("insert into statement_imports (company_id, filename, rows) values "
                     "(:c, 's.csv', '[]') returning id"), {"c": co},
            ).scalar_one()
            payment = c.execute(
                text("insert into payments (company_id, tenancy_id, amount, paid_at, method, "
                     "reference, source, status) values (:c, :t, 100, now(), 'mpesa', :r, "
                     "'manual', 'matched') returning id"),
                {"c": co, "t": tenancy, "r": f"REF-{key.upper()}"},
            ).scalar_one()
            c.execute(
                text("insert into ledger_entries (company_id, tenancy_id, entry_date, "
                     "entry_type, category, amount, payment_id) values (:c, :t, '2026-11-02', "
                     "'payment', 'payment', -100, :p)"), {"c": co, "t": tenancy, "p": payment},
            )
            unmatched = c.execute(
                text("insert into payments (company_id, amount, paid_at, method, reference, "
                     "account_ref, payer_name, source, status, statement_import_id) values "
                     "(:c, 50, now(), 'mpesa', :r, 'ZZ', :n, 'statement', 'unmatched', :i) "
                     "returning id"),
                {"c": co, "r": f"SUS-{key.upper()}", "n": f"{name} Payer", "i": imp},
            ).scalar_one()
            request = c.execute(
                text("insert into maintenance_requests (company_id, property_id, unit_id, "
                     "tenancy_id, kind, category, title, description) values (:c, :p, :u, "
                     ":t, 'maintenance', 'plumbing', :n, '') returning id"),
                {"c": co, "p": prop, "u": unit, "t": tenancy, "n": f"{name} leak"},
            ).scalar_one()
            # a committed portfolio import that "created" the unit (rollback would delete it)
            pimp = c.execute(
                text("insert into imports (company_id, filename, status, created_ids) values "
                     "(:c, 'p.csv', 'committed', jsonb_build_object('units', "
                     "jsonb_build_array(cast(:u as bigint)))) returning id"),
                {"c": co, "u": unit},
            ).scalar_one()
            charge = c.execute(
                text("insert into ledger_entries (company_id, tenancy_id, entry_date, "
                     "entry_type, category, amount, invoice_id) values (:c, :t, '2026-11-08', "
                     "'charge', 'late_penalty', 500, :i) returning id"),
                {"c": co, "t": tenancy, "i": invoice},
            ).scalar_one()
            penalty = c.execute(
                text("insert into late_penalties (company_id, tenancy_id, invoice_id, rate, "
                     "base_amount, amount, ledger_entry_id) values (:c, :t, :i, 10, 5000, "
                     "500, :e) returning id"),
                {"c": co, "t": tenancy, "i": invoice, "e": charge},
            ).scalar_one()
            move_out_charge = c.execute(
                text("insert into move_out_charges (company_id, tenancy_id, category, "
                     "description, amount) values (:c, :t, 'damages', 'Door', 100) returning id"),
                {"c": co, "t": tenancy},
            ).scalar_one()
            c.execute(
                text("insert into tenancy_documents (company_id, tenancy_id, kind, filename, "
                     "content_type, size, storage_key) values (:c, :t, 'agreement', 'a.pdf', "
                     "'application/pdf', 1, :k)"),
                {"c": co, "t": tenancy, "k": f"documents/{co}/agreement-{key}.pdf"},
            )
            c.execute(text("update companies set hr_enabled = true where id = :c"), {"c": co})
            grade = c.execute(
                text("insert into pay_grades (company_id, name, code) values (:c, 'G', 'G1') "
                     "returning id"), {"c": co}).scalar_one()
            employee = c.execute(
                text("insert into employees (company_id, number, full_name, start_date) values "
                     "(:c, 'EMP1', 'Emp', '2026-01-01') returning id"), {"c": co}).scalar_one()
            hr_item = c.execute(
                text("insert into employee_recurring_items (company_id, employee_id, kind, name, "
                     "amount, from_month) values (:c, :e, 'earning', 'x', 1, '2026-01-01') "
                     "returning id"), {"c": co, "e": employee}).scalar_one()
            employee_import = c.execute(
                text("insert into employee_imports (company_id, filename) values (:c, 'e.csv') "
                     "returning id"), {"c": co}).scalar_one()
            hr_loan = c.execute(
                text("insert into employee_loans (company_id, employee_id, kind, principal, "
                     "instalment, start_month) values (:c, :e, 'loan', 100, 10, '2026-01-01') "
                     "returning id"), {"c": co, "e": employee}).scalar_one()
            payroll_run = c.execute(
                text("insert into payroll_runs (company_id, year, month) values (:c, 2026, 1) "
                     "returning id"), {"c": co}).scalar_one()
            payroll_line = c.execute(
                text("insert into payroll_lines (company_id, run_id, employee_id) values "
                     "(:c, :r, :e) returning id"),
                {"c": co, "r": payroll_run, "e": employee}).scalar_one()
            line_item = c.execute(
                text("insert into payroll_line_items (company_id, line_id, kind, code, name, "
                     "amount, source) values (:c, :l, 'earning', 'MANUAL', 'x', 1, 'manual') "
                     "returning id"), {"c": co, "l": payroll_line}).scalar_one()
            expense = c.execute(
                text("insert into expenses (company_id, expense_date, category, description, "
                     "amount, receipt_key, receipt_name) values (:c, '2026-11-01', 'repairs', "
                     "'Gate', 100, :k, 'r.pdf') returning id"),
                {"c": co, "k": f"expenses/{co}/receipt-{key}.pdf"}).scalar_one()
            ids[key] = {
                "expense": expense, "payroll_run": payroll_run, "payroll_line": payroll_line, "line_item": line_item,
                "hr_loan": hr_loan, "employee_import": employee_import, "grade": grade,
                "employee": employee, "hr_item": hr_item,
                "move_out_charge": move_out_charge,
                "penalty": penalty, "role": role, "company": co, "name": name, "admin_m": admin_m, "staff_m": staff_m,
                "property": prop, "unit": unit, "tenant": tenant, "tenancy": tenancy,
                "run": run, "invoice": invoice, "line": line, "payment": payment,
                "unmatched": unmatched, "import": imp, "portfolio_import": pimp,
                "request": request,
            }
    login(client, "admin@a.co.ke")
    return ids


def _snapshot(owner_engine, company_id: int) -> dict[str, list[tuple]]:
    with owner_engine.connect() as c:
        return {
            t: [tuple(r) for r in c.execute(
                text(f"select * from {t} where company_id = :c order by id"), {"c": company_id}
            )]
            for t in ("properties", "units", "memberships", "tenants", "tenancies",
                      "tenancy_charges", "invoices", "invoice_lines", "billing_runs",
                      "ledger_entries", "late_penalties", "move_out_charges", "tenancy_documents", "meter_readings", "payments", "invitations",
                      "statement_imports", "imports", "maintenance_requests", "company_roles",
                      "pay_grades", "employees", "employee_recurring_items",
                      "employee_pay_history", "employee_loans", "employee_imports",
                      "payroll_runs",
                      "payroll_lines", "payroll_line_items", "expenses")
        }


def test_list_endpoints_never_show_other_company(client, world):
    a, b = world["a"], world["b"]
    responses = [
        client.get("/api/properties"),
        client.get("/api/properties?include_archived=true"),
        client.get(f"/api/properties/{a['property']}/units"),
        client.get("/api/staff"),
        client.get("/api/tenants?status=all"),
        client.get("/api/billing-runs"),
        client.get("/api/invoices"),
        client.get("/api/payments"),
        client.get("/api/dashboard"),
        client.get("/api/reports/arrears"),
        client.get("/api/reports/collections"),
        client.get("/api/reports/occupancy"),
        client.get("/api/reports/arrears?format=csv"),
        client.get("/api/imports"),
        client.get("/api/maintenance"),
        client.get("/api/reports/tenant-register?status=all"),
        client.get("/api/reports/rent-roll"),
        client.get("/api/reports/deposits"),
        client.get("/api/reports/executive"),
        client.get("/api/reports/maintenance"),
        client.get("/api/reports/rent-roll?format=csv"),
        client.get("/api/expenses"),
    ]
    for r in responses:
        assert r.status_code == 200, r.text
        body = r.text
        assert b["name"] not in body
        assert "@b.co.ke" not in body
        assert "B-101" not in body
    props = responses[0].json()
    assert [p["id"] for p in props] == [a["property"]]
    members = {m["membership_id"] for m in responses[3].json()["members"]}
    assert members == {a["admin_m"], a["staff_m"]}
    assert not members & {b["admin_m"], b["staff_m"]}
    units = [u["id"] for u in responses[2].json()]
    assert units == [a["unit"]]
    assert [t["id"] for t in responses[4].json()] == [a["tenant"]]
    assert [r["id"] for r in responses[5].json()] == [a["run"]]
    assert [i["id"] for i in responses[6].json()] == [a["invoice"]]
    assert {p["id"] for p in responses[7].json()} == {a["payment"], a["unmatched"]}
    dash = responses[8].json()
    assert dash["unmatched_payments"] == {"count": 1, "amount": "50.00"}
    assert {p["id"] for p in dash["recent_payments"]} == {a["payment"], a["unmatched"]}
    assert dash["occupancy"] == {"occupied": 1, "total": 1}
    assert {r["tenancy_id"] for r in responses[9].json()} <= {a["tenancy"]}
    assert {r["property_id"] for r in responses[10].json()} == {a["property"]}
    assert [r["property_id"] for r in responses[11].json()] == [a["property"]]
    assert [i["id"] for i in responses[13].json()] == [a["portfolio_import"]]
    assert [r["id"] for r in responses[-1].json()["rows"]] == [a["expense"]]


def test_bulk_readings_reject_other_company_unit(client, owner_engine, world):
    b = world["b"]
    before = _snapshot(owner_engine, b["company"])
    r = client.post("/api/readings/bulk", json={
        "reading_date": "2026-11-27", "readings": [{"unit_id": b["unit"], "value": "50"}]})
    assert r.status_code == 404
    assert r.json() == {"detail": "unit_not_found", "unit_id": b["unit"]}
    assert _snapshot(owner_engine, b["company"]) == before


def test_cannot_assign_own_payment_to_other_company_tenancy(client, owner_engine, world):
    a, b = world["a"], world["b"]
    before = _snapshot(owner_engine, b["company"])
    r = client.post(f"/api/payments/{a['unmatched']}/assign", json={"tenancy_id": b["tenancy"]})
    assert (r.status_code, r.json()) == (404, {"detail": "not_found"})
    r = client.post("/api/payments", json={"tenancy_id": b["tenancy"], "amount": "10",
                                           "paid_at": "2026-11-02T10:00:00", "method": "cash"})
    assert r.status_code == 404
    assert _snapshot(owner_engine, b["company"]) == before
    # B's references do not count as duplicates in A
    r = client.post("/api/payments", json={"tenancy_id": a["tenancy"], "amount": "10",
                                           "paid_at": "2026-11-02T10:00:00", "method": "mpesa",
                                           "reference": "REF-B"})
    assert r.status_code == 201, r.text


@pytest.mark.parametrize(
    ("method", "template", "body"),
    COMPANY_SCOPED_ROUTES,
    ids=[f"{m} {p}" for m, p, _ in COMPANY_SCOPED_ROUTES],
)
def test_guessing_other_company_ids_is_404(client, owner_engine, world, method, template, body):
    b = world["b"]
    path = template.format(
        property_id=b["property"], unit_id=b["unit"], membership_id=b["staff_m"],
        tenant_id=b["tenant"], tenancy_id=b["tenancy"], run_id=b["run"],
        invoice_id=b["invoice"], line_id=b["line"], payment_id=b["payment"],
        unmatched_payment_id=b["unmatched"], import_id=b["import"],
        portfolio_import_id=b["portfolio_import"], request_id=b["request"],
        penalty_id=b["penalty"], move_out_charge_id=b["move_out_charge"],
        role_id=b["role"], grade_id=b["grade"], employee_id=b["employee"], item_id=b["hr_item"],
        loan_id=b["hr_loan"], payroll_run_id=b["payroll_run"], payroll_line_id=b["payroll_line"],
        line_item_id=b["line_item"], employee_import_id=b["employee_import"],
        expense_id=b["expense"],
    )
    before = _snapshot(owner_engine, b["company"])
    assert before["properties"] and before["units"] and before["memberships"]

    if body is FILE:
        r = client.request(method, path, files={"file": FILE["__file__"]})
    else:
        r = client.request(method, path, json=body)

    assert r.status_code == 404, f"{method} {path} -> {r.status_code}: {r.text}"
    assert _snapshot(owner_engine, b["company"]) == before


@pytest.mark.parametrize(
    ("method", "template", "body"),
    PORTAL_SCOPED_ROUTES,
    ids=[f"{m} {p}" for m, p, _ in PORTAL_SCOPED_ROUTES],
)
def test_portal_tenant_guessing_other_company_ids_is_404(owner_engine, world, method,
                                                         template, body):
    a, b = world["a"], world["b"]
    with owner_engine.begin() as c:
        c.execute(text("update invoices set status = 'open', number = 'INV-B', "
                       "issued_at = now(), balance_bf = 0 where id = :i"), {"i": b["invoice"]})
        u = make_user(c, "tenant@a.co.ke")
        add_membership(c, a["company"], u, "tenant")
        c.execute(text("update tenants set user_id = :u where id = :t"),
                  {"u": u, "t": a["tenant"]})
    before = _snapshot(owner_engine, b["company"])
    with TestClient(app) as tc:
        login(tc, "tenant@a.co.ke")
        r = tc.request(method, template.format(invoice_id=b["invoice"]), json=body)
    assert (r.status_code, r.json()) == (404, {"detail": "not_found"}), r.text
    assert _snapshot(owner_engine, b["company"]) == before


def test_route_list_is_complete():
    covered = {(m, _canonical(p.split("?")[0])) for m, p, _ in COMPANY_SCOPED_ROUTES + PORTAL_SCOPED_ROUTES}
    # app.routes holds lazy router wrappers in this FastAPI version, so the public OpenAPI
    # schema (which flattens every included router) is the reliable (method, path) source.
    actual = set()
    for path, operations in app.openapi()["paths"].items():
        if not path.startswith("/api/") or "{" not in path:
            continue
        if path.startswith(EXCLUDED_PREFIXES):
            continue
        for method in operations:
            if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                actual.add((method.upper(), _canonical(path)))
    # {key} is a return type (paye, nssf, ...), not an id of a stored row: the file is always
    # built from the caller's own company (tests/test_returns*.py).
    actual.discard(("GET", "/api/payroll/returns/{key}/file"))
    missing = sorted(actual - covered)
    stale = sorted(covered - actual)
    assert not missing, (
        "Routes with a path parameter lack a cross-company isolation case in "
        f"COMPANY_SCOPED_ROUTES: {missing}"
    )
    assert not stale, f"COMPANY_SCOPED_ROUTES lists routes that no longer exist: {stale}"
