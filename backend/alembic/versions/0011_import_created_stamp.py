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

# 0010's xmin helper (restored on downgrade).
XMIN_HELPER = r"""CREATE FUNCTION xmin_is_current_xact(x xid) RETURNS boolean LANGUAGE sql STABLE AS
$$
    SELECT pg_xact_status((CASE WHEN f > c AND f >= 4294967296 THEN f - 4294967296 ELSE f END)
                          ::text::xid8) = 'in progress'
    FROM (SELECT pg_current_xact_id()::text::bigint AS c) cur,
         LATERAL (SELECT ((c >> 32) << 32) | x::text::bigint AS f) wide
$$;

"""

# 0010's imports_guard, with __ROW_CHECK__ in place of the per-row created-by-this-commit
# check (0010: XMIN_CHECK; 0011: STAMP_CHECK).
GUARD = r"""CREATE OR REPLACE FUNCTION imports_guard() RETURNS trigger LANGUAGE plpgsql AS
$$
DECLARE
    tables CONSTANT text[] := ARRAY['properties', 'units', 'tenants', 'tenancies',
                                    'tenancy_charges', 'meter_readings', 'ledger_entries'];
    k text;
    v jsonb;
    listed bigint;
    mine bigint;
BEGIN
    IF NOT pg_has_role(current_user, 'tenms_app', 'MEMBER') THEN
        RETURN NEW;  -- the owner (migrations, maintenance) is trusted
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'preview' OR coalesce(NEW.created_ids, '{}'::jsonb) <> '{}'::jsonb
           OR NEW.committed_at IS NOT NULL OR NEW.rolled_back_at IS NOT NULL THEN
            RAISE EXCEPTION 'imports: a new import must be an empty preview'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.id <> OLD.id OR NEW.company_id <> OLD.company_id OR NEW.filename <> OLD.filename
       OR NEW.uploaded_by IS DISTINCT FROM OLD.uploaded_by OR NEW.created_at <> OLD.created_at THEN
        RAISE EXCEPTION 'imports: immutable column changed' USING ERRCODE = 'check_violation';
    END IF;

    IF OLD.status = 'preview' AND NEW.status = 'preview' THEN
        IF NEW.created_ids IS DISTINCT FROM OLD.created_ids OR NEW.committed_at IS NOT NULL
           OR NEW.rolled_back_at IS NOT NULL THEN
            RAISE EXCEPTION 'imports: a preview has no created ids' USING ERRCODE = 'check_violation';
        END IF;
    ELSIF OLD.status = 'preview' AND NEW.status = 'committed' THEN
        IF NEW.rolled_back_at IS NOT NULL OR NEW.committed_at IS NULL
           OR jsonb_typeof(coalesce(NEW.created_ids, '{}'::jsonb)) <> 'object' THEN
            RAISE EXCEPTION 'imports: invalid commit' USING ERRCODE = 'check_violation';
        END IF;
        FOR k, v IN SELECT * FROM jsonb_each(coalesce(NEW.created_ids, '{}'::jsonb)) LOOP
            IF NOT k = ANY (tables) OR jsonb_typeof(v) <> 'array'
               OR EXISTS (SELECT 1 FROM jsonb_array_elements(v) e
                          WHERE jsonb_typeof(e) <> 'number') THEN
                RAISE EXCEPTION 'imports: invalid created_ids' USING ERRCODE = 'check_violation';
            END IF;
            SELECT count(DISTINCT e::text) INTO listed FROM jsonb_array_elements(v) e;
            EXECUTE format(
                'SELECT count(*) FROM %I WHERE id IN (SELECT (e)::text::bigint '
                'FROM jsonb_array_elements($1) e) __ROW_CHECK__', k)
                INTO mine USING v;
            IF mine <> listed THEN
                RAISE EXCEPTION 'imports: created_ids of % lists rows not inserted by this commit', k
                    USING ERRCODE = 'check_violation';
            END IF;
        END LOOP;
    ELSIF OLD.status = 'committed' AND NEW.status IN ('committed', 'rolled_back') THEN
        IF NEW.created_ids IS DISTINCT FROM OLD.created_ids OR NEW.rows IS DISTINCT FROM OLD.rows
           OR NEW.committed_at IS DISTINCT FROM OLD.committed_at
           OR (NEW.status = 'committed' AND NEW.rolled_back_at IS NOT NULL)
           OR (NEW.status = 'rolled_back' AND NEW.rolled_back_at IS NULL) THEN
            RAISE EXCEPTION 'imports: a committed import is frozen' USING ERRCODE = 'check_violation';
        END IF;
    ELSIF OLD.status = 'rolled_back' AND NEW.status = 'rolled_back' THEN
        IF NEW.created_ids IS DISTINCT FROM OLD.created_ids OR NEW.rows IS DISTINCT FROM OLD.rows
           OR NEW.committed_at IS DISTINCT FROM OLD.committed_at
           OR NEW.rolled_back_at IS DISTINCT FROM OLD.rolled_back_at THEN
            RAISE EXCEPTION 'imports: a rolled-back import is frozen' USING ERRCODE = 'check_violation';
        END IF;
    ELSE
        RAISE EXCEPTION 'imports: status % cannot become %', OLD.status, NEW.status
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;

"""


def _guard_sql(check: str) -> str:
    return GUARD.replace("__ROW_CHECK__", check)


def upgrade() -> None:
    op.execute(STAMP)
    op.execute(_guard_sql(STAMP_CHECK))
    op.execute("DROP FUNCTION xmin_is_current_xact(xid)")


def downgrade() -> None:
    op.execute(XMIN_HELPER)
    op.execute(_guard_sql(XMIN_CHECK))
    for t in TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS {t}_created_xact ON {t}")
        op.execute(f"ALTER TABLE {t} DROP COLUMN IF EXISTS created_xact")
    op.execute("DROP FUNCTION IF EXISTS stamp_created_xact()")
