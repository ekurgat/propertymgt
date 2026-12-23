"""NSSF monthly return: the official upload template (xlsx)."""

import re
import unicodedata
from collections.abc import Mapping
from decimal import Decimal

from app.models import Employee
from app.payroll.returns.common import Built, Warning, xlsx_bytes
from app.payroll.returns.figures import MonthFigures

KEY = "nssf"
LABEL = "NSSF"
CONFIRMED = True
EXT = "xlsx"
COLUMNS = ("PAYROLL NUMBER", "SURNAME", "OTHER NAMES", "ID NO", "KRA PIN", "NSSF NO",
           "GROSS PAY", "VOLUNTARY")
TEXT_COLS = 6
ZERO = Decimal("0.00")


def _text(v: str | None) -> str:
    """The template takes no special characters: letters, digits and spaces only."""
    plain = "".join(ch for ch in unicodedata.normalize("NFKD", v or "")
                    if not unicodedata.combining(ch))  # "Zo\u00eb" becomes "Zoe", not "Zo"
    return re.sub(r"[^A-Za-z0-9 ]", "", plain).strip()


def _split(full_name: str) -> tuple[str, str]:
    """(surname, other names): the surname is the last word; one word fills both."""
    words = full_name.split()
    if len(words) < 2:
        return _text(full_name), _text(full_name)
    cleaned = [_text(w) for w in words]
    last = max((i for i, w in enumerate(cleaned) if w), default=None)  # skip trailing "***"
    if last is None:
        return "", ""
    others = " ".join(w for w in cleaned[:last] if w)
    return cleaned[last], others or cleaned[last]


def build(fig: MonthFigures, today: Mapping[int, Employee] | None = None) -> Built:
    rows, warnings = [], []
    employees, due = 0, ZERO
    for e in fig.rows:
        if e.base <= 0:
            continue
        employees += 1
        owed = e.nssf + e.employer_nssf
        due += owed
        number = _text(e.nssf_number)
        if not number:
            warnings.append(Warning(KEY, e.employee_id, e.number, e.full_name, "nssf_number_missing", owed))
            continue
        if not 9 <= len(number) <= 10:
            warnings.append(Warning(KEY, e.employee_id, e.number, e.full_name, "nssf_number_length", None))
        if not _text(e.id_number):
            warnings.append(Warning(KEY, e.employee_id, e.number, e.full_name, "id_number_blank", None))
        if not _text(e.kra_pin):
            warnings.append(Warning(KEY, e.employee_id, e.number, e.full_name, "kra_pin_blank", None))
        surname, others = _split(e.full_name)
        rows.append([_text(e.number), surname, others, _text(e.id_number), _text(e.kra_pin), number,
                     e.base, 0])
    return Built(COLUMNS, rows, warnings, employees, due)


def render(built: Built) -> bytes:
    return xlsx_bytes(built.columns, built.rows, TEXT_COLS)
