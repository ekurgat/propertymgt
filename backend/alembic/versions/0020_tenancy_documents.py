"""tenancy documents: the optional tenancy agreement attached to a tenancy

`tenancy_documents` holds one current file per (tenancy, kind); only kind 'agreement' for now.
The file itself lives on disk at `storage_dir/<storage_key>` (documents/<company_id>/<random>.<ext>);
replacing updates the row and removes the old file after commit. Staff-only (RESTRICTIVE
`app_tenant_id() IS NULL`, like 0015). DELETE is granted: Remove deletes the row.

Revision ID: 0020
Revises: 0019
"""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

SCHEMA = """
CREATE TABLE tenancy_documents (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    tenancy_id bigint NOT NULL,
    kind text NOT NULL CHECK (kind IN ('agreement')),
    filename text NOT NULL CHECK (char_length(filename) BETWEEN 1 AND 255),
    content_type text NOT NULL
        CHECK (content_type IN ('application/pdf', 'image/png', 'image/jpeg')),
    size integer NOT NULL CHECK (size > 0),
    storage_key text NOT NULL UNIQUE,
    uploaded_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenancy_id, company_id) REFERENCES tenancies (id, company_id),
    UNIQUE (tenancy_id, kind)
);

ALTER TABLE tenancy_documents ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenancy_documents_all ON tenancy_documents FOR ALL
    USING (company_id = app_company_id()) WITH CHECK (company_id = app_company_id());
CREATE POLICY tenancy_documents_staff_only ON tenancy_documents AS RESTRICTIVE FOR ALL
    USING (app_tenant_id() IS NULL) WITH CHECK (app_tenant_id() IS NULL);

GRANT SELECT, INSERT, UPDATE, DELETE ON tenancy_documents TO tenms_app;
GRANT SELECT ON tenancy_documents TO tenms_platform;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS tenancy_documents")
