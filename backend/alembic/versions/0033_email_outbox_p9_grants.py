"""The app role may queue and look up P9 emails

0027 limited tenms_app's INSERT on email_outbox to named columns, and 0029 its SELECT to
(id, company_id, payroll_line_id, status). The P9 link columns added in 0032 need the same:
insert them with the email, and read back which (employee, year) already has a P9 email
queued, so a second send skips it.

Revision ID: 0033
Revises: 0032
"""

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        GRANT INSERT (p9_employee_id, p9_year) ON email_outbox TO tenms_app;
        CREATE POLICY email_outbox_p9_select ON email_outbox FOR SELECT
            USING (p9_employee_id IS NOT NULL AND company_id = app_company_id());
        GRANT SELECT (p9_employee_id, p9_year) ON email_outbox TO tenms_app;
    """)


def downgrade() -> None:
    op.execute("""
        REVOKE SELECT (p9_employee_id, p9_year) ON email_outbox FROM tenms_app;
        DROP POLICY email_outbox_p9_select ON email_outbox;
        REVOKE INSERT (p9_employee_id, p9_year) ON email_outbox FROM tenms_app;
    """)
