"""imports: stamp rows with the transaction that created them

0010's commit check (`xmin_is_current_xact(xmin)`) could be laundered: a no-op UPDATE of an
old row rewrites its xmin to the current transaction, after which a commit could list it in
created_ids and so open the rollback delete policy (0008) to it.

Each table rollback deletes from gets `created_xact xid8`, set by a BEFORE INSERT trigger to
`pg_current_xact_id()` (the top-level transaction, also inside savepoints; any client value is
overwritten) and kept by a BEFORE UPDATE trigger (`NEW.created_xact := OLD.created_xact`). The
triggers belong to the table owner, so the app role cannot drop or disable them. Existing
rows stay NULL, which never equals the current transaction. imports_guard now requires
`created_xact = pg_current_xact_id()` for every listed id; the xmin helper is dropped.

Revision ID: 0011
Revises: 0010
"""

import importlib.util
from pathlib import Path

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

TABLES = ("properties", "units", "tenants", "tenancies", "tenancy_charges", "meter_readings",
          "ledger_entries")

STAMP = """
CREATE FUNCTION stamp_created_xact() RETURNS trigger LANGUAGE plpgsql AS
$$
BEGIN
    IF TG_OP = 'INSERT' THEN
        NEW.created_xact := pg_current_xact_id();
    ELSE
        NEW.created_xact := OLD.created_xact;
    END IF;
    RETURN NEW;
END
$$;
""" + "".join(
    f"""
ALTER TABLE {t} ADD COLUMN created_xact xid8;
CREATE TRIGGER {t}_created_xact BEFORE INSERT OR UPDATE ON {t}
    FOR EACH ROW EXECUTE FUNCTION stamp_created_xact();
"""
    for t in TABLES
)

XMIN_CHECK = "AND xmin_is_current_xact(xmin)"
STAMP_CHECK = "AND created_xact = pg_current_xact_id()"


def _v0010():
    path = Path(__file__).with_name("0010_import_hardening.py")
    spec = importlib.util.spec_from_file_location("_mig_0010", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.SCHEMA


def _guard_sql(check: str) -> str:
    """0010's imports_guard definition, with the given row check."""
    schema = _v0010()
    start = schema.index("CREATE FUNCTION imports_guard()")
    end = schema.index("CREATE TRIGGER imports_guard")
    body = schema[start:end]
    assert XMIN_CHECK in body
    return body.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION").replace(
        XMIN_CHECK, check)


def _xmin_helper_sql() -> str:
    schema = _v0010()
    start = schema.index("CREATE FUNCTION xmin_is_current_xact")
    return schema[start:schema.index("CREATE FUNCTION imports_guard()")]


def upgrade() -> None:
    op.execute(STAMP)
    op.execute(_guard_sql(STAMP_CHECK))
    op.execute("DROP FUNCTION xmin_is_current_xact(xid)")


def downgrade() -> None:
    op.execute(_xmin_helper_sql())
    op.execute(_guard_sql(XMIN_CHECK))
    for t in TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS {t}_created_xact ON {t}")
        op.execute(f"ALTER TABLE {t} DROP COLUMN IF EXISTS created_xact")
    op.execute("DROP FUNCTION IF EXISTS stamp_created_xact()")
