"""PAYE monthly return, KRA's P10 upload (CSV, no header row): sheet B for everyone and sheet C
for employees exempt for disability.

Columns 1-6 are confirmed from KRA's PAYE guide (22 Dec 2023); the rest is the best-known
post-2024 layout, unconfirmed. A source is an EmployeeMonth attribute name, a callable taking
(EmployeeMonth, Employee | None), a fixed value, or None (left blank: the workbook computes it).
"""

from collections.abc import Mapping
from decimal import Decimal

from app.models import Employee
from app.payroll.returns.common import Built, Warning, csv_bytes, safe_text
from app.payroll.returns.figures import EmployeeMonth, MonthFigures

ZERO = Decimal("0.00")
CONFIRMED = False
EXT = "csv"


def _text(attr: str):
    return lambda e, _emp: safe_text(getattr(e, attr))


def _type(e: EmployeeMonth, _emp) -> str:
    return "Secondary Employee" if e.secondary_employment else "Primary Employee"


def _fixed(value: str):
    return lambda _e, _emp: value


def _cert(_e, emp: Employee | None) -> str:
    return safe_text(emp.disability_cert_number if emp else None)


# (heading, source)
LAYOUT = (
    ("PIN of Employee", _text("kra_pin")),
    ("Name of Employee", _text("full_name")),
    ("Residential Status", _fixed("Resident")),
    ("Type of Employee", _type),
    ("Basic Salary", "basic"),
    ("Housing Allowance", ZERO),
    ("Transport Allowance", ZERO),
    ("Leave Pay", ZERO),
    ("Over Time Allowance", ZERO),
    ("Director's Fee", ZERO),
    ("Lump Sum Payment if any", ZERO),
    ("Other Allowance", lambda e, _emp: e.base - e.basic),
    ("Total Cash Pay", None),
    ("Value of Car Benefit", None),
    ("Other Non Cash Benefits", ZERO),
    ("Total Non Cash Pay", None),
    ("Global Income", None),
    ("Type of Housing", _fixed("Benefit not given")),
    ("Rent of House/Market Value", None),
    ("Computed Rent of House", None),
    ("Rent Recovered from Employee", None),
    ("Net Value of Housing", None),
    ("Total Gross Pay", None),
    ("30% of Cash Pay", None),
    ("Actual Contribution", lambda e, _emp: e.nssf + e.pension),
    ("Permissible Limit", None),
    ("Mortgage Interest", ZERO),
    ("Affordable Housing Levy", "levy"),
    ("Social Health Insurance Fund", "shif"),
    ("Post Retirement Medical Fund", ZERO),
    ("Deposit on Home Ownership Saving Plan", ZERO),
    ("Amount of Benefit", None),
    ("Taxable Pay", None),
    ("Tax Payable", None),
    ("Monthly Personal Relief", "personal_relief"),
    ("Amount of Insurance Relief", "insurance_relief"),
    ("PAYE Tax", None),
    ("Self Assessed PAYE Tax", "paye"),
)
_AFTER_TYPE = 4  # sheet C inserts the certificate number after "Type of Employee"
LAYOUT_C = LAYOUT[:_AFTER_TYPE] + (("Exemption Certificate No", _cert),) + LAYOUT[_AFTER_TYPE:]


def _value(source, e: EmployeeMonth, emp: Employee | None):
    if source is None:
        return None
    if isinstance(source, str):
        return getattr(e, source)
    if callable(source):
        return source(e, emp)
    return source


class _Sheet:
    def __init__(self, key: str, label: str, layout, disabled: bool):
        self.KEY, self.LABEL, self.layout, self.disabled = key, label, layout, disabled
        self.CONFIRMED, self.EXT = CONFIRMED, EXT
        self.COLUMNS = tuple(h for h, _ in layout)

    def build(self, fig: MonthFigures, today: Mapping[int, Employee] | None = None) -> Built:
        today = today or {}
        rows, warnings = [], []
        employees, due = 0, ZERO
        for e in fig.rows:
            if e.base <= 0 or e.disability_exempt != self.disabled:
                continue
            employees += 1
            due += e.paye
            if not safe_text(e.kra_pin):
                warnings.append(Warning(self.KEY, e.employee_id, e.number, e.full_name,
                                        "kra_pin_missing", e.paye))
                continue
            emp = today.get(e.employee_id)
            if self.disabled and not safe_text(emp.disability_cert_number if emp else None):
                warnings.append(Warning(self.KEY, e.employee_id, e.number, e.full_name,
                                        "disability_cert_missing", None))
            rows.append([_value(src, e, emp) for _, src in self.layout])
        return Built(self.COLUMNS, rows, warnings, employees, due)

    def render(self, built: Built) -> bytes:
        return csv_bytes(built.rows)


PAYE = _Sheet("paye", "PAYE", LAYOUT, disabled=False)
PAYE_DISABLED = _Sheet("paye_disabled", "PAYE (disabled)", LAYOUT_C, disabled=True)
