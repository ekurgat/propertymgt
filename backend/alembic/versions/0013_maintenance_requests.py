"""maintenance_requests: complaints and maintenance requests (staff + tenant portal)

Company-scoped like the operations tables (0002): `company_id = app_company_id()`, and in a
portal (tenant) context only the rows of one of the tenant's own tenancies are visible and
insertable (`tenancy_id` of a tenancy whose tenant is `app_tenant_id()`). A request for a
common area (no unit, no tenancy) is therefore staff-only. Composite foreign keys keep the
property, unit and tenancy in the same company. No DELETE grant: requests are closed, never
deleted.

Revision ID: 0013
Revises: 0012
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

_COND = (
    "company_id = app_company_id() AND (app_tenant_id() IS NULL OR EXISTS ("
    "SELECT 1 FROM tenancies t WHERE t.id = maintenance_requests.tenancy_id "
    "AND t.tenant_id = app_tenant_id()))"
)

SCHEMA = f"""
CREATE TABLE maintenance_requests (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    property_id bigint NOT NULL,
    unit_id bigint,
    tenancy_id bigint,
    kind text NOT NULL CHECK (kind IN ('complaint', 'maintenance')),
    category text NOT NULL CHECK (category IN (
        'plumbing', 'electrical', 'water', 'security', 'cleaning', 'structural', 'noise',
        'other')),
    priority text NOT NULL DEFAULT 'normal'
        CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
    title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 120),
    description text NOT NULL CHECK (char_length(description) <= 4000),
    status text NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'in_progress', 'resolved', 'closed')),
    assigned_to text,
    resolution_note text,
    reported_by_user_id bigint REFERENCES users(id),
    reported_via text NOT NULL DEFAULT 'staff' CHECK (reported_via IN ('staff', 'portal')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    resolved_at timestamptz,
    FOREIGN KEY (property_id, company_id) REFERENCES properties (id, company_id),
    FOREIGN KEY (unit_id, company_id) REFERENCES units (id, company_id),
    FOREIGN KEY (tenancy_id, company_id) REFERENCES tenancies (id, company_id)
);
CREATE INDEX ix_maintenance_requests_company ON maintenance_requests (company_id, created_at);
CREATE INDEX ix_maintenance_requests_tenancy ON maintenance_requests (tenancy_id);

ALTER TABLE maintenance_requests ENABLE ROW LEVEL SECURITY;
CREATE POLICY maintenance_requests_all ON maintenance_requests FOR ALL
    USING ({_COND}) WITH CHECK ({_COND});

GRANT SELECT, INSERT, UPDATE ON maintenance_requests TO tenms_app;
GRANT SELECT ON maintenance_requests TO tenms_platform;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS maintenance_requests")
