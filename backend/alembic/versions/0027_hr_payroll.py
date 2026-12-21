"""HR & payroll stage 1: employees, pay history, recurring items, loans, payroll runs

Company tables follow 0019 (company_id, RLS, RESTRICTIVE staff-only policy, composite FKs).
`statutory_rates` is platform-wide: every back-office session may read it, only the platform
role writes it. The seed row is the rule set effective 2026-02-01 (to be verified before go-live).
email_outbox gains `payroll_line_id` (payslip emails); tenms_app's INSERT grant is extended.

Revision ID: 0027
Revises: 0026
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

COMPANY_TABLES = [
    "pay_grades", "employees", "employee_pay_history", "employee_recurring_items",
    "employee_loans", "employee_opening_ytd", "payroll_runs", "payroll_lines",
    "payroll_line_items", "employee_imports",
]

SCHEMA = """
ALTER TABLE companies
    ADD COLUMN hr_enabled boolean NOT NULL DEFAULT false,
    ADD COLUMN employee_number_format text NOT NULL DEFAULT 'EMP{n}',
    ADD COLUMN next_employee_number bigint NOT NULL DEFAULT 1001;

CREATE TABLE statutory_rates (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    effective_from date NOT NULL UNIQUE,
    paye_bands jsonb NOT NULL,
    personal_relief numeric(12,2) NOT NULL,
    disability_exemption numeric(12,2) NOT NULL,
    nssf_rate numeric(7,5) NOT NULL,
    nssf_lel numeric(12,2) NOT NULL,
    nssf_uel numeric(12,2) NOT NULL,
    shif_rate numeric(7,5) NOT NULL,
    shif_min numeric(12,2) NOT NULL,
    shif_cap numeric(12,2),
    levy_employee_rate numeric(7,5) NOT NULL,
    levy_employer_rate numeric(7,5) NOT NULL,
    pension_cap numeric(12,2) NOT NULL,
    insurance_relief_rate numeric(7,5) NOT NULL,
    insurance_relief_cap numeric(12,2) NOT NULL,
    nssf_deductible boolean NOT NULL DEFAULT true,
    shif_deductible boolean NOT NULL DEFAULT true,
    levy_deductible boolean NOT NULL DEFAULT true,
    notes text,
    created_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE statutory_rates ENABLE ROW LEVEL SECURITY;
CREATE POLICY statutory_rates_read ON statutory_rates FOR SELECT USING (true);
CREATE POLICY statutory_rates_platform ON statutory_rates FOR ALL TO tenms_platform
    USING (true) WITH CHECK (true);
GRANT SELECT ON statutory_rates TO tenms_app;
GRANT SELECT, INSERT, UPDATE ON statutory_rates TO tenms_platform;
GRANT USAGE ON SEQUENCE statutory_rates_id_seq TO tenms_platform;

INSERT INTO statutory_rates (
    effective_from, paye_bands, personal_relief, disability_exemption,
    nssf_rate, nssf_lel, nssf_uel, shif_rate, shif_min, shif_cap,
    levy_employee_rate, levy_employer_rate, pension_cap,
    insurance_relief_rate, insurance_relief_cap,
    nssf_deductible, shif_deductible, levy_deductible, notes
) VALUES (
    '2026-02-01',
    '[{"upto": "24000.00", "rate": "0.10"}, {"upto": "32333.00", "rate": "0.25"},
      {"upto": "500000.00", "rate": "0.30"}, {"upto": "800000.00", "rate": "0.325"},
      {"upto": null, "rate": "0.35"}]'::jsonb,
    2400, 150000, 0.06, 9000, 108000, 0.0275, 300, NULL, 0.015, 0.015, 30000, 0.15, 5000,
    true, true, true,
    'Seed rule set; verify against KRA / NSSF / SHA before go-live'
);

CREATE TABLE pay_grades (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    name text NOT NULL,
    code text NOT NULL,
    min_basic numeric(12,2) NOT NULL DEFAULT 0,
    max_basic numeric(12,2) NOT NULL DEFAULT 0,
    steps jsonb,
    sort_order integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, company_id),
    UNIQUE (company_id, code)
);

CREATE TABLE employees (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    number text NOT NULL,
    full_name text NOT NULL,
    id_number text,
    kra_pin text,
    nssf_number text,
    sha_number text,
    phone text,
    email text,
    date_of_birth date,
    gender text,
    job_title text,
    department text,
    property_id bigint,
    employment_type text NOT NULL DEFAULT 'permanent'
        CHECK (employment_type IN ('permanent', 'contract', 'casual')),
    start_date date NOT NULL,
    end_date date,
    exit_reason text,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'exited')),
    disability_exempt boolean NOT NULL DEFAULT false,
    disability_cert_number text,
    disability_cert_expiry date,
    secondary_employment boolean NOT NULL DEFAULT false,
    pay_method text NOT NULL DEFAULT 'mpesa' CHECK (pay_method IN ('mpesa', 'bank', 'cash')),
    mpesa_number text,
    bank_name text,
    bank_branch text,
    bank_account_number text,
    bank_account_name text,
    user_id bigint REFERENCES users(id),
    created_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, company_id),
    UNIQUE (company_id, number),
    FOREIGN KEY (property_id, company_id) REFERENCES properties (id, company_id)
);
CREATE UNIQUE INDEX ux_employees_kra_pin ON employees (company_id, kra_pin)
    WHERE kra_pin IS NOT NULL;
CREATE UNIQUE INDEX ux_employees_id_number ON employees (company_id, id_number)
    WHERE id_number IS NOT NULL;
CREATE INDEX ix_employees_property ON employees (property_id);

CREATE TABLE employee_pay_history (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    employee_id bigint NOT NULL,
    effective_from date NOT NULL CHECK (extract(day FROM effective_from) = 1),
    pay_basis text NOT NULL DEFAULT 'gross' CHECK (pay_basis IN ('gross', 'net')),
    amount numeric(12,2) NOT NULL CHECK (amount >= 0),
    grade_id bigint,
    step integer,
    reason text,
    created_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (employee_id, effective_from),
    FOREIGN KEY (employee_id, company_id) REFERENCES employees (id, company_id),
    FOREIGN KEY (grade_id, company_id) REFERENCES pay_grades (id, company_id)
);
CREATE INDEX ix_employee_pay_history_employee ON employee_pay_history (employee_id);

CREATE TABLE employee_recurring_items (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    employee_id bigint NOT NULL,
    kind text NOT NULL CHECK (kind IN ('earning', 'deduction', 'relief')),
    name text NOT NULL,
    amount numeric(12,2) NOT NULL CHECK (amount >= 0),
    taxable boolean NOT NULL DEFAULT true,
    reduces_taxable boolean NOT NULL DEFAULT false,
    relief_type text CHECK (relief_type IN ('insurance')),
    from_month date NOT NULL,
    to_month date,
    created_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, company_id),
    FOREIGN KEY (employee_id, company_id) REFERENCES employees (id, company_id)
);
CREATE INDEX ix_employee_recurring_items_employee ON employee_recurring_items (employee_id);

CREATE TABLE employee_loans (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    employee_id bigint NOT NULL,
    kind text NOT NULL CHECK (kind IN ('loan', 'advance')),
    principal numeric(12,2) NOT NULL CHECK (principal > 0),
    instalment numeric(12,2) NOT NULL CHECK (instalment > 0),
    opening_recovered numeric(12,2) NOT NULL DEFAULT 0,
    start_month date NOT NULL,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cleared', 'written_off')),
    notes text,
    created_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, company_id),
    FOREIGN KEY (employee_id, company_id) REFERENCES employees (id, company_id)
);
CREATE INDEX ix_employee_loans_employee ON employee_loans (employee_id);

CREATE TABLE employee_opening_ytd (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    employee_id bigint NOT NULL,
    tax_year smallint NOT NULL,
    gross numeric(12,2) NOT NULL DEFAULT 0,
    taxable numeric(12,2) NOT NULL DEFAULT 0,
    paye numeric(12,2) NOT NULL DEFAULT 0,
    nssf numeric(12,2) NOT NULL DEFAULT 0,
    shif numeric(12,2) NOT NULL DEFAULT 0,
    levy numeric(12,2) NOT NULL DEFAULT 0,
    pension numeric(12,2) NOT NULL DEFAULT 0,
    insurance_relief numeric(12,2) NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (employee_id, tax_year),
    FOREIGN KEY (employee_id, company_id) REFERENCES employees (id, company_id)
);

CREATE TABLE payroll_runs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    year smallint NOT NULL,
    month smallint NOT NULL CHECK (month BETWEEN 1 AND 12),
    kind text NOT NULL DEFAULT 'regular' CHECK (kind IN ('regular', 'supplementary')),
    sequence smallint NOT NULL DEFAULT 1,
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved', 'paid')),
    statutory_rate_id bigint REFERENCES statutory_rates(id),
    totals jsonb,
    approved_by bigint REFERENCES users(id),
    approved_at timestamptz,
    created_by bigint REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, company_id),
    UNIQUE (company_id, year, month, sequence)
);
CREATE UNIQUE INDEX ux_payroll_runs_regular ON payroll_runs (company_id, year, month)
    WHERE kind = 'regular';

CREATE TABLE payroll_lines (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    run_id bigint NOT NULL,
    employee_id bigint NOT NULL,
    snapshot jsonb NOT NULL DEFAULT '{}'::jsonb,
    days_in_month smallint,
    days_worked smallint,
    gross numeric(12,2) NOT NULL DEFAULT 0,
    taxable numeric(12,2) NOT NULL DEFAULT 0,
    paye numeric(12,2) NOT NULL DEFAULT 0,
    net numeric(12,2) NOT NULL DEFAULT 0,
    skipped boolean NOT NULL DEFAULT false,
    paid_at timestamptz,
    paid_by bigint REFERENCES users(id),
    payment_ref text,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, company_id),
    UNIQUE (run_id, employee_id),
    FOREIGN KEY (run_id, company_id) REFERENCES payroll_runs (id, company_id),
    FOREIGN KEY (employee_id, company_id) REFERENCES employees (id, company_id)
);
CREATE INDEX ix_payroll_lines_employee ON payroll_lines (employee_id);

CREATE TABLE payroll_line_items (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    line_id bigint NOT NULL,
    kind text NOT NULL CHECK (kind IN ('earning', 'deduction', 'relief', 'statutory', 'employer')),
    code text NOT NULL,
    name text NOT NULL,
    amount numeric(12,2) NOT NULL,
    taxable boolean NOT NULL DEFAULT false,
    reduces_taxable boolean NOT NULL DEFAULT false,
    source text NOT NULL
        CHECK (source IN ('basic', 'recurring', 'loan', 'advance', 'manual', 'statutory')),
    loan_id bigint,
    recurring_item_id bigint,
    FOREIGN KEY (line_id, company_id) REFERENCES payroll_lines (id, company_id),
    FOREIGN KEY (loan_id, company_id) REFERENCES employee_loans (id, company_id),
    FOREIGN KEY (recurring_item_id, company_id) REFERENCES employee_recurring_items (id, company_id)
);
CREATE INDEX ix_payroll_line_items_line ON payroll_line_items (line_id);
CREATE INDEX ix_payroll_line_items_loan ON payroll_line_items (loan_id);

CREATE TABLE employee_imports (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES companies(id),
    filename text NOT NULL,
    uploaded_by bigint REFERENCES users(id),
    status text NOT NULL DEFAULT 'preview' CHECK (status IN ('preview', 'committed')),
    rows jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_ids jsonb,
    committed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE email_outbox ADD COLUMN payroll_line_id bigint REFERENCES payroll_lines(id);
REVOKE INSERT ON email_outbox FROM tenms_app;
GRANT INSERT (id, company_id, to_addr, subject, body_enc, payroll_line_id)
    ON email_outbox TO tenms_app;
"""


def _company_policies() -> str:
    out = []
    for t in COMPANY_TABLES:
        out.append(f"""
ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;
CREATE POLICY {t}_all ON {t} FOR ALL
    USING (company_id = app_company_id()) WITH CHECK (company_id = app_company_id());
CREATE POLICY {t}_staff_only ON {t} AS RESTRICTIVE FOR ALL
    USING (app_tenant_id() IS NULL) WITH CHECK (app_tenant_id() IS NULL);
GRANT SELECT, INSERT, UPDATE, DELETE ON {t} TO tenms_app;
GRANT SELECT ON {t} TO tenms_platform;""")
    return "\n".join(out)


def upgrade() -> None:
    op.execute(SCHEMA)
    op.execute(_company_policies())


def downgrade() -> None:
    op.execute("""
        REVOKE INSERT (id, company_id, to_addr, subject, body_enc, payroll_line_id)
            ON email_outbox FROM tenms_app;
        GRANT INSERT (id, company_id, to_addr, subject, body_enc) ON email_outbox TO tenms_app;
        ALTER TABLE email_outbox DROP COLUMN payroll_line_id;
    """)
    for t in reversed(COMPANY_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {t}")
    op.execute("DROP TABLE IF EXISTS statutory_rates")
    op.execute("""
        ALTER TABLE companies
            DROP COLUMN hr_enabled, DROP COLUMN employee_number_format,
            DROP COLUMN next_employee_number;
    """)
