"""email_outbox: attach a TenMS invoice PDF

`platform_invoice_id` names the platform invoice (migration 0023) whose PDF is attached when
the email is delivered; the PDF is rendered at send time, so nothing binary is queued.

Only the platform role may set it. tenms_app's INSERT is narrowed to the columns it has always
written, so a company cannot queue an email that carries another company's invoice.

Revision ID: 0024
Revises: 0023
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE email_outbox
            ADD COLUMN platform_invoice_id bigint REFERENCES platform_invoices(id);
        REVOKE INSERT ON email_outbox FROM tenms_app;
        GRANT INSERT (id, company_id, to_addr, subject, body_enc) ON email_outbox TO tenms_app;
    """)


def downgrade() -> None:
    op.execute("""
        REVOKE INSERT (id, company_id, to_addr, subject, body_enc) ON email_outbox FROM tenms_app;
        GRANT INSERT ON email_outbox TO tenms_app;
        ALTER TABLE email_outbox DROP COLUMN platform_invoice_id;
    """)
