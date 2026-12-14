"""stored_files: uploaded files kept in the database (STORAGE_BACKEND=db)

For hosts without a persistent disk. `key` is what the disk backend uses as the path under
storage_dir (logos/<company_id>.<ext>, documents/<company_id>/<random>.<ext>). Unused while
STORAGE_BACKEND=disk.

Only tenms_platform may touch the table (app/storage.py): RLS is on with no policy and
tenms_app has no grant, so a company session cannot read another company's file by key.

Revision ID: 0026
Revises: 0025
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

SCHEMA = """
CREATE TABLE stored_files (
    key text PRIMARY KEY CHECK (char_length(key) BETWEEN 1 AND 500),
    data bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE stored_files ENABLE ROW LEVEL SECURITY;

GRANT SELECT, INSERT, UPDATE, DELETE ON stored_files TO tenms_platform;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS stored_files")
