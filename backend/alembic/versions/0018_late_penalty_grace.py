"""late penalty grace days

`companies.late_penalty_grace_days` (0-15, default 3): how many days after the due day to
wait before charging, so payments made by the due day but recorded later (PayBill statement
imports) still count. The deadline itself is unchanged and the charge is still dated
due_on + 1.

Revision ID: 0018
Revises: 0017
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
ALTER TABLE companies ADD COLUMN late_penalty_grace_days smallint NOT NULL DEFAULT 3
    CHECK (late_penalty_grace_days BETWEEN 0 AND 15);
""")


def downgrade() -> None:
    op.execute("ALTER TABLE companies DROP COLUMN late_penalty_grace_days;")
