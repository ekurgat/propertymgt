"""company roles: named sets of permissions for company staff

`company_roles` holds a company's staff roles. Each has a list of permission keys (the
catalogue lives in app.auth.permissions; unknown keys are ignored). Exactly one role per
company is the default ("Staff"): it applies to staff with no role assigned and cannot be
deleted. Every existing company gets it with what staff could do before this migration, so
nobody's access changes. `memberships.role_id` / `invitations.role_id` assign a role to a
company_staff member / invitation (NULL = the default role). Company admins hold every
permission and have no role. Staff-only (RESTRICTIVE `app_tenant_id() IS NULL`, like 0019).

Revision ID: 0022
Revises: 0021
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

SCHEMA = """
CREATE TABLE company_roles (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 60),
    is_default boolean NOT NULL DEFAULT false,
    permissions text[] NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, company_id)
);
CREATE UNIQUE INDEX uq_company_roles_name ON company_roles (company_id, lower(name));
CREATE UNIQUE INDEX uq_company_roles_default ON company_roles (company_id) WHERE is_default;

ALTER TABLE company_roles ENABLE ROW LEVEL SECURITY;
CREATE POLICY company_roles_all ON company_roles FOR ALL
    USING (company_id = app_company_id()) WITH CHECK (company_id = app_company_id());
CREATE POLICY company_roles_staff_only ON company_roles AS RESTRICTIVE FOR ALL
    USING (app_tenant_id() IS NULL) WITH CHECK (app_tenant_id() IS NULL);

GRANT SELECT, INSERT, UPDATE, DELETE ON company_roles TO tenms_app;
GRANT SELECT ON company_roles TO tenms_platform;

ALTER TABLE memberships
    ADD COLUMN role_id bigint,
    ADD CONSTRAINT memberships_role_fk FOREIGN KEY (role_id, company_id)
        REFERENCES company_roles (id, company_id),
    ADD CONSTRAINT memberships_role_staff_only
        CHECK (role_id IS NULL OR role = 'company_staff');
CREATE INDEX ix_memberships_role ON memberships (role_id);
ALTER TABLE invitations
    ADD COLUMN role_id bigint,
    ADD CONSTRAINT invitations_role_fk FOREIGN KEY (role_id, company_id)
        REFERENCES company_roles (id, company_id),
    ADD CONSTRAINT invitations_role_staff_only
        CHECK (role_id IS NULL OR role = 'company_staff');
CREATE INDEX ix_invitations_role ON invitations (role_id);

INSERT INTO company_roles (company_id, name, is_default, permissions)
SELECT id, 'Staff', true, ARRAY[
    'dashboard.view',
    'properties.manage',
    'tenants.view',
    'tenants.manage',
    'tenancies.end',
    'readings.view',
    'readings.manage',
    'billing.view',
    'billing.manage',
    'invoices.edit',
    'invoices.void',
    'payments.view',
    'payments.record',
    'payments.reverse',
    'maintenance.view',
    'maintenance.manage',
    'reports.view'
]
FROM companies;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE invitations DROP COLUMN IF EXISTS role_id;
        ALTER TABLE memberships DROP COLUMN IF EXISTS role_id;
        DROP TABLE IF EXISTS company_roles;
    """)
