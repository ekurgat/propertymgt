"""invoices.covers_through: last month (1st) whose rent/recurring charges the invoice bills

Billing runs skip a tenancy already billed through the run period (e.g. a backdated move-in
that included months of already-issued runs).

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
ALTER TABLE invoices ADD COLUMN covers_through date
    CONSTRAINT ck_invoices_covers_through_first CHECK (extract(day FROM covers_through) = 1);
UPDATE invoices SET covers_through = period WHERE kind = 'monthly';
-- move-in: its start month, or the latest run already issued when it was created (it added
-- full lines for every issued run after the start month)
UPDATE invoices i SET covers_through = greatest(i.period, coalesce((
    SELECT max(br.period) FROM billing_runs br
    WHERE br.company_id = i.company_id AND br.status = 'issued' AND br.period > i.period
      AND br.issued_at < i.created_at), i.period))
WHERE i.kind = 'move_in';
"""
    )


def downgrade() -> None:
    op.execute("ALTER TABLE invoices DROP COLUMN IF EXISTS covers_through")
