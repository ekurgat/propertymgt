"""daraja: resolve an M-Pesa callback token to its company

Daraja callbacks arrive with no session, so the app cannot see `daraja_configs` (RLS needs
app.company_id). This SECURITY DEFINER function reveals only the company id for an exact
callback token (unguessable, 256 bits) and is executable by tenms_app only; the rest of the
callback then runs on the app role under that company's RLS context. Mirrors
`invitation_lookup` (0001) and `unit_reading_floor` (0002).

Revision ID: 0009
Revises: 0008
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

SCHEMA = """
CREATE FUNCTION daraja_company_for_token(p_token text) RETURNS bigint
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS
$$
    SELECT company_id FROM daraja_configs WHERE callback_token = p_token
$$;
REVOKE ALL ON FUNCTION daraja_company_for_token(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION daraja_company_for_token(text) TO tenms_app;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS daraja_company_for_token(text)")
