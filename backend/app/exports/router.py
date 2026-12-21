"""Download a table as Excel or PDF (the Download menu under every list).

The browser sends the table it is showing (title, column labels, cell texts); this module only
lays it out as a file. It reads no data of its own, so it needs no permission beyond being a
signed-in member of the active company. CSV is built in the browser.
"""

import re
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, Field, model_validator

from app import clock
from app.auth.deps import CompanyContext, get_company_context
from app.models import Company
from app.reports import pdf

router = APIRouter(prefix="/api/exports", tags=["exports"])

AnyMember = Annotated[CompanyContext, Depends(get_company_context)]

MAX_ROWS = 5000
MAX_COLUMNS = 40
MAX_CELL = 1000
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

Cell = Annotated[str, Field(max_length=MAX_CELL)]


class ExportColumn(BaseModel):
    label: Annotated[str, Field(max_length=80)]
    numeric: bool = False  # right-aligned; a number in Excel when the text is one


class TableExportIn(BaseModel):
    format: Literal["xlsx", "pdf"]
    title: Annotated[str, Field(min_length=1, max_length=120)]
    columns: Annotated[list[ExportColumn], Field(min_length=1, max_length=MAX_COLUMNS)]
    rows: Annotated[list[list[Cell]], Field(max_length=MAX_ROWS)]

    @model_validator(mode="after")
    def _rectangular(self) -> "TableExportIn":
        if any(len(r) != len(self.columns) for r in self.rows):
            raise ValueError("every row needs one cell per column")
        return self


_NUMBER = re.compile(r"^\(?-?[\d,]*\.?\d+\)?%?$")


def as_number(text: str) -> float | int | None:
    """The number in a figure cell ("KSh 12,500.00", "-300", "45%"), else None."""
    s = re.sub(r"(?i)\b(kes|ksh)\.?", "", text).replace("−", "-").replace(" ", "").strip()
    if not s or not _NUMBER.match(s):
        return None
    negative = s.startswith("(") and s.endswith(")")
    try:
        value = Decimal(s.strip("()%").replace(",", ""))
    except InvalidOperation:
        return None
    value = -value if negative else value
    return int(value) if value == value.to_integral_value() and "." not in s else float(value)


def _text(cell, text: str) -> None:
    """Writes `text` as a string cell: text starting with "=" must never become a formula."""
    cell.value = text
    cell.data_type = "s"


def build_xlsx(body: TableExportIn) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\[\]:*?/\\]", " ", body.title)[:31] or "Export"
    head_fill = PatternFill("solid", fgColor="1E293B")
    widths = [len(c.label) for c in body.columns]
    for i, c in enumerate(body.columns, start=1):
        cell = ws.cell(row=1, column=i)
        _text(cell, c.label)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = head_fill
        cell.alignment = Alignment(horizontal="right" if c.numeric else "left")
    for r, row in enumerate(body.rows, start=2):
        for i, (text, col) in enumerate(zip(row, body.columns, strict=True), start=1):
            cell = ws.cell(row=r, column=i)
            number = as_number(text) if col.numeric else None
            if number is not None:
                cell.value = number
                if isinstance(number, float):
                    cell.number_format = "#,##0.00"
            else:
                _text(cell, text)
            if col.numeric:
                cell.alignment = Alignment(horizontal="right")
            widths[i - 1] = max(widths[i - 1], len(text))
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = min(60, max(8, w + 2))
    ws.freeze_panes = "A2"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf(body: TableExportIn, company_name: str) -> bytes:
    lengths = [max([len(c.label), *(len(r[i]) for r in body.rows)])
               for i, c in enumerate(body.columns)]
    columns = [pdf.Col(field=str(i), label=c.label, kind="money" if c.numeric else "text",
                       width=float(min(40, max(6, lengths[i]))))
               for i, c in enumerate(body.columns)]
    n = len(body.rows)
    report = pdf.Report(company_name=company_name, title=body.title,
                        subtitle=[f"{n} record{'' if n == 1 else 's'}"],
                        blocks=[pdf.Table(columns=columns, rows=body.rows)])
    return pdf.render(report)


@router.post("/table")
def export_table(body: TableExportIn, ctx: AnyMember) -> Response:
    """The posted table as an .xlsx or .pdf file named `<title>-<YYYY-MM-DD>`."""
    name = f"{pdf.safe_name(body.title.lower().replace(' ', '-'))}-{clock.today():%Y-%m-%d}"
    if body.format == "pdf":
        company = ctx.db.get(Company, ctx.company_id)
        return Response(build_pdf(body, company.name), media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{name}.pdf"'})
    return Response(build_xlsx(body), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
