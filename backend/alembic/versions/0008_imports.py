"""imports: portfolio import (spreadsheet onboarding, spec §8.6) with rollback

Rollback deletes what a committed import created. DELETE is granted on the tables it creates
rows in, but a RESTRICTIVE delete policy limits it to rows listed in `created_ids` of a
committed import of the current company, so the app still cannot delete any other row there
(e.g. a property, a tenancy or a charge/payment ledger entry). Rows with history are also kept
by the foreign keys (invoices, payments, other ledger entries reference the tenancy).

Revision ID: 0008
Revises: 0007
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

# table → key of `imports.created_ids` that lists its imported rows
IMPORTED = {
    "properties": "properties", "units": "units", "tenants": "tenants",
    "tenancies": "tenancies", "meter_readings": "meter_readings",
    "ledger_entries": "ledger_entries",
}  # fmt: skip

SCHEMA = """
CREATE TABLE imports (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    filename text NOT NULL,
    uploaded_by bigint REFERENCES users(id),
    status text NOT NULL DEFAULT 'preview'
        CHECK (status IN ('preview', 'committed', 'rolled_back')),
    rows jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_ids jsonb,
    committed_at timestamptz,
    rolled_back_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_imports_company_id ON imports (company_id, created_at);

ALTER TABLE imports ENABLE ROW LEVEL SECURITY;
-- staff-only: never visible in a portal (tenant) context
CREATE POLICY imports_all ON imports FOR ALL
    USING (company_id = app_company_id() AND app_tenant_id() IS NULL)
    WITH CHECK (company_id = app_company_id() AND app_tenant_id() IS NULL);

-- Row `row_id` is listed under `kind` in a committed import of the current company (the
-- imports policy applies: invoker rights).
CREATE FUNCTION imported_row(kind text, row_id bigint) RETURNS boolean
LANGUAGE sql STABLE AS
$$
    SELECT EXISTS (SELECT 1 FROM imports
                   WHERE status = 'committed' AND created_ids -> kind @> to_jsonb(row_id))
$$;

GRANT SELECT, INSERT, UPDATE ON imports TO tenms_app;
GRANT SELECT ON imports TO tenms_platform;
"""

POLICIES = "".join(
    f"CREATE POLICY {t}_delete_imported ON {t} AS RESTRICTIVE FOR DELETE "
    f"USING (imported_row('{k}', id));\n"
    for t, k in IMPORTED.items()
)
GRANTS = f"GRANT DELETE ON {', '.join(IMPORTED)} TO tenms_app;\n"


def upgrade() -> None:
    op.execute(SCHEMA)
    op.execute(POLICIES)
    op.execute(GRANTS)


def downgrade() -> None:
    op.execute(f"REVOKE DELETE ON {', '.join(IMPORTED)} FROM tenms_app")
    for t in IMPORTED:
        op.execute(f"DROP POLICY IF EXISTS {t}_delete_imported ON {t}")
    op.execute("DROP FUNCTION IF EXISTS imported_row(text, bigint)")
    op.execute("DROP TABLE IF EXISTS imports")
