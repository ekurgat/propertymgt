"""imports hardening: state-machine trigger, untouched-only deletes, tenancies.billed_through

1. `imports_guard` (BEFORE INSERT/UPDATE on imports) for the app role: an import is inserted
   as a `preview` with no created_ids; status moves only preview → committed → rolled_back;
   created_ids is set only on preview → committed and is immutable afterwards, and every id it
   lists must be a row inserted by the current transaction (incl. its savepoints), so the app
   cannot widen the rollback delete policy (0008) to rows that existed before. company_id,
   filename, uploaded_by and created_at never change; rows, committed_at and rolled_back_at
   are frozen once set. The table owner (migrations, maintenance) is not checked.
2. Restrictive DELETE policies: an imported ledger entry or tenancy can be deleted only while
   no invoice and no payment exists for its tenancy (the rollback rule, now also in the DB).
3. `tenancies.billed_through` (1st of a month): an imported tenancy's opening balance already
   covers every period up to the latest billing run issued at import time; runs skip a
   tenancy billed through their period (like `invoices.covers_through`, which needs an
   invoice; imports create none).

Revision ID: 0010
Revises: 0009
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

SCHEMA = r"""
ALTER TABLE tenancies ADD COLUMN billed_through date
    CONSTRAINT ck_tenancies_billed_through_first CHECK (extract(day FROM billed_through) = 1);

-- True if row version `x` (an xmin) was written by the current transaction or one of its
-- subtransactions. xmin is a 32-bit xid: widen it with the current epoch (minus one epoch if
-- it would lie in the future). Rows of other in-progress transactions are invisible to the
-- caller's snapshot, so a visible row reported "in progress" is the caller's own.
CREATE FUNCTION xmin_is_current_xact(x xid) RETURNS boolean LANGUAGE sql STABLE AS
$$
    SELECT pg_xact_status((CASE WHEN f > c AND f >= 4294967296 THEN f - 4294967296 ELSE f END)
                          ::text::xid8) = 'in progress'
    FROM (SELECT pg_current_xact_id()::text::bigint AS c) cur,
         LATERAL (SELECT ((c >> 32) << 32) | x::text::bigint AS f) wide
$$;

CREATE FUNCTION imports_guard() RETURNS trigger LANGUAGE plpgsql AS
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
                'FROM jsonb_array_elements($1) e) AND xmin_is_current_xact(xmin)', k)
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

CREATE TRIGGER imports_guard BEFORE INSERT OR UPDATE ON imports
    FOR EACH ROW EXECUTE FUNCTION imports_guard();

-- No invoice (any status) and no payment exists for the tenancy (caller's RLS applies).
CREATE FUNCTION tenancy_untouched(t bigint) RETURNS boolean LANGUAGE sql STABLE AS
$$
    SELECT NOT EXISTS (SELECT 1 FROM invoices WHERE tenancy_id = t)
       AND NOT EXISTS (SELECT 1 FROM payments WHERE tenancy_id = t)
$$;

CREATE POLICY ledger_entries_delete_untouched ON ledger_entries AS RESTRICTIVE FOR DELETE
    USING (tenancy_untouched(tenancy_id));
CREATE POLICY tenancies_delete_untouched ON tenancies AS RESTRICTIVE FOR DELETE
    USING (tenancy_untouched(id));
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenancies_delete_untouched ON tenancies")
    op.execute("DROP POLICY IF EXISTS ledger_entries_delete_untouched ON ledger_entries")
    op.execute("DROP FUNCTION IF EXISTS tenancy_untouched(bigint)")
    op.execute("DROP TRIGGER IF EXISTS imports_guard ON imports")
    op.execute("DROP FUNCTION IF EXISTS imports_guard()")
    op.execute("DROP FUNCTION IF EXISTS xmin_is_current_xact(xid)")
    op.execute("ALTER TABLE tenancies DROP COLUMN IF EXISTS billed_through")
