"""let the platform role delete old email_outbox rows (the drain job's 90-day clean-up)

Revision ID: 0017
Revises: 0016
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("GRANT DELETE ON email_outbox TO tenms_platform")


def downgrade() -> None:
    op.execute("REVOKE DELETE ON email_outbox FROM tenms_platform")
