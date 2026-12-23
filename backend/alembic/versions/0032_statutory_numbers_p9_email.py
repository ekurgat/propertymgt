"""Company statutory numbers and the P9 email link

companies gains the KRA PIN, NSSF employer number and SHA employer code printed on returns.
email_outbox gains p9_employee_id / p9_year (both set or both null): the P9 whose PDF is
attached at send time. Existing grants already cover the new columns (table-level UPDATE on
companies; the app role inserts into email_outbox).

Revision ID: 0032
Revises: 0031
"""

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE companies
            ADD COLUMN kra_pin text,
            ADD COLUMN nssf_employer_number text,
            ADD COLUMN sha_employer_code text;

        ALTER TABLE email_outbox
            ADD COLUMN p9_employee_id bigint,
            ADD COLUMN p9_year smallint,
            ADD CONSTRAINT ck_email_outbox_p9
                CHECK ((p9_employee_id IS NULL) = (p9_year IS NULL));
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE email_outbox
            DROP CONSTRAINT ck_email_outbox_p9,
            DROP COLUMN p9_employee_id, DROP COLUMN p9_year;
        ALTER TABLE companies
            DROP COLUMN kra_pin, DROP COLUMN nssf_employer_number, DROP COLUMN sha_employer_code;
    """)
