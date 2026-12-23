"""Building blocks shared by the return files: warnings, the built result and the file writers."""

import csv
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO, StringIO

from openpyxl import Workbook

_FORMULA_START = ("=", "+", "-", "@")


@dataclass(frozen=True)
class Warning:
    return_key: str
    employee_id: int | None  # None: the warning is about the month, not a person
    employee_number: str | None
    name: str
    code: str
    amount: Decimal | None


@dataclass(frozen=True)
class Built:
    columns: tuple[str, ...]
    rows: list[list]
    warnings: list[Warning]
    employees: int  # people the return covers, whether or not they reach the file
    amount_due: Decimal


def safe_text(v: str | None) -> str:
    """Trimmed text; a value a spreadsheet would read as a formula gets a leading quote.

    Commas become spaces: KRA's "Import CSV" macro splits on every comma, quoted or not."""
    s = (v or "").replace(",", " ").strip()
    return "'" + s if s[:1] in _FORMULA_START else s


def _plain(v) -> str:
    if v is None:
        return ""
    return f"{v:.2f}" if isinstance(v, Decimal) else str(v)


def csv_bytes(rows) -> bytes:
    """KRA CSV: no header row, CRLF line ends, UTF-8 without BOM, amounts as plain decimals."""
    buf = StringIO(newline="")
    csv.writer(buf, lineterminator="\r\n").writerows([[_plain(v) for v in r] for r in rows])
    return buf.getvalue().encode("utf-8")


def xlsx_bytes(columns, rows, text_cols: int) -> bytes:
    """One unstyled sheet: the header, then the rows; the first `text_cols` columns are text cells."""
    wb = Workbook()
    ws = wb.active
    ws.append(list(columns))
    for r in rows:
        ws.append(list(r))
    for row in ws.iter_rows():
        for cell in row[:text_cols]:
            cell.number_format = "@"
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
