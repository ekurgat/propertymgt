"""Let the platform role switch the HR & Payroll module on or off per company.

Revision ID: 0028
Revises: 0027
"""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("GRANT UPDATE (hr_enabled) ON companies TO tenms_platform")


def downgrade() -> None:
    op.execute("REVOKE UPDATE (hr_enabled) ON companies FROM tenms_platform")
