"""One login per employee: a user is linked to at most one employee in a company.

Revision ID: 0030
Revises: 0029
"""

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE UNIQUE INDEX ux_employees_user ON employees (company_id, user_id) "
               "WHERE user_id IS NOT NULL")


def downgrade() -> None:
    op.execute("DROP INDEX ux_employees_user")
