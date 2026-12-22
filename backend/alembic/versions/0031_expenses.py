"""Expenses: money a company spends, plus an opening cash balance for the cashflow statement

`expenses` follows the company-table pattern of 0027 (company_id, RLS, RESTRICTIVE staff-only
policy, composite FKs). maintenance_requests gains UNIQUE (id, company_id) so an expense can
point at one. tenms_app already holds table-level UPDATE on companies, so the two new columns
need no extra grant.

Revision ID: 0031
Revises: 0030
"""

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

SCHEMA = """
ALTER TABLE maintenance_requests
    ADD CONSTRAINT uq_maintenance_requests_id_company UNIQUE (id, company_id);

ALTER TABLE companies
    ADD COLUMN opening_cash_balance numeric(14,2),
    ADD COLUMN opening_cash_date date,
    ADD CONSTRAINT ck_companies_opening_cash
        CHECK ((opening_cash_balance IS NULL) = (opening_cash_date IS NULL));

CREATE TABLE expenses (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    expense_date date NOT NULL,
    category text NOT NULL CHECK (category IN (
        'repairs', 'supplies', 'utilities', 'security', 'cleaning', 'garbage', 'insurance',
        'rates_licences', 'professional_fees', 'transport', 'office', 'bank_charges', 'other',
        'statutory_remittance', 'staff_costs')),
    description text NOT NULL,
    amount numeric(12,2) NOT NULL CHECK (amount > 0),
    property_id bigint,
    unit_id bigint,
    maintenance_request_id bigint,
    payee text,
    status text NOT NULL DEFAULT 'unpaid' CHECK (status IN ('paid', 'unpaid')),
    paid_on date,
    pay_method text CHECK (pay_method IN ('cash', 'mpesa', 'bank', 'other')),
    reference text,
    receipt_key text,
    receipt_name text,
    voided_at timestamptz,
    void_reason text,
    created_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'paid') = (paid_on IS NOT NULL)),
    UNIQUE (id, company_id),
    FOREIGN KEY (property_id, company_id) REFERENCES properties (id, company_id),
    FOREIGN KEY (unit_id, company_id) REFERENCES units (id, company_id),
    FOREIGN KEY (maintenance_request_id, company_id)
        REFERENCES maintenance_requests (id, company_id)
);
CREATE INDEX ix_expenses_company_date ON expenses (company_id, expense_date);
CREATE INDEX ix_expenses_company_paid_on ON expenses (company_id, paid_on);

ALTER TABLE expenses ENABLE ROW LEVEL SECURITY;
CREATE POLICY expenses_all ON expenses FOR ALL
    USING (company_id = app_company_id()) WITH CHECK (company_id = app_company_id());
CREATE POLICY expenses_staff_only ON expenses AS RESTRICTIVE FOR ALL
    USING (app_tenant_id() IS NULL) WITH CHECK (app_tenant_id() IS NULL);
GRANT SELECT, INSERT, UPDATE, DELETE ON expenses TO tenms_app;
GRANT SELECT ON expenses TO tenms_platform;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS expenses")
    op.execute("""
        ALTER TABLE companies
            DROP CONSTRAINT ck_companies_opening_cash,
            DROP COLUMN opening_cash_balance, DROP COLUMN opening_cash_date;
        ALTER TABLE maintenance_requests DROP CONSTRAINT uq_maintenance_requests_id_company;
    """)
