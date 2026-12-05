"""invoices.closed_by_invoice_id (void re-opens what an invoice closed); drafts can be voided

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
ALTER TABLE invoices
    ADD COLUMN closed_by_invoice_id bigint,
    ADD CONSTRAINT fk_invoices_closed_by FOREIGN KEY (closed_by_invoice_id, tenancy_id, company_id)
        REFERENCES invoices (id, tenancy_id, company_id);
CREATE INDEX ix_invoices_closed_by_invoice_id ON invoices (closed_by_invoice_id);
-- a draft voided before issue (e.g. its tenancy ended) never gets a number
ALTER TABLE invoices DROP CONSTRAINT ck_invoices_issued_has_number,
    ADD CONSTRAINT ck_invoices_issued_has_number CHECK (
        status = 'draft' OR number IS NOT NULL OR (status = 'void' AND issued_at IS NULL));
-- backfill from the invoice.issued audit rows (closed_invoice_ids)
UPDATE invoices c SET closed_by_invoice_id = a.entity_id
FROM audit_log a, jsonb_array_elements_text(a.data -> 'closed_invoice_ids') AS x(id)
WHERE a.action = 'invoice.issued' AND a.entity_type = 'invoice' AND x.id::bigint = c.id
  AND c.status = 'closed';
"""
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE invoices DROP CONSTRAINT ck_invoices_issued_has_number, "
        "ADD CONSTRAINT ck_invoices_issued_has_number CHECK (status = 'draft' OR number IS NOT NULL)"
    )
    op.execute("DROP INDEX IF EXISTS ix_invoices_closed_by_invoice_id")
    op.execute(
        "ALTER TABLE invoices DROP CONSTRAINT IF EXISTS fk_invoices_closed_by, "
        "DROP COLUMN IF EXISTS closed_by_invoice_id"
    )
