import psycopg.errors
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import set_context


@pytest.fixture(scope="module")
def app_engine_t():
    engine = create_engine(get_settings().database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def seed(owner_engine):
    """Companies A (id 1) and B (id 2), one property each, user U member of A."""
    with owner_engine.begin() as c:
        c.execute(text("insert into companies (name) values ('Alpha'), ('Beta')"))
        c.execute(
            text(
                "insert into properties (company_id, name) "
                "values (1, 'Alpha Court'), (2, 'Beta Plaza')"
            )
        )
        c.execute(text("insert into users (email, full_name) values ('u@x.com', 'U')"))
        c.execute(
            text("insert into memberships (company_id, user_id, role) values (1, 1, 'company_admin')")
        )
    return {"A": 1, "B": 2, "U": 1}


def _db(engine, **ctx):
    db = Session(engine)
    if ctx:
        set_context(
            db,
            company_id=ctx.get("company_id"),
            user_id=ctx.get("user_id"),
            tenant_id=ctx.get("tenant_id"),
        )
    return db


def _ins(conn, sql, **params):
    return conn.execute(text(sql + " returning id"), params).scalar_one()


def _operations_chain(c, company_id, property_id, key):
    """Owner-side: one row in every operations table for a fresh unit + tenant of a company."""
    ids = {"company": company_id}
    ids["unit"] = _ins(
        c,
        "insert into units (company_id, property_id, label, unit_type, default_rent) "
        "values (:c, :p, :l, 'shop', 100)",
        c=company_id, p=property_id, l=f"OP-{key}",
    )
    ids["tenant"] = _ins(
        c,
        "insert into tenants (company_id, full_name, email) values (:c, :n, :e)",
        c=company_id, n=f"Tenant {key}", e=f"t-{key}@x.com",
    )
    ids["tenancy"] = _ins(
        c,
        "insert into tenancies (company_id, tenant_id, unit_id, start_date, monthly_rent, "
        "account_number) values (:c, :t, :u, '2026-11-01', 100, :a)",
        c=company_id, t=ids["tenant"], u=ids["unit"], a=f"ACC-{key}",
    )
    ids["tenancy_charge"] = _ins(
        c,
        "insert into tenancy_charges (company_id, tenancy_id, category, name, amount) "
        "values (:c, :t, 'internet', 'Wifi', 10)",
        c=company_id, t=ids["tenancy"],
    )
    ids["meter_reading"] = _ins(
        c,
        "insert into meter_readings (company_id, unit_id, reading_date, value) "
        "values (:c, :u, '2026-11-01', 10)",
        c=company_id, u=ids["unit"],
    )
    ids["invoice"] = _ins(
        c,
        "insert into invoices (company_id, tenancy_id, kind, period) "
        "values (:c, :t, 'move_in', '2026-11-01')",
        c=company_id, t=ids["tenancy"],
    )
    ids["invoice_line"] = _ins(
        c,
        "insert into invoice_lines (company_id, invoice_id, category, description, amount) "
        "values (:c, :i, 'rent', 'Rent', 100)",
        c=company_id, i=ids["invoice"],
    )
    ids["payment"] = _ins(
        c,
        "insert into payments (company_id, tenancy_id, invoice_id, amount, paid_at, method, "
        "reference, source, status) values (:c, :t, :i, 100, now(), 'mpesa', :r, 'manual', "
        "'matched')",
        c=company_id, t=ids["tenancy"], i=ids["invoice"], r=f"REF-{key}",
    )
    ids["ledger_entry"] = _ins(
        c,
        "insert into ledger_entries (company_id, tenancy_id, entry_date, entry_type, category, "
        "amount, invoice_id) values (:c, :t, '2026-11-01', 'charge', 'rent', 100, :i)",
        c=company_id, t=ids["tenancy"], i=ids["invoice"],
    )
    ids["maintenance_request"] = _ins(
        c,
        "insert into maintenance_requests (company_id, property_id, unit_id, tenancy_id, kind, "
        "category, title, description) values (:c, :p, :u, :t, 'maintenance', 'plumbing', "
        "'Leak', '')",
        c=company_id, p=property_id, u=ids["unit"], t=ids["tenancy"],
    )
    ids["late_penalty"] = _ins(
        c,
        "insert into late_penalties (company_id, tenancy_id, invoice_id, rate, base_amount, "
        "amount) values (:c, :t, :i, 10, 100, 10)",
        c=company_id, t=ids["tenancy"], i=ids["invoice"],
    )
    ids["move_out_charge"] = _ins(
        c,
        "insert into move_out_charges (company_id, tenancy_id, category, description, amount) "
        "values (:c, :t, 'damages', 'Broken window', 100)",
        c=company_id, t=ids["tenancy"],
    )
    ids["tenancy_document"] = _ins(
        c,
        "insert into tenancy_documents (company_id, tenancy_id, kind, filename, content_type, "
        "size, storage_key) values (:c, :t, 'agreement', 'lease.pdf', 'application/pdf', 1, :k)",
        c=company_id, t=ids["tenancy"], k=f"documents/{company_id}/lease-{key}.pdf",
    )
    return ids


def test_properties_hidden_across_companies(app_engine_t, seed):
    with _db(app_engine_t, company_id=seed["A"], user_id=None) as db:
        names = db.execute(text("select name from properties")).scalars().all()
    assert names == ["Alpha Court"]


def test_no_context_sees_nothing(app_engine_t, seed):
    with _db(app_engine_t) as db:
        assert db.execute(text("select count(*) from properties")).scalar() == 0


def test_insert_into_other_company_rejected(app_engine_t, seed):
    with _db(app_engine_t, company_id=seed["A"], user_id=None) as db:
        with pytest.raises(DBAPIError) as ei:
            db.execute(
                text("insert into properties (company_id, name) values (:b, 'Evil')"),
                {"b": seed["B"]},
            )
        assert isinstance(ei.value.orig, psycopg.errors.InsufficientPrivilege)


def test_user_sees_only_member_companies(app_engine_t, seed):
    with _db(app_engine_t, company_id=None, user_id=seed["U"]) as db:
        ids = db.execute(text("select id from companies")).scalars().all()
    assert ids == [seed["A"]]


def test_app_role_cannot_delete(app_engine_t, seed):
    with _db(app_engine_t, company_id=seed["A"], user_id=None) as db:
        with pytest.raises(DBAPIError) as ei:
            db.execute(text("delete from memberships"))
        assert isinstance(ei.value.orig, psycopg.errors.InsufficientPrivilege)
    # properties: DELETE is granted for import rollback only (rows a committed import lists)
    with _db(app_engine_t, company_id=seed["A"], user_id=None) as db:
        assert db.execute(text("delete from properties")).rowcount == 0


def test_invitation_lookup_bypasses_rls_by_token_only(app_engine_t, owner_engine, seed):
    with owner_engine.begin() as c:
        c.execute(
            text(
                "insert into invitations (company_id, email, full_name, role, token_hash, expires_at) "
                "values (2, 'i@x.com', 'Inv', 'tenant', 'h', now() + interval '1 day')"
            )
        )
    with _db(app_engine_t) as db:
        rows = db.execute(text("select * from invitation_lookup('h')")).mappings().all()
        assert len(rows) == 1
        assert rows[0]["company_name"] == "Beta"
        assert db.execute(text("select * from invitation_lookup('x')")).all() == []
        # the underlying table stays hidden
        assert db.execute(text("select count(*) from invitations")).scalar() == 0
    with owner_engine.connect() as c:
        config = c.execute(text("select proconfig from pg_proc "
                                "where proname = 'invitation_lookup'")).scalar_one()
        granted = c.execute(text(
            "select grantee from information_schema.routine_privileges "
            "where routine_name = 'invitation_lookup' and grantee <> 'tenms_owner'"
        )).scalars().all()
    assert config == ["search_path=public, pg_temp"]
    assert granted == ["tenms_app"]


def test_daraja_token_lookup_reveals_only_the_company_id(app_engine_t, owner_engine, seed):
    with owner_engine.begin() as c:
        c.execute(text(
            "insert into daraja_configs (company_id, shortcode, consumer_key_enc, "
            "consumer_secret_enc, callback_token) values (2, '600999', 'k', 's', 'tok')"))
    with _db(app_engine_t) as db:
        q = text("select daraja_company_for_token(:t)")
        assert db.execute(q, {"t": "tok"}).scalar() == 2
        assert db.execute(q, {"t": "TOK"}).scalar() is None
        assert db.execute(q, {"t": "x"}).scalar() is None
        # the underlying table stays hidden
        assert db.execute(text("select count(*) from daraja_configs")).scalar() == 0
    with owner_engine.connect() as c:
        granted = c.execute(text(
            "select grantee from information_schema.routine_privileges "
            "where routine_name = 'daraja_company_for_token' and grantee <> 'tenms_owner'"
        )).scalars().all()
    assert granted == ["tenms_app"]


def test_unit_cannot_reference_other_company_property(app_engine_t, seed):
    with _db(app_engine_t, company_id=seed["A"], user_id=None) as db:
        with pytest.raises(DBAPIError) as ei:
            db.execute(
                text(
                    "insert into units (company_id, property_id, label, unit_type, default_rent) "
                    "values (1, 2, 'X1', 'shop', 100)"
                )
            )
        assert isinstance(ei.value.orig, psycopg.errors.ForeignKeyViolation)


def test_every_company_scoped_table_has_rls(owner_engine):
    """Guards future migrations: any table with company_id (plus companies) needs RLS + policy."""
    with owner_engine.connect() as c:
        tables = set(
            c.execute(
                text(
                    "select table_name from information_schema.columns "
                    "where table_schema = 'public' and column_name = 'company_id'"
                )
            ).scalars()
        )
        tables.add("companies")
        assert set(SCOPED_TABLES) | {"properties"} <= tables
        # ...and every company-scoped table is covered by the per-table isolation test
        # (companies and properties have their own tests above; the insert-only email_outbox
        # by test_email_outbox_is_insert_only_for_own_company_or_none).
        # platform_plans / platform_invoices: tests/test_platform_billing.py
        # HR tables (migration 0027): isolation sampled by tests/test_hr_schema.py
        hr_tables = {
            "pay_grades", "employees", "employee_pay_history", "employee_recurring_items",
            "employee_loans", "employee_opening_ytd", "payroll_runs", "payroll_lines",
            "payroll_line_items", "employee_imports",
        }
        assert tables - {"companies", "properties"} <= set(SCOPED_TABLES) | hr_tables | {
            "email_outbox", "platform_plans", "platform_invoices",
            "expenses"}  # expenses (migration 0031): tests/test_expenses_schema.py
        for t in sorted(tables):
            rls = c.execute(
                text("select relrowsecurity from pg_class where oid = to_regclass(:t)"),
                {"t": f"public.{t}"},
            ).scalar()
            n = c.execute(
                text("select count(*) from pg_policies where schemaname = 'public' and tablename = :t"),
                {"t": t},
            ).scalar()
            assert rls is True, f"{t} lacks ROW LEVEL SECURITY"
            assert n >= 1, f"{t} has no policy"


@pytest.fixture
def two_tenants(owner_engine):
    """Companies A and B with a row each in every scoped table; ids via RETURNING."""
    ids = {}
    with owner_engine.begin() as c:
        for k in ("a", "b"):
            cid = c.execute(
                text("insert into companies (name) values (:n) returning id"), {"n": k}
            ).scalar_one()
            uid = c.execute(
                text("insert into users (email, full_name) values (:e, 'U') returning id"),
                {"e": f"{k}@x.com"},
            ).scalar_one()
            c.execute(
                text("insert into memberships (company_id, user_id, role) "
                     "values (:c, :u, 'company_admin')"),
                {"c": cid, "u": uid},
            )
            c.execute(
                text("insert into invitations (company_id, email, full_name, role, token_hash, "
                     "expires_at) values (:c, :e, 'N', 'company_staff', :h, now() + interval '1 day')"),
                {"c": cid, "e": f"inv-{k}@x.com", "h": f"hash-{k}"},
            )
            c.execute(
                text("insert into audit_log (company_id, action) values (:c, 'test')"), {"c": cid}
            )
            c.execute(
                text("insert into company_roles (company_id, name) values (:c, 'Clerk')"),
                {"c": cid},
            )
            pid = c.execute(
                text("insert into properties (company_id, name) values (:c, :n) returning id"),
                {"c": cid, "n": f"P-{k}"},
            ).scalar_one()
            c.execute(
                text("insert into units (company_id, property_id, label, unit_type, default_rent) "
                     "values (:c, :p, 'U1', 'shop', 100)"),
                {"c": cid, "p": pid},
            )
            ids[k] = {
                **_operations_chain(c, cid, pid, k), "company": cid, "user": uid, "property": pid
            }
            ids[k]["billing_run"] = _ins(
                c, "insert into billing_runs (company_id, period) values (:c, '2026-12-01')", c=cid
            )
            ids[k]["statement_import"] = _ins(
                c, "insert into statement_imports (company_id, filename) values (:c, 's.csv')", c=cid
            )
            ids[k]["import"] = _ins(
                c, "insert into imports (company_id, filename) values (:c, 'p.csv')", c=cid
            )
            ids[k]["daraja_config"] = _ins(
                c,
                "insert into daraja_configs (company_id, shortcode, consumer_key_enc, "
                "consumer_secret_enc, callback_token) values (:c, '600000', 'k', 's', :tok)",
                c=cid, tok=f"tok-{k}",
            )
            c.execute(
                text("insert into daraja_callbacks (company_id, raw, payment_id) "
                     "values (:c, '{}', :p)"),
                {"c": cid, "p": ids[k]["payment"]},
            )
    return ids


OPERATIONS_TABLES = [
    "tenants", "tenancies", "tenancy_charges", "meter_readings", "billing_runs", "invoices",
    "invoice_lines", "statement_imports", "payments", "ledger_entries", "daraja_configs",
    "daraja_callbacks",
]  # fmt: skip
SCOPED_TABLES = ["memberships", "invitations", "audit_log", "units", *OPERATIONS_TABLES,
                 "imports", "maintenance_requests", "late_penalties", "move_out_charges", "tenancy_documents",
                 "company_roles"]


@pytest.mark.parametrize("table", SCOPED_TABLES)
def test_app_role_isolation_per_table(app_engine_t, two_tenants, table):
    a, b = two_tenants["a"], two_tenants["b"]
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        seen = db.execute(text(f"select distinct company_id from {table}")).scalars().all()
    assert seen == [a["company"]]

    inserts = {
        "memberships": (
            ("insert into memberships (company_id, user_id, role) "
             "values (:b, :u, 'company_staff')"),
            {"u": a["user"]},
        ),
        "invitations": (
            ("insert into invitations (company_id, email, full_name, role, token_hash, "
             "expires_at) values (:b, 'e@x.com', 'N', 'company_staff', 'h-evil', now())"),
            {},
        ),
        "audit_log": ("insert into audit_log (company_id, action) values (:b, 'evil')", {}),
        "company_roles": ("insert into company_roles (company_id, name) values (:b, 'Evil')", {}),
        "units": (
            ("insert into units (company_id, property_id, label, unit_type, default_rent) "
             "values (:b, :p, 'X', 'shop', 1)"),
            {"p": b["property"]},
        ),
        "tenants": ("insert into tenants (company_id, full_name) values (:b, 'Evil')", {}),
        "tenancies": (
            ("insert into tenancies (company_id, tenant_id, unit_id, start_date, monthly_rent, "
             "account_number) values (:b, :t, :u, '2026-11-01', 1, 'EVIL')"),
            {"t": b["tenant"], "u": b["unit"]},
        ),
        "tenancy_charges": (
            ("insert into tenancy_charges (company_id, tenancy_id, category, name, amount) "
             "values (:b, :t, 'other', 'Evil', 1)"),
            {"t": b["tenancy"]},
        ),
        "meter_readings": (
            ("insert into meter_readings (company_id, unit_id, reading_date, value) "
             "values (:b, :u, '2026-12-01', 1)"),
            {"u": b["unit"]},
        ),
        "billing_runs": (
            "insert into billing_runs (company_id, period) values (:b, '2027-01-01')", {}
        ),
        "invoices": (
            ("insert into invoices (company_id, tenancy_id, kind, period) "
             "values (:b, :t, 'monthly', '2026-12-01')"),
            {"t": b["tenancy"]},
        ),
        "invoice_lines": (
            ("insert into invoice_lines (company_id, invoice_id, category, description, amount) "
             "values (:b, :i, 'other', 'Evil', 1)"),
            {"i": b["invoice"]},
        ),
        "statement_imports": (
            "insert into statement_imports (company_id, filename) values (:b, 'evil.csv')", {}
        ),
        "payments": (
            ("insert into payments (company_id, amount, paid_at, method, source, status) "
             "values (:b, 1, now(), 'cash', 'manual', 'unmatched')"),
            {},
        ),
        "ledger_entries": (
            ("insert into ledger_entries (company_id, tenancy_id, entry_date, entry_type, "
             "category, amount) values (:b, :t, '2026-12-01', 'adjustment', 'other', -1)"),
            {"t": b["tenancy"]},
        ),
        "daraja_configs": (
            ("insert into daraja_configs (company_id, shortcode, consumer_key_enc, "
             "consumer_secret_enc, callback_token) values (:b, '1', 'k', 's', 'tok-evil')"),
            {},
        ),
        "daraja_callbacks": (
            "insert into daraja_callbacks (company_id, raw) values (:b, '{}')", {}
        ),
        "imports": ("insert into imports (company_id, filename) values (:b, 'evil.csv')", {}),
        "maintenance_requests": (
            ("insert into maintenance_requests (company_id, property_id, kind, category, title, "
             "description) values (:b, :p, 'complaint', 'noise', 'Evil', '')"),
            {"p": b["property"]},
        ),
        "late_penalties": (
            ("insert into late_penalties (company_id, tenancy_id, invoice_id, rate, base_amount, "
             "amount) values (:b, :t, :i, 10, 100, 10)"),
            {"t": b["tenancy"], "i": b["invoice"]},
        ),
        "move_out_charges": (
            ("insert into move_out_charges (company_id, tenancy_id, category, description, "
             "amount) values (:b, :t, 'other', 'Evil', 1)"),
            {"t": b["tenancy"]},
        ),
        "tenancy_documents": (
            ("insert into tenancy_documents (company_id, tenancy_id, kind, filename, "
             "content_type, size, storage_key) values (:b, :t, 'agreement', 'x.pdf', "
             "'application/pdf', 1, 'documents/evil.pdf')"),
            {"t": b["tenancy"]},
        ),
    }
    sql, extra = inserts[table]
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        with pytest.raises(DBAPIError) as ei:
            db.execute(text(sql), {"b": b["company"], **extra})
        assert isinstance(ei.value.orig, psycopg.errors.InsufficientPrivilege)


def test_company_update_of_other_company_affects_zero_rows(app_engine_t, two_tenants):
    a, b = two_tenants["a"], two_tenants["b"]
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        res = db.execute(
            text("update companies set name = 'hacked' where id = :b"), {"b": b["company"]}
        )
        assert res.rowcount == 0
        own = db.execute(
            text("update companies set name = 'mine' where id = :a"), {"a": a["company"]}
        )
        assert own.rowcount == 1


@pytest.mark.parametrize(
    "sql",
    [
        (
            "insert into tenancies (company_id, tenant_id, unit_id, start_date, monthly_rent, "
            "account_number, status) values (:a, :a_tenant, :b_unit, '2026-11-01', 1, 'X', "
            "'ended')"
        ),
        (
            "insert into invoices (company_id, tenancy_id, kind, period) "
            "values (:a, :b_tenancy, 'monthly', '2026-12-01')"
        ),
        (
            "insert into payments (company_id, tenancy_id, amount, paid_at, method, source, "
            "status) values (:a, :b_tenancy, 1, now(), 'cash', 'manual', 'matched')"
        ),
    ],
    ids=["tenancy_to_other_unit", "invoice_to_other_tenancy", "payment_to_other_tenancy"],
)
def test_operations_cannot_reference_other_company_rows(app_engine_t, two_tenants, sql):
    a, b = two_tenants["a"], two_tenants["b"]
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        with pytest.raises(DBAPIError) as ei:
            db.execute(
                text(sql),
                {"a": a["company"], "a_tenant": a["tenant"], "b_unit": b["unit"],
                 "b_tenancy": b["tenancy"]},
            )
        assert isinstance(ei.value.orig, psycopg.errors.ForeignKeyViolation)


TENANT_OWNED = {
    "tenants": "tenant", "tenancies": "tenancy", "tenancy_charges": "tenancy_charge",
    "meter_readings": "meter_reading", "invoices": "invoice", "invoice_lines": "invoice_line",
    "payments": "payment", "ledger_entries": "ledger_entry",
    "maintenance_requests": "maintenance_request",
}  # fmt: skip


@pytest.fixture
def two_tenants_one_company(owner_engine):
    """Company A with tenants A1 and A2 (full operations chain each) + an unmatched payment."""
    with owner_engine.begin() as c:
        cid = _ins(c, "insert into companies (name) values ('A')")
        pid = _ins(c, "insert into properties (company_id, name) values (:c, 'P')", c=cid)
        a1 = _operations_chain(c, cid, pid, "a1")
        a2 = _operations_chain(c, cid, pid, "a2")
        _ins(
            c,
            "insert into payments (company_id, amount, paid_at, method, source, status) "
            "values (:c, 5, now(), 'mpesa', 'statement', 'unmatched')",
            c=cid,
        )
        _ins(c, "insert into billing_runs (company_id, period) values (:c, '2026-12-01')", c=cid)
        _ins(c, "insert into statement_imports (company_id, filename) values (:c, 's')", c=cid)
        _ins(c, "insert into imports (company_id, filename) values (:c, 'p')", c=cid)
        _ins(c, "insert into audit_log (company_id, action) values (:c, 'x')", c=cid)
        _ins(c, "insert into company_roles (company_id, name) values (:c, 'Clerk')", c=cid)
        _ins(c, "insert into invitations (company_id, email, full_name, role, token_hash, "
                "expires_at) values (:c, 'i@x.com', 'I', 'tenant', 'h-a', now())", c=cid)
    return {"company": cid, "a1": a1, "a2": a2}


@pytest.mark.parametrize("table", sorted(TENANT_OWNED))
def test_tenant_context_sees_only_own_rows(app_engine_t, two_tenants_one_company, table):
    w = two_tenants_one_company
    key = TENANT_OWNED[table]
    with _db(app_engine_t, company_id=w["company"], user_id=None, tenant_id=w["a1"]["tenant"]) as db:
        ids = db.execute(text(f"select id from {table}")).scalars().all()
        assert ids == [w["a1"][key]]
        # direct lookup of the other tenant's row by id finds nothing
        assert db.execute(
            text(f"select count(*) from {table} where id = :i"), {"i": w["a2"][key]}
        ).scalar() == 0
        # ...and cannot be modified (ledger entries cannot be updated at all: see
        # test_ledger_entries_are_append_only)
        if table != "ledger_entries":
            res = db.execute(
                text(f"update {table} set created_at = now() where id = :i"),
                {"i": w["a2"][key]},
            )
            assert res.rowcount == 0


@pytest.mark.parametrize("table", sorted(TENANT_OWNED))
def test_staff_context_sees_all_tenants(app_engine_t, two_tenants_one_company, table):
    w = two_tenants_one_company
    with _db(app_engine_t, company_id=w["company"], user_id=None) as db:
        ids = set(db.execute(text(f"select id from {table}")).scalars())
    assert {w["a1"][TENANT_OWNED[table]], w["a2"][TENANT_OWNED[table]]} <= ids


STAFF_ONLY_TABLES = ["billing_runs", "statement_imports", "daraja_configs", "daraja_callbacks",
                     "imports", "audit_log", "invitations", "move_out_charges",
                     "tenancy_documents", "company_roles"]


@pytest.mark.parametrize("table", STAFF_ONLY_TABLES)
def test_tenant_context_sees_no_staff_only_rows(app_engine_t, two_tenants_one_company, table):
    w = two_tenants_one_company
    if table in ("audit_log", "invitations", "company_roles"):  # rows exist: staff see them
        with _db(app_engine_t, company_id=w["company"], user_id=None) as db:
            assert db.execute(text(f"select count(*) from {table}")).scalar() >= 1
    with _db(app_engine_t, company_id=w["company"], user_id=None, tenant_id=w["a1"]["tenant"]) as db:
        assert db.execute(text(f"select count(*) from {table}")).scalar() == 0


@pytest.mark.parametrize("table", ["audit_log", "invitations"])
def test_tenant_context_cannot_write_audit_log_or_invitations(
    app_engine_t, two_tenants_one_company, table
):
    w = two_tenants_one_company
    sql = {
        "audit_log": "insert into audit_log (company_id, action) values (:c, 'forged')",
        "invitations": ("insert into invitations (company_id, email, full_name, role, "
                        "token_hash, expires_at) values (:c, 'e@x.com', 'E', 'company_admin', "
                        "'h-forged', now() + interval '1 day')"),
    }[table]
    with _db(app_engine_t, company_id=w["company"], user_id=None, tenant_id=w["a1"]["tenant"]) as db:
        with pytest.raises(DBAPIError) as ei:
            db.execute(text(sql), {"c": w["company"]})
        assert isinstance(ei.value.orig, psycopg.errors.InsufficientPrivilege)


def test_ledger_entries_are_append_only(app_engine_t, owner_engine, two_tenants):
    """The app role inserts ledger entries but never updates them (0012)."""
    a = two_tenants["a"]
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        with pytest.raises(DBAPIError) as ei:
            db.execute(text("update ledger_entries set amount = 0 where id = :i"),
                       {"i": a["ledger_entry"]})
        assert isinstance(ei.value.orig, psycopg.errors.InsufficientPrivilege)
    with owner_engine.connect() as c:
        privs = set(c.execute(text(
            "select privilege_type from information_schema.role_table_grants "
            "where grantee = 'tenms_app' and table_name = 'ledger_entries'")).scalars())
    assert privs == {"SELECT", "INSERT", "DELETE"}  # DELETE: import rollback only (0008)


def test_tenant_sees_readings_only_within_their_tenancies(
    app_engine_t, owner_engine, two_tenants_one_company
):
    """Readings are visible from the tenancy's opening reading (latest on or before start)
    through end_date, also for a past tenancy; not before or after."""
    w = two_tenants_one_company
    cid, a1, a2 = w["company"], w["a1"], w["a2"]
    with owner_engine.begin() as c:
        # A1 used to rent the unit A2 occupies now (since 2026-11-01).
        c.execute(
            text("insert into tenancies (company_id, tenant_id, unit_id, start_date, end_date, "
                 "monthly_rent, account_number, status) values (:c, :t, :u, '2025-01-10', "
                 "'2025-06-30', 100, 'OLD-A1', 'ended')"),
            {"c": cid, "t": a1["tenant"], "u": a2["unit"]},
        )
        r = {
            d: _ins(
                c,
                "insert into meter_readings (company_id, unit_id, reading_date, value) "
                "values (:c, :u, :d, 1)",
                c=cid, u=a2["unit"], d=d,
            )
            for d in ("2024-11-01", "2024-12-31", "2025-03-01", "2025-07-15")
        }
    with _db(app_engine_t, company_id=cid, user_id=None, tenant_id=a1["tenant"]) as db:
        ids = set(db.execute(text("select id from meter_readings")).scalars())
    # opening reading (2024-12-31) and in-tenancy reading; not older, not after move-out
    assert ids == {a1["meter_reading"], r["2024-12-31"], r["2025-03-01"]}
    with _db(app_engine_t, company_id=cid, user_id=None, tenant_id=a2["tenant"]) as db:
        ids = set(db.execute(text("select id from meter_readings")).scalars())
    # A2 moved in 2026-11-01 (opening reading that day): none of A1's era readings
    assert ids == {a2["meter_reading"]}


def test_unit_reading_floor_is_scoped_to_current_company(app_engine_t, two_tenants):
    a, b = two_tenants["a"], two_tenants["b"]
    q = text("select unit_reading_floor(:u, '2026-12-31')")
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        assert db.execute(q, {"u": b["unit"]}).scalar() is None
        assert str(db.execute(q, {"u": a["unit"]}).scalar()) == "2026-11-01"


@pytest.mark.parametrize(
    "sql",
    [
        (
            "insert into ledger_entries (company_id, tenancy_id, entry_date, entry_type, "
            "category, amount) values (:c, :other, '2026-12-01', 'adjustment', 'other', -1)"
        ),
        (
            "insert into payments (company_id, tenancy_id, amount, paid_at, method, source, "
            "status) values (:c, :other, 1, now(), 'cash', 'manual', 'matched')"
        ),
    ],
    ids=["ledger_entries", "payments"],
)
def test_tenant_context_cannot_insert_for_other_tenant(
    app_engine_t, two_tenants_one_company, sql
):
    w = two_tenants_one_company
    with _db(app_engine_t, company_id=w["company"], user_id=None, tenant_id=w["a1"]["tenant"]) as db:
        with pytest.raises(DBAPIError) as ei:
            db.execute(text(sql), {"c": w["company"], "other": w["a2"]["tenancy"]})
        assert isinstance(ei.value.orig, psycopg.errors.InsufficientPrivilege)


@pytest.mark.parametrize(
    "sql",
    [
        (
            "insert into payments (company_id, tenancy_id, invoice_id, amount, paid_at, method, "
            "source, status) values (:c, :t1, :i2, 1, now(), 'cash', 'manual', 'matched')"
        ),
        (
            "insert into ledger_entries (company_id, tenancy_id, entry_date, entry_type, "
            "category, amount, invoice_id) values (:c, :t1, '2026-12-01', 'charge', 'rent', 1, "
            ":i2)"
        ),
        (
            "insert into ledger_entries (company_id, tenancy_id, entry_date, entry_type, "
            "category, amount, payment_id) values (:c, :t1, '2026-12-01', 'payment', "
            "'payment', -1, :p2)"
        ),
    ],
    ids=["payment_invoice", "ledger_invoice", "ledger_payment"],
)
def test_links_must_belong_to_same_tenancy(app_engine_t, two_tenants_one_company, sql):
    w = two_tenants_one_company
    with _db(app_engine_t, company_id=w["company"], user_id=None) as db:
        with pytest.raises(DBAPIError) as ei:
            db.execute(
                text(sql),
                {"c": w["company"], "t1": w["a1"]["tenancy"], "i2": w["a2"]["invoice"],
                 "p2": w["a2"]["payment"]},
            )
        assert isinstance(ei.value.orig, psycopg.errors.ForeignKeyViolation)


def test_account_number_unique_ignoring_case(app_engine_t, two_tenants):
    a = two_tenants["a"]
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        with pytest.raises(DBAPIError) as ei:
            db.execute(
                text("insert into tenancies (company_id, tenant_id, unit_id, start_date, "
                     "monthly_rent, account_number, status) values (:c, :t, :u, '2026-11-01', "
                     "1, 'acc-a', 'ended')"),
                {"c": a["company"], "t": a["tenant"], "u": a["unit"]},
            )
        assert isinstance(ei.value.orig, psycopg.errors.UniqueViolation)


def test_tenant_context_in_other_company_sees_nothing(app_engine_t, two_tenants):
    a, b = two_tenants["a"], two_tenants["b"]
    with _db(app_engine_t, company_id=a["company"], user_id=None, tenant_id=b["tenant"]) as db:
        for table in TENANT_OWNED:
            assert db.execute(text(f"select count(*) from {table}")).scalar() == 0, table


# DELETE granted, but only on rows a committed import of the company lists (import rollback,
# migration 0008); and the plain grants for draft editing.
IMPORT_DELETABLE = {"properties": "property", "units": "unit", "tenants": "tenant",
                    "tenancies": "tenancy", "meter_readings": "meter_reading",
                    "ledger_entries": "ledger_entry"}
DRAFT_DELETABLE = ("tenancy_charges", "invoice_lines", "move_out_charges", "tenancy_documents")


@pytest.mark.parametrize(
    ("table", "allowed"),
    [(t, "draft") for t in DRAFT_DELETABLE]
    + [(t, "import") for t in IMPORT_DELETABLE]
    + [(t, None) for t in [*OPERATIONS_TABLES, "imports", "memberships", "invitations",
                           "audit_log", "maintenance_requests"]
       if t not in (*DRAFT_DELETABLE, *IMPORT_DELETABLE)],
)
def test_delete_granted_only_on_draft_editable_tables(app_engine_t, two_tenants, table, allowed):
    a = two_tenants["a"]
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        if allowed == "draft":
            assert db.execute(text(f"delete from {table}")).rowcount == 1
        elif allowed == "import":  # rows no committed import lists: nothing deleted
            assert db.execute(text(f"delete from {table}")).rowcount == 0
        else:
            with pytest.raises(DBAPIError) as ei:
                db.execute(text(f"delete from {table}"))
            assert isinstance(ei.value.orig, psycopg.errors.InsufficientPrivilege)


def _untouched_rows(c, a) -> dict:
    """Owner-side: a tenancy with no invoice or payment, with an opening-balance entry."""
    unit = _ins(c, "insert into units (company_id, property_id, label, unit_type, default_rent) "
                   "values (:c, :p, 'IMP-1', 'shop', 1)", c=a["company"], p=a["property"])
    tenancy = _ins(c, "insert into tenancies (company_id, tenant_id, unit_id, start_date, "
                      "monthly_rent, account_number) values (:c, :t, :u, '2026-01-01', 1, 'IMP-1')",
                   c=a["company"], t=a["tenant"], u=unit)
    entry = _ins(c, "insert into ledger_entries (company_id, tenancy_id, entry_date, entry_type, "
                    "category, amount) values (:c, :t, '2026-11-16', 'opening_balance', "
                    "'opening_balance', 10)", c=a["company"], t=tenancy)
    return {"tenancy": tenancy, "ledger_entry": entry}


def _list_in_import(c, import_id: int, status: str, table: str, row_id: int) -> None:
    """Owner-side (the imports_guard trigger trusts the owner): set an import's state."""
    c.execute(text("update imports set status = :s, created_ids = jsonb_build_object("
                   "cast(:t as text), jsonb_build_array(cast(:i as bigint))) where id = :imp"),
              {"s": status, "t": table, "i": row_id, "imp": import_id})


@pytest.mark.parametrize("table", sorted(IMPORT_DELETABLE))
def test_import_rollback_deletes_only_listed_rows_of_committed_imports(
    app_engine_t, owner_engine, two_tenants, table
):
    """A row is deletable only while a *committed* import of the current company lists it
    (and, for ledger entries and tenancies, while no invoice or payment exists for the
    tenancy: those are tested on an untouched tenancy, see the next test)."""
    a, b = two_tenants["a"], two_tenants["b"]
    with owner_engine.begin() as c:
        target = _untouched_rows(c, a) if table in ("ledger_entries", "tenancies") else {}
    row_id = target.get(IMPORT_DELETABLE[table], a[IMPORT_DELETABLE[table]])
    # B's committed import lists A's row: not A's import, so A cannot delete through it
    with owner_engine.begin() as c:
        _list_in_import(c, b["import"], "committed", table, row_id)
    q = text(f"delete from {table} where id = :i")
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        assert db.execute(q, {"i": row_id}).rowcount == 0
    for status, deletable in (("preview", False), ("rolled_back", False), ("committed", True)):
        with owner_engine.begin() as c:
            _list_in_import(c, a["import"], status, table, row_id)
        with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
            try:
                n = db.execute(q, {"i": row_id}).rowcount
            except DBAPIError as e:  # listed and allowed, but rows still reference it
                assert deletable and isinstance(e.orig, psycopg.errors.ForeignKeyViolation)
                n = 1
            db.rollback()
        assert (n == 1) == deletable, status


@pytest.mark.parametrize("kind", ["invoice", "payment"])
@pytest.mark.parametrize("table", ["ledger_entries", "tenancies"])
def test_imported_rows_of_a_touched_tenancy_cannot_be_deleted(
    app_engine_t, owner_engine, two_tenants, table, kind
):
    """Once an invoice or payment exists for the tenancy, a listed row stays (0 rows)."""
    a = two_tenants["a"]
    with owner_engine.begin() as c:
        rows = _untouched_rows(c, a)
        key = IMPORT_DELETABLE[table]
        _list_in_import(c, a["import"], "committed", table, rows[key])
        if kind == "invoice":
            c.execute(text("insert into invoices (company_id, tenancy_id, kind, period) "
                           "values (:c, :t, 'monthly', '2026-12-01')"),
                      {"c": a["company"], "t": rows["tenancy"]})
        else:
            c.execute(text("insert into payments (company_id, tenancy_id, amount, paid_at, "
                           "method, source, status) values (:c, :t, 1, now(), 'cash', 'manual', "
                           "'matched')"), {"c": a["company"], "t": rows["tenancy"]})
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        assert db.execute(text(f"delete from {table} where id = :i"),
                          {"i": rows[key]}).rowcount == 0


def _guard_fails(db, sql: str, **params) -> None:
    """The statement is refused by imports_guard (in a savepoint: the RLS context stays)."""
    with pytest.raises(DBAPIError) as ei, db.begin_nested():
        db.execute(text(sql), params)
    assert isinstance(ei.value.orig, psycopg.errors.CheckViolation), ei.value


def test_imports_state_machine_cannot_be_forged(app_engine_t, owner_engine, two_tenants):
    """The app role cannot widen what rollback may delete by editing an import."""
    a = two_tenants["a"]
    ctx = {"company_id": a["company"], "user_id": None}
    imp = a["import"]  # a preview
    forged = ("update imports set status = 'committed', committed_at = now(), "
              "created_ids = jsonb_build_object('ledger_entries', jsonb_build_array("
              "cast(:e as bigint))) where id = :imp")
    with _db(app_engine_t, **ctx) as db:
        # commit listing an older row (a payment-era ledger entry) → refused
        _guard_fails(db, forged, e=a["ledger_entry"], imp=imp)
        # new imports must be empty previews
        _guard_fails(db, "insert into imports (company_id, filename, status) "
                         "values (:c, 'x', 'committed')", c=a["company"])
        _guard_fails(db, "insert into imports (company_id, filename, created_ids) values "
                         "(:c, 'x', '{\"ledger_entries\": [1]}')", c=a["company"])
        # a preview cannot gain created ids or skip to rolled_back
        _guard_fails(db, "update imports set created_ids = '{\"tenancies\": [1]}' "
                         "where id = :imp", imp=imp)
        _guard_fails(db, "update imports set status = 'rolled_back', rolled_back_at = now() "
                         "where id = :imp", imp=imp)
        # a commit listing rows inserted in the same transaction (savepoints too) is accepted
        pid = db.execute(text("insert into properties (company_id, name) values (:c, 'Fresh') "
                              "returning id"), {"c": a["company"]}).scalar_one()
        with db.begin_nested():
            uid = db.execute(text("insert into units (company_id, property_id, label, "
                                  "unit_type, default_rent) values (:c, :p, 'F1', 'shop', 1) "
                                  "returning id"), {"c": a["company"], "p": pid}).scalar_one()
        db.execute(text("update imports set status = 'committed', committed_at = now(), "
                        "created_ids = jsonb_build_object('properties', jsonb_build_array("
                        "cast(:p as bigint)), 'units', jsonb_build_array(cast(:u as bigint))) "
                        "where id = :imp"), {"p": pid, "u": uid, "imp": imp})
        db.commit()
    with _db(app_engine_t, **ctx) as db:
        # committed: created_ids, rows, company and status are frozen (no way back)
        _guard_fails(db, "update imports set created_ids = jsonb_build_object('ledger_entries', "
                         "jsonb_build_array(cast(:e as bigint))) where id = :imp",
                     e=a["ledger_entry"], imp=imp)
        _guard_fails(db, "update imports set rows = '[{\"line\": 9}]' where id = :imp", imp=imp)
        _guard_fails(db, "update imports set status = 'preview', committed_at = null "
                         "where id = :imp", imp=imp)
        _guard_fails(db, "update imports set filename = 'y' where id = :imp", imp=imp)
        db.execute(text("update imports set status = 'rolled_back', rolled_back_at = now() "
                        "where id = :imp"), {"imp": imp})
        db.commit()
    with _db(app_engine_t, **ctx) as db:
        _guard_fails(db, "update imports set status = 'committed', rolled_back_at = null "
                         "where id = :imp", imp=imp)


STAMPED_TABLES = ["properties", "units", "tenants", "tenancies", "tenancy_charges",
                  "meter_readings", "ledger_entries"]


def test_laundered_old_row_cannot_be_listed_at_commit(app_engine_t, two_tenants):
    """A no-op UPDATE rewrites xmin but not created_xact: the old row still cannot be listed."""
    a = two_tenants["a"]
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        # (ledger_entries cannot be updated by the app role at all: append-only, 0012)
        for table, key in (("units", "unit"), ("tenancies", "tenancy")):
            db.execute(text(f"update {table} set created_at = created_at where id = :i"),
                       {"i": a[key]})
            _guard_fails(db, "update imports set status = 'committed', committed_at = now(), "
                             "created_ids = jsonb_build_object(cast(:t as text), "
                             "jsonb_build_array(cast(:i as bigint))) where id = :imp",
                         t=table, i=a[key], imp=a["import"])


def test_created_xact_cannot_be_supplied_or_changed(app_engine_t, two_tenants):
    a = two_tenants["a"]
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        cur = db.execute(text("select pg_current_xact_id()::text")).scalar_one()
        pid = db.execute(text("insert into properties (company_id, name, created_xact) values "
                              "(:c, 'Stamp', '1'::xid8) returning id"),
                         {"c": a["company"]}).scalar_one()
        stamp = "select created_xact::text from properties where id = :i"
        assert db.execute(text(stamp), {"i": pid}).scalar_one() == cur  # overridden
        with db.begin_nested():  # the top-level id, also inside a savepoint
            uid = db.execute(text("insert into units (company_id, property_id, label, unit_type, "
                                  "default_rent) values (:c, :p, 'S1', 'shop', 1) returning id"),
                             {"c": a["company"], "p": pid}).scalar_one()
        assert db.execute(text("select created_xact::text from units where id = :i"),
                          {"i": uid}).scalar_one() == cur
        db.execute(text("update properties set created_xact = null where id = :i"), {"i": pid})
        assert db.execute(text(stamp), {"i": pid}).scalar_one() == cur  # kept on update
        # a row created by another transaction cannot be re-stamped as current
        db.execute(text("update units set created_xact = pg_current_xact_id() where id = :i"),
                   {"i": a["unit"]})
        assert db.execute(text("select created_xact::text from units where id = :i"),
                          {"i": a["unit"]}).scalar_one() != cur


def test_import_guards_are_installed_and_enabled(owner_engine):
    with owner_engine.connect() as c:
        triggers = dict(c.execute(text(
            "select tgrelid::regclass::text || '.' || tgname, tgenabled from pg_trigger "
            "where not tgisinternal")).all())
        policies = set(c.execute(text(
            "select tablename || '.' || policyname from pg_policies where schemaname = 'public' "
            "and permissive = 'RESTRICTIVE' and cmd = 'DELETE'")).scalars())
        owners = set(c.execute(text(
            "select tableowner from pg_tables where tablename = any(:t)"),
            {"t": [*STAMPED_TABLES, "imports"]}).scalars())
    assert triggers["imports.imports_guard"] == "O"  # enabled (origin and local)
    for t in STAMPED_TABLES:
        assert triggers[f"{t}.{t}_created_xact"] == "O", t
    assert {f"{t}.{t}_delete_imported" for t in IMPORT_DELETABLE} <= policies
    assert {"ledger_entries.ledger_entries_delete_untouched",
            "tenancies.tenancies_delete_untouched"} <= policies
    assert "tenms_app" not in owners  # the app role cannot drop or disable them


@pytest.mark.parametrize("target", ["other_tenancy", "common_area"])
def test_tenant_context_cannot_file_request_outside_own_tenancy(
    app_engine_t, two_tenants_one_company, target
):
    """Portal inserts into maintenance_requests must name one of the tenant's tenancies (0013):
    not another tenant's, and not a common area (no tenancy, staff only)."""
    w = two_tenants_one_company
    a2 = w["a2"]
    tenancy = a2["tenancy"] if target == "other_tenancy" else None
    with _db(app_engine_t, company_id=w["company"], user_id=None, tenant_id=w["a1"]["tenant"]) as db:
        prop = db.execute(text("select property_id from units where id = :u"),
                          {"u": a2["unit"]}).scalar_one()
        with pytest.raises(DBAPIError) as ei:
            db.execute(text(
                "insert into maintenance_requests (company_id, property_id, unit_id, tenancy_id, "
                "kind, category, title, description) values (:c, :p, :u, :t, 'complaint', "
                "'noise', 'x', '')"),
                {"c": w["company"], "p": prop, "u": a2["unit"], "t": tenancy})
        assert isinstance(ei.value.orig, psycopg.errors.InsufficientPrivilege)


def test_email_outbox_is_insert_only_for_own_company_or_none(app_engine_t, owner_engine,
                                                             two_tenants):
    a, b = two_tenants["a"], two_tenants["b"]
    ins = ("insert into email_outbox (id, company_id, to_addr, subject, body_enc) values "
           "(nextval(pg_get_serial_sequence('email_outbox', 'id')), :c, 'x@x.com', 'S', 'B')")
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        db.execute(text(ins), {"c": a["company"]})
        db.execute(text(ins), {"c": None})  # e.g. password reset: no company
        db.commit()
    with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
        with pytest.raises(DBAPIError) as ei:
            db.execute(text(ins), {"c": b["company"]})
        assert isinstance(ei.value.orig, psycopg.errors.InsufficientPrivilege)  # RLS check
    for sql in ("select * from email_outbox", "update email_outbox set status = 'sent'",
                "delete from email_outbox"):
        with _db(app_engine_t, company_id=a["company"], user_id=None) as db:
            with pytest.raises(DBAPIError) as ei:
                db.execute(text(sql))
            assert isinstance(ei.value.orig, psycopg.errors.InsufficientPrivilege), sql
    with owner_engine.connect() as c:
        rows = c.execute(text("select company_id from email_outbox order by id")).scalars()
        assert list(rows) == [a["company"], None]
