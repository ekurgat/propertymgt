"""Payroll review fixes: payslip emails survive line deletion, net-pay rounding items, and the
app role can see which payroll lines already have a payslip email queued.

- email_outbox.payroll_line_id becomes ON DELETE SET NULL: refreshing a reopened run may delete
  the line of an employee who is no longer eligible, and an already-emailed payslip must not
  block that (the row keeps its address, subject and status; only the link is cleared).
- payroll_line_items.source gains 'rounding': the "Rounding" item that brings each line's net
  pay to a whole shilling.
- tenms_app may SELECT (id, company_id, payroll_line_id, status) of its own company's payslip
  emails, so "Email payslips" can skip lines already emailed. A partial index serves that
  lookup and the ON DELETE SET NULL.

All changes are catalogue-only or touch small tables; safe on live data.

Revision ID: 0029
Revises: 0028
"""

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
ALTER TABLE email_outbox DROP CONSTRAINT email_outbox_payroll_line_id_fkey;
ALTER TABLE email_outbox ADD CONSTRAINT email_outbox_payroll_line_id_fkey
    FOREIGN KEY (payroll_line_id) REFERENCES payroll_lines(id) ON DELETE SET NULL;
CREATE INDEX ix_email_outbox_payroll_line ON email_outbox (payroll_line_id)
    WHERE payroll_line_id IS NOT NULL;

CREATE POLICY email_outbox_payslip_select ON email_outbox FOR SELECT
    USING (payroll_line_id IS NOT NULL AND company_id = app_company_id());
GRANT SELECT (id, company_id, payroll_line_id, status) ON email_outbox TO tenms_app;

ALTER TABLE payroll_line_items DROP CONSTRAINT payroll_line_items_source_check;
ALTER TABLE payroll_line_items ADD CONSTRAINT payroll_line_items_source_check
    CHECK (source IN ('basic', 'recurring', 'loan', 'advance', 'manual', 'statutory',
                      'rounding'));
""")


def downgrade() -> None:
    # Rounding items stay as manual items, so stored net pay still adds up.
    op.execute("""
UPDATE payroll_line_items SET source = 'manual' WHERE source = 'rounding';
ALTER TABLE payroll_line_items DROP CONSTRAINT payroll_line_items_source_check;
ALTER TABLE payroll_line_items ADD CONSTRAINT payroll_line_items_source_check
    CHECK (source IN ('basic', 'recurring', 'loan', 'advance', 'manual', 'statutory'));

REVOKE SELECT (id, company_id, payroll_line_id, status) ON email_outbox FROM tenms_app;
DROP POLICY email_outbox_payslip_select ON email_outbox;

DROP INDEX ix_email_outbox_payroll_line;
ALTER TABLE email_outbox DROP CONSTRAINT email_outbox_payroll_line_id_fkey;
ALTER TABLE email_outbox ADD CONSTRAINT email_outbox_payroll_line_id_fkey
    FOREIGN KEY (payroll_line_id) REFERENCES payroll_lines(id);
""")
