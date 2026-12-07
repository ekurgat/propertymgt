"""move-out charges: a pending list per tenancy, billed on the final invoice

`move_out_charges` holds the charges staff record against an active tenancy before it ends
(damages, cleaning, ...). `invoice_id` is NULL while pending; End tenancy turns each pending
charge into a line of the final invoice and sets it (the charge is frozen from then on).
Staff-only (RESTRICTIVE `app_tenant_id() IS NULL`, like 0015). DELETE is granted: a pending
charge may be removed (the router refuses billed ones).

Revision ID: 0019
Revises: 0018
"""

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

SCHEMA = """
CREATE TABLE move_out_charges (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    tenancy_id bigint NOT NULL,
    category text NOT NULL CHECK (category IN ('damages', 'other')),
    description text NOT NULL
        CHECK (char_length(description) BETWEEN 1 AND 200),
    amount numeric(12,2) NOT NULL CHECK (amount > 0 AND amount <= 10000000),
    invoice_id bigint,
    created_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenancy_id, company_id) REFERENCES tenancies (id, company_id),
    FOREIGN KEY (invoice_id, tenancy_id, company_id)
        REFERENCES invoices (id, tenancy_id, company_id)
);
CREATE INDEX ix_move_out_charges_tenancy ON move_out_charges (tenancy_id);
CREATE INDEX ix_move_out_charges_invoice ON move_out_charges (invoice_id);

ALTER TABLE move_out_charges ENABLE ROW LEVEL SECURITY;
CREATE POLICY move_out_charges_all ON move_out_charges FOR ALL
    USING (company_id = app_company_id()) WITH CHECK (company_id = app_company_id());
CREATE POLICY move_out_charges_staff_only ON move_out_charges AS RESTRICTIVE FOR ALL
    USING (app_tenant_id() IS NULL) WITH CHECK (app_tenant_id() IS NULL);

GRANT SELECT, INSERT, UPDATE, DELETE ON move_out_charges TO tenms_app;
GRANT SELECT ON move_out_charges TO tenms_platform;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS move_out_charges")
