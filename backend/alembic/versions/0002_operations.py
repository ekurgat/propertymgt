"""operations schema: tenants, tenancies, billing, payments, with tenant-level RLS

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLES = [
    "tenants", "tenancies", "tenancy_charges", "meter_readings", "billing_runs", "invoices",
    "invoice_lines", "statement_imports", "payments", "ledger_entries", "daraja_configs",
    "daraja_callbacks",
]  # fmt: skip

SCHEMA = """
CREATE FUNCTION app_tenant_id() RETURNS bigint LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.tenant_id', true), '')::bigint $$;

ALTER TABLE companies
    ADD COLUMN invoice_number_format text NOT NULL DEFAULT 'INV{n}KE',
    ADD COLUMN next_invoice_number bigint NOT NULL DEFAULT 1001,
    ADD COLUMN account_number_format text NOT NULL DEFAULT 'A{n}',
    ADD COLUMN next_account_number bigint NOT NULL DEFAULT 1001;

ALTER TABLE units ADD CONSTRAINT uq_units_id_company UNIQUE (id, company_id);

CREATE TABLE tenants (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    title text,
    full_name text NOT NULL,
    email text CHECK (email = lower(email)),
    phone text,
    id_number text,
    emergency_name text,
    emergency_phone text,
    user_id bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_tenants_id_company UNIQUE (id, company_id)
);
CREATE UNIQUE INDEX uq_tenants_company_email ON tenants (company_id, email)
    WHERE email IS NOT NULL;
CREATE INDEX ix_tenants_user_id ON tenants (user_id);

CREATE TABLE tenancies (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    tenant_id bigint NOT NULL,
    unit_id bigint NOT NULL,
    start_date date NOT NULL,
    end_date date CHECK (end_date >= start_date),
    monthly_rent numeric(12,2) NOT NULL CHECK (monthly_rent >= 0),
    deposit_amount numeric(12,2) NOT NULL DEFAULT 0 CHECK (deposit_amount >= 0),
    account_number text NOT NULL,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'ended')),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_tenancies_id_company UNIQUE (id, company_id),
    FOREIGN KEY (tenant_id, company_id) REFERENCES tenants (id, company_id),
    FOREIGN KEY (unit_id, company_id) REFERENCES units (id, company_id)
);
-- Case-insensitive: statement/Daraja matching compares account numbers ignoring case.
CREATE UNIQUE INDEX uq_tenancies_company_account ON tenancies (company_id, upper(account_number));
CREATE UNIQUE INDEX uq_tenancies_active_unit ON tenancies (unit_id) WHERE status = 'active';
CREATE INDEX ix_tenancies_tenant_id ON tenancies (tenant_id);

CREATE TABLE tenancy_charges (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    tenancy_id bigint NOT NULL,
    category text NOT NULL CHECK (category IN (
        'internet', 'service_charge', 'power', 'garbage', 'other')),
    name text NOT NULL,
    amount numeric(12,2) NOT NULL CHECK (amount >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenancy_id, company_id) REFERENCES tenancies (id, company_id)
);
CREATE INDEX ix_tenancy_charges_tenancy_id ON tenancy_charges (tenancy_id);

CREATE TABLE meter_readings (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    unit_id bigint NOT NULL,
    reading_date date NOT NULL,
    value numeric(12,2) NOT NULL CHECK (value >= 0),
    entered_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_meter_readings_unit_date UNIQUE (unit_id, reading_date),
    FOREIGN KEY (unit_id, company_id) REFERENCES units (id, company_id)
);

CREATE TABLE billing_runs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    period date NOT NULL CHECK (extract(day FROM period) = 1),
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'issued')),
    created_by bigint REFERENCES users(id),
    issued_at timestamptz,
    issued_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_billing_runs_id_company UNIQUE (id, company_id),
    CONSTRAINT uq_billing_runs_company_period UNIQUE (company_id, period)
);

CREATE TABLE invoices (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    tenancy_id bigint NOT NULL,
    billing_run_id bigint,
    kind text NOT NULL CHECK (kind IN ('move_in', 'monthly', 'final')),
    number text,
    period date NOT NULL,
    billed_on date,
    due_on date,
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'open', 'closed', 'void')),
    balance_bf numeric(12,2),
    void_reason text,
    issued_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_invoices_id_company UNIQUE (id, company_id),
    CONSTRAINT uq_invoices_id_tenancy_company UNIQUE (id, tenancy_id, company_id),
    CONSTRAINT uq_invoices_company_number UNIQUE (company_id, number),
    CONSTRAINT ck_invoices_issued_has_number CHECK (status = 'draft' OR number IS NOT NULL),
    FOREIGN KEY (tenancy_id, company_id) REFERENCES tenancies (id, company_id),
    FOREIGN KEY (billing_run_id, company_id) REFERENCES billing_runs (id, company_id)
);
CREATE INDEX ix_invoices_tenancy_id ON invoices (tenancy_id);
CREATE INDEX ix_invoices_billing_run_id ON invoices (billing_run_id);
CREATE INDEX ix_invoices_company_period ON invoices (company_id, period);

CREATE TABLE invoice_lines (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    invoice_id bigint NOT NULL,
    category text NOT NULL CHECK (category IN (
        'rent', 'water', 'power', 'internet', 'service_charge', 'garbage',
        'deposit', 'damages', 'other')),
    description text NOT NULL,
    quantity numeric(12,2),
    rate numeric(12,2),
    amount numeric(12,2) NOT NULL,
    meta jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (invoice_id, company_id) REFERENCES invoices (id, company_id)
);
CREATE INDEX ix_invoice_lines_invoice_id ON invoice_lines (invoice_id);

CREATE TABLE statement_imports (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    filename text NOT NULL,
    uploaded_by bigint REFERENCES users(id),
    status text NOT NULL DEFAULT 'preview' CHECK (status IN ('preview', 'committed')),
    rows jsonb NOT NULL DEFAULT '[]'::jsonb,
    committed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_statement_imports_id_company UNIQUE (id, company_id)
);

CREATE TABLE payments (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    tenancy_id bigint,
    invoice_id bigint,
    amount numeric(12,2) NOT NULL CHECK (amount > 0),
    paid_at timestamptz NOT NULL,
    method text NOT NULL CHECK (method IN ('mpesa', 'bank', 'cash', 'other')),
    reference text,
    account_ref text,
    payer_name text,
    payer_phone text,
    source text NOT NULL CHECK (source IN ('manual', 'statement', 'daraja', 'import')),
    status text NOT NULL CHECK (status IN ('matched', 'unmatched', 'reversed')),
    reversal_reason text,
    entered_by bigint REFERENCES users(id),
    statement_import_id bigint,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_payments_id_company UNIQUE (id, company_id),
    CONSTRAINT uq_payments_id_tenancy_company UNIQUE (id, tenancy_id, company_id),
    CONSTRAINT ck_payments_matched_has_tenancy
        CHECK (status <> 'matched' OR tenancy_id IS NOT NULL),
    FOREIGN KEY (tenancy_id, company_id) REFERENCES tenancies (id, company_id),
    FOREIGN KEY (invoice_id, company_id) REFERENCES invoices (id, company_id),
    -- the linked invoice must belong to the same tenancy (skipped while tenancy_id is null)
    FOREIGN KEY (invoice_id, tenancy_id, company_id)
        REFERENCES invoices (id, tenancy_id, company_id),
    FOREIGN KEY (statement_import_id, company_id) REFERENCES statement_imports (id, company_id)
);
CREATE UNIQUE INDEX uq_payments_company_reference ON payments (company_id, upper(reference))
    WHERE reference IS NOT NULL;
CREATE INDEX ix_payments_tenancy_id ON payments (tenancy_id);
CREATE INDEX ix_payments_invoice_id ON payments (invoice_id);
CREATE INDEX ix_payments_company_paid_at ON payments (company_id, paid_at);

CREATE TABLE ledger_entries (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    tenancy_id bigint NOT NULL,
    entry_date date NOT NULL,
    entry_type text NOT NULL CHECK (entry_type IN (
        'charge', 'payment', 'adjustment', 'refund', 'opening_balance', 'deposit_held')),
    category text NOT NULL,
    amount numeric(12,2) NOT NULL,
    description text,
    invoice_id bigint,
    payment_id bigint,
    created_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenancy_id, company_id) REFERENCES tenancies (id, company_id),
    -- linked invoice/payment must belong to the entry's tenancy
    FOREIGN KEY (invoice_id, tenancy_id, company_id)
        REFERENCES invoices (id, tenancy_id, company_id),
    FOREIGN KEY (payment_id, tenancy_id, company_id)
        REFERENCES payments (id, tenancy_id, company_id)
);
CREATE INDEX ix_ledger_entries_tenancy_id ON ledger_entries (tenancy_id, entry_date);
CREATE INDEX ix_ledger_entries_invoice_id ON ledger_entries (invoice_id);
CREATE INDEX ix_ledger_entries_payment_id ON ledger_entries (payment_id);

CREATE TABLE daraja_configs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL UNIQUE REFERENCES companies(id),
    shortcode text NOT NULL,
    consumer_key_enc text NOT NULL,
    consumer_secret_enc text NOT NULL,
    callback_token text NOT NULL UNIQUE,
    environment text NOT NULL DEFAULT 'sandbox'
        CHECK (environment IN ('sandbox', 'production')),
    registered_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE daraja_callbacks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    raw jsonb NOT NULL,
    received_at timestamptz NOT NULL DEFAULT now(),
    processed_at timestamptz,
    error text,
    payment_id bigint,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (payment_id, company_id) REFERENCES payments (id, company_id)
);
CREATE INDEX ix_daraja_callbacks_company_id ON daraja_callbacks (company_id);

-- Date of the latest reading of a unit on or before a date (a tenancy's opening reading).
-- SECURITY DEFINER because the meter_readings policy uses it and cannot query meter_readings
-- through its own policy (recursion); it reveals only a date, and only for the current company.
CREATE FUNCTION unit_reading_floor(p_unit_id bigint, p_on date) RETURNS date
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS
$$
    SELECT max(reading_date) FROM meter_readings
    WHERE unit_id = p_unit_id AND reading_date <= p_on AND company_id = app_company_id()
$$;
REVOKE ALL ON FUNCTION unit_reading_floor(bigint, date) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION unit_reading_floor(bigint, date) TO tenms_app;
"""

# Row belongs to the portal tenant in app.tenant_id. Staff requests leave app.tenant_id empty,
# so app_tenant_id() IS NULL lets them see the whole company. Subqueries read tenancies through
# its own policy, which only checks its own columns, so there is no policy recursion.
_OWN_TENANCY = (
    "EXISTS (SELECT 1 FROM tenancies t WHERE t.id = {col} AND t.tenant_id = app_tenant_id())"
)
TENANT_VISIBLE = {
    "tenants": "id = app_tenant_id()",
    "tenancies": "tenant_id = app_tenant_id()",
    "tenancy_charges": _OWN_TENANCY.format(col="tenancy_charges.tenancy_id"),
    "invoices": _OWN_TENANCY.format(col="invoices.tenancy_id"),
    "invoice_lines": (
        "EXISTS (SELECT 1 FROM invoices i JOIN tenancies t ON t.id = i.tenancy_id "
        "WHERE i.id = invoice_lines.invoice_id AND t.tenant_id = app_tenant_id())"
    ),
    "payments": _OWN_TENANCY.format(col="payments.tenancy_id"),
    "ledger_entries": _OWN_TENANCY.format(col="ledger_entries.tenancy_id"),
    # Readings of a unit within one of the tenant's tenancies on it: from the opening reading
    # (latest on or before start_date) through end_date.
    "meter_readings": (
        "EXISTS (SELECT 1 FROM tenancies t WHERE t.unit_id = meter_readings.unit_id "
        "AND t.tenant_id = app_tenant_id() "
        "AND meter_readings.reading_date >= "
        "coalesce(unit_reading_floor(t.unit_id, t.start_date), t.start_date) "
        "AND meter_readings.reading_date <= coalesce(t.end_date, 'infinity'::date))"
    ),
    # Staff-only tables: never visible in a portal (tenant) context.
    "billing_runs": "false",
    "statement_imports": "false",
    "daraja_configs": "false",
    "daraja_callbacks": "false",
}

POLICIES = ""
for _t in TABLES:
    _cond = f"company_id = app_company_id() AND (app_tenant_id() IS NULL OR {TENANT_VISIBLE[_t]})"
    POLICIES += f"""
ALTER TABLE {_t} ENABLE ROW LEVEL SECURITY;
CREATE POLICY {_t}_all ON {_t} FOR ALL USING ({_cond}) WITH CHECK ({_cond});
"""

GRANTS = f"""
GRANT SELECT, INSERT, UPDATE ON {", ".join(TABLES)} TO tenms_app;
GRANT DELETE ON tenancy_charges, invoice_lines TO tenms_app;
GRANT SELECT ON {", ".join(TABLES)} TO tenms_platform;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO tenms_app, tenms_platform;
"""


def upgrade() -> None:
    op.execute(SCHEMA)
    op.execute(POLICIES)
    op.execute(GRANTS)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS " + ", ".join(reversed(TABLES)) + " CASCADE")
    op.execute("DROP FUNCTION IF EXISTS unit_reading_floor(bigint, date)")
    op.execute("ALTER TABLE units DROP CONSTRAINT IF EXISTS uq_units_id_company")
    op.execute(
        "ALTER TABLE companies DROP COLUMN invoice_number_format, "
        "DROP COLUMN next_invoice_number, DROP COLUMN account_number_format, "
        "DROP COLUMN next_account_number"
    )
    op.execute("DROP FUNCTION IF EXISTS app_tenant_id()")
