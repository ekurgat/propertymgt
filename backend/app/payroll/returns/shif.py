"""SHIF monthly return: xlsx upload for the Social Health Authority. Layout unconfirmed."""

from collections.abc import Mapping
from decimal import Decimal

from app.models import Employee
from app.payroll.returns.common import Built, Warning, safe_text, xlsx_bytes
from app.payroll.returns.figures import MonthFigures

KEY = "shif"
LABEL = "SHIF"
CONFIRMED = False
EXT = "xlsx"
COLUMNS = ("PAYROLL NUMBER", "FIRSTNAME", "LASTNAME", "IDENTITY TYPE", "ID NO", "KRA PIN",
           "SHA NO", "CONTRIBUTION AMOUNT", "PHONE")
TEXT_COLS = 7
ZERO = Decimal("0.00")


def _split(full_name: str) -> tuple[str, str]:
    """(first name, last name): the first word and the rest; one word fills both."""
    words = full_name.split()
    if len(words) < 2:
        return safe_text(full_name), safe_text(full_name)
    return safe_text(words[0]), safe_text(" ".join(words[1:]))


def build(fig: MonthFigures, today: Mapping[int, Employee] | None = None) -> Built:
    today = today or {}
    rows, warnings = [], []
    employees, due = 0, ZERO
    for e in fig.rows:
        if e.base <= 0:
            continue
        employees += 1
        due += e.shif
        id_number = safe_text(e.id_number)
        if not id_number:
            warnings.append(Warning(KEY, e.employee_id, e.number, e.full_name,
                                    "id_number_missing", e.shif))
            continue
        sha = safe_text(e.sha_number)
        if not sha:
            warnings.append(Warning(KEY, e.employee_id, e.number, e.full_name,
                                    "sha_number_missing", None))
        emp = today.get(e.employee_id)
        first, last = _split(e.full_name)
        rows.append([safe_text(e.number), first, last, "National ID", id_number,
                     safe_text(e.kra_pin), sha, e.shif, safe_text(emp.phone if emp else None)])
    return Built(COLUMNS, rows, warnings, employees, due)


def render(built: Built) -> bytes:
    return xlsx_bytes(built.columns, built.rows, TEXT_COLS)
