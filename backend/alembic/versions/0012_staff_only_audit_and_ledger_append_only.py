"""staff-only audit log and invitations; append-only ledger; invitation_lookup search_path

1. audit_log and invitations get a RESTRICTIVE policy `app_tenant_id() IS NULL`: in a portal
   (tenant) context they are invisible and cannot be written, like the other staff-only
   tables (0002). Their permissive policies (0001) only check the company. The portal reads
   neither; invitation acceptance runs with no tenant context and token lookups go through
   the SECURITY DEFINER `invitation_lookup`.
2. `invitation_lookup` (0001) is recreated with `search_path = public, pg_temp` (like
   `unit_reading_floor` and `daraja_company_for_token`), so a temporary object can never
   shadow the tables it reads.
3. The ledger is append-only for the app role: UPDATE on ledger_entries is revoked (mistakes
   are corrected with new entries — reversal, void, adjustment — never by editing one).
   Nothing in the app updates or row-locks ledger entries.

Revision ID: 0012
Revises: 0011
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

STAFF_ONLY = ("audit_log", "invitations")

LOOKUP = """
CREATE OR REPLACE FUNCTION invitation_lookup(p_token_hash text)
RETURNS TABLE (id bigint, company_id bigint, company_name text, email text,
               full_name text, role text, expires_at timestamptz, accepted_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = {search_path} AS
$$
    SELECT i.id, i.company_id, c.name, i.email, i.full_name, i.role,
           i.expires_at, i.accepted_at
    FROM invitations i JOIN companies c ON c.id = i.company_id
    WHERE i.token_hash = p_token_hash
$$;
REVOKE ALL ON FUNCTION invitation_lookup(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION invitation_lookup(text) TO tenms_app;
"""


def upgrade() -> None:
    for t in STAFF_ONLY:
        op.execute(f"CREATE POLICY {t}_staff_only ON {t} AS RESTRICTIVE FOR ALL "
                   "USING (app_tenant_id() IS NULL) WITH CHECK (app_tenant_id() IS NULL)")
    op.execute(LOOKUP.format(search_path="public, pg_temp"))
    op.execute("REVOKE UPDATE ON ledger_entries FROM tenms_app")


def downgrade() -> None:
    op.execute("GRANT UPDATE ON ledger_entries TO tenms_app")
    op.execute(LOOKUP.format(search_path="public"))
    for t in STAFF_ONLY:
        op.execute(f"DROP POLICY IF EXISTS {t}_staff_only ON {t}")
