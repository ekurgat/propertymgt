"""maintenance_requests: internet category, emailing the responsible person, office updates

- `category` gains 'internet'.
- `assigned_email` is the responsible person's email address (beside the free-text
  `assigned_to`); `assignee_notified_at` is when staff last emailed them the request.
- `office_updated_at` is when the office last did something on the request (logged it for
  the tenant, or changed it); `tenant_seen_at` is when the tenant last opened their requests.
  A request is "unseen" in the portal while office_updated_at is later than tenant_seen_at
  (the small number on the tenant's Requests tab).

Revision ID: 0025
Revises: 0024
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

OLD = "'plumbing', 'electrical', 'water', 'security', 'cleaning', 'structural', 'noise', 'other'"
NEW = OLD.replace("'water',", "'water', 'internet',")


def upgrade() -> None:
    op.execute(f"""
        ALTER TABLE maintenance_requests
            DROP CONSTRAINT maintenance_requests_category_check,
            ADD CONSTRAINT maintenance_requests_category_check CHECK (category IN ({NEW})),
            ADD COLUMN assigned_email text,
            ADD COLUMN assignee_notified_at timestamptz,
            ADD COLUMN office_updated_at timestamptz,
            ADD COLUMN tenant_seen_at timestamptz;
    """)


def downgrade() -> None:
    op.execute(f"""
        UPDATE maintenance_requests SET category = 'other' WHERE category = 'internet';
        ALTER TABLE maintenance_requests
            DROP CONSTRAINT maintenance_requests_category_check,
            ADD CONSTRAINT maintenance_requests_category_check CHECK (category IN ({OLD})),
            DROP COLUMN assigned_email,
            DROP COLUMN assignee_notified_at,
            DROP COLUMN office_updated_at,
            DROP COLUMN tenant_seen_at;
    """)
