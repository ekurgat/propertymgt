"""invoices.amount_paid_at_close: closed invoice figures never change

amount_paid is live (matched payments linked to the invoice). Reversing a payment on a closed
invoice would otherwise change its figures, so the paid amount is snapshotted on close and
invoice_totals uses it for closed invoices. Void re-opening an invoice clears it.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
ALTER TABLE invoices ADD COLUMN amount_paid_at_close numeric(12,2);
UPDATE invoices i SET amount_paid_at_close = coalesce((
    SELECT sum(p.amount) FROM payments p
    WHERE p.invoice_id = i.id AND p.status = 'matched'), 0)
WHERE i.status = 'closed';
"""
    )


def downgrade() -> None:
    op.execute("ALTER TABLE invoices DROP COLUMN IF EXISTS amount_paid_at_close")
