"""tenants.vehicles: the tenant's vehicles as a JSON array of {reg_number, color}.

A small, tenant-owned list that is always read and written whole with the tenant, so it is a
column on `tenants` (inheriting its RLS policy and grants) rather than a separate table.

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE tenants ADD COLUMN vehicles jsonb NOT NULL DEFAULT '[]'::jsonb
            CHECK (jsonb_typeof(vehicles) = 'array' AND jsonb_array_length(vehicles) <= 10)
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE tenants DROP COLUMN vehicles")
