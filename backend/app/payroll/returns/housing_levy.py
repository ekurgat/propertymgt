"""Affordable Housing Levy monthly return: KRA CSV upload, no header row."""

from collections.abc import Mapping
from decimal import Decimal

from app.models import Employee
from app.payroll.returns.common import Built, Warning, csv_bytes, safe_text
from app.payroll.returns.figures import MonthFigures

KEY = "housing_levy"
LABEL = "Housing Levy"
CONFIRMED = True
EXT = "csv"
COLUMNS = ("ID number", "Name", "KRA PIN", "Base", "Basic")
ZERO = Decimal("0.00")


def build(fig: MonthFigures, today: Mapping[int, Employee] | None = None) -> Built:
    rows, warnings = [], []
    employees, due = 0, ZERO
    for e in fig.rows:
        if e.base <= 0:
            continue
        employees += 1
        owed = e.levy + e.employer_levy
        due += owed
        pin = safe_text(e.kra_pin)
        if not pin:
            warnings.append(Warning(KEY, e.employee_id, e.number, e.full_name, "kra_pin_missing", owed))
            continue
        # a blank ID number is fine: KRA's guide says the Member Number column is not mandatory
        rows.append([safe_text(e.id_number), safe_text(e.full_name), pin, e.base, e.basic])
    return Built(COLUMNS, rows, warnings, employees, due)


def render(built: Built) -> bytes:
    return csv_bytes(built.rows)
