"""invitations.tenant_id: a tenant invitation links the tenant record by id on accept

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
ALTER TABLE invitations
    ADD COLUMN tenant_id bigint,
    ADD CONSTRAINT fk_invitations_tenant FOREIGN KEY (tenant_id, company_id)
        REFERENCES tenants (id, company_id),
    ADD CONSTRAINT ck_invitations_tenant_role CHECK (tenant_id IS NULL OR role = 'tenant');
CREATE INDEX ix_invitations_tenant_id ON invitations (tenant_id);
"""
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_invitations_tenant_id")
    op.execute(
        "ALTER TABLE invitations DROP CONSTRAINT IF EXISTS ck_invitations_tenant_role, "
        "DROP CONSTRAINT IF EXISTS fk_invitations_tenant, DROP COLUMN IF EXISTS tenant_id"
    )
