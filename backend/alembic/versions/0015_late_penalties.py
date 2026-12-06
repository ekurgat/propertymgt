"""late rent penalty: company settings and the late_penalties table

`companies.late_penalty_rate` (percent, null = off) and `late_penalty_since` (the day the
rate was switched on; only months due after it are charged). `late_penalties` records one
penalty per invoice (UNIQUE invoice_id) with the ledger entry that charged it and, if waived,
the reversing entry. Staff-only (RESTRICTIVE `app_tenant_id() IS NULL`, like 0012). No
DELETE grant: a penalty is waived, never deleted.

Revision ID: 0015
Revises: 0014
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

SCHEMA = """
ALTER TABLE companies
    ADD COLUMN late_penalty_rate numeric(5,2)
        CHECK (late_penalty_rate > 0 AND late_penalty_rate <= 50),
    ADD COLUMN late_penalty_since date;

CREATE TABLE late_penalties (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    tenancy_id bigint NOT NULL,
    invoice_id bigint NOT NULL UNIQUE,
    rate numeric(5,2) NOT NULL,
    base_amount numeric(12,2) NOT NULL,
    amount numeric(12,2) NOT NULL,
    ledger_entry_id bigint REFERENCES ledger_entries(id),
    waived_at timestamptz,
    waived_by bigint REFERENCES users(id),
    waive_reason text,
    waive_entry_id bigint REFERENCES ledger_entries(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenancy_id, company_id) REFERENCES tenancies (id, company_id),
    FOREIGN KEY (invoice_id, tenancy_id, company_id)
        REFERENCES invoices (id, tenancy_id, company_id)
);
CREATE INDEX ix_late_penalties_company ON late_penalties (company_id, created_at);
CREATE INDEX ix_late_penalties_tenancy ON late_penalties (tenancy_id);

ALTER TABLE late_penalties ENABLE ROW LEVEL SECURITY;
CREATE POLICY late_penalties_all ON late_penalties FOR ALL
    USING (company_id = app_company_id()) WITH CHECK (company_id = app_company_id());
CREATE POLICY late_penalties_staff_only ON late_penalties AS RESTRICTIVE FOR ALL
    USING (app_tenant_id() IS NULL) WITH CHECK (app_tenant_id() IS NULL);

GRANT SELECT, INSERT, UPDATE ON late_penalties TO tenms_app;
GRANT SELECT ON late_penalties TO tenms_platform;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS late_penalties")
    op.execute(
        "ALTER TABLE companies DROP COLUMN late_penalty_since, DROP COLUMN late_penalty_rate"
    )
