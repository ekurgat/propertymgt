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
        set_context(db, company_id=ctx.get("company_id"), user_id=ctx.get("user_id"))
    return db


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
            db.execute(text("delete from properties"))
        assert isinstance(ei.value.orig, psycopg.errors.InsufficientPrivilege)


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
        assert {"memberships", "invitations", "audit_log", "properties", "units"} <= tables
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
            pid = c.execute(
                text("insert into properties (company_id, name) values (:c, :n) returning id"),
                {"c": cid, "n": f"P-{k}"},
            ).scalar_one()
            c.execute(
                text("insert into units (company_id, property_id, label, unit_type, default_rent) "
                     "values (:c, :p, 'U1', 'shop', 100)"),
                {"c": cid, "p": pid},
            )
            ids[k] = {"company": cid, "user": uid, "property": pid}
    return ids


@pytest.mark.parametrize("table", ["memberships", "invitations", "audit_log", "units"])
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
        "units": (
            ("insert into units (company_id, property_id, label, unit_type, default_rent) "
             "values (:b, :p, 'X', 'shop', 1)"),
            {"p": b["property"]},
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
