"""tenants: one tenant record per portal user per company

A portal session narrows RLS to a single tenant id, so a user linked to two tenant records of
one company could only ever see one of them. Accepting an invitation that would link a second
record returns 409 tenant_already_linked.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE UNIQUE INDEX uq_tenants_company_user ON tenants (company_id, user_id) "
        "WHERE user_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_tenants_company_user")
