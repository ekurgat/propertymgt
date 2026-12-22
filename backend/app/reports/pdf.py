"""Shared ReportLab renderer for every report PDF (and the statement of account).

A4 (landscape when a table has more than 7 columns). Every page carries a slate header band
(company name, report title, "Generated …") and a "Page n of N" footer; the first page then
shows the subtitle lines (filters / "As at …"). Content is a list of blocks:
- `Kpis`: label/value pairs in a grid (executive summary, statement details);
- `Table`: a header row repeated on every page, numeric columns right-aligned, an optional
  bold totals row, and a single "No records" row when there are no rows.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from fastapi import Response
from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    TableStyle,
)
from reportlab.platypus import Table as RLTable

from app import clock

SLATE = HexColor("#334155")
INK = HexColor("#1e293b")
MUTED = HexColor("#64748b")
LINE = HexColor("#e2e8f0")
ZEBRA = HexColor("#f8fafc")
TOTALS = HexColor("#e2e8f0")

MARGIN = 36
BAND = 58  # header band height
NUMERIC = {"money", "accounts", "int", "pct"}
LANDSCAPE_OVER = 7  # columns


# ---------------------------------------------------------------- formatting

def fmt_money(v: Decimal | None) -> str:
    return "" if v is None else f"{v:,.2f}"


def fmt_accounts(v: Decimal | None) -> str:
    """Money as in a financial statement: a negative amount in brackets, no minus sign."""
    if v is None:
        return ""
    return f"({-v:,.2f})" if v < 0 else f"{v:,.2f}"


def fmt_day(d: date | datetime | None) -> str:
    return "" if d is None else f"{d.day} {d:%b %Y}"


def fmt_month(d: date) -> str:
    return f"{d:%b %Y}"


def fmt_cell(value: Any, kind: str) -> str:
    if value is None:
        return ""
    if kind == "money":
        return fmt_money(Decimal(value))
    if kind == "accounts":
        return fmt_accounts(Decimal(value))
    if kind == "pct":
        return f"{Decimal(value):.2f}%"
    if kind == "date":
        return fmt_day(value)
    if kind == "month":
        return fmt_month(value)
    if kind == "bool":
        return "Yes" if value else "No"
    if kind == "label":  # snake_case code -> "Snake case"
        return str(value).replace("_", " ").capitalize()
    return str(value)


def generated_label(now: datetime | None = None) -> str:
    now = now or datetime.now(clock.TZ)
    return f"Generated {now.day} {now:%b %Y}, {now:%H:%M} EAT"


def as_at_label(d: date | None = None) -> str:
    return f"As at {fmt_day(d or clock.today())}"


# ---------------------------------------------------------------- blocks

@dataclass
class Col:
    field: str
    label: str
    kind: str = "text"  # text | money | accounts | int | pct | date | month | bool | label
    width: float = 1.0  # relative

    @property
    def numeric(self) -> bool:
        return self.kind in NUMERIC


@dataclass
class Table:
    columns: Sequence[Col]
    rows: Sequence[Sequence[str]]  # formatted cells
    totals: Sequence[str] | None = None  # formatted cells ("" where none), bold
    title: str | None = None
    row_height: float | None = None  # fixed height of each body row (e.g. room to sign)


@dataclass
class Kpis:
    items: Sequence[tuple[str, str]]
    per_row: int = 4
    title: str | None = None


@dataclass
class Report:
    company_name: str
    title: str
    subtitle: Sequence[str] = field(default_factory=list)
    blocks: Sequence[Table | Kpis] = field(default_factory=list)


def table_from(items: Iterable[Any], columns: Sequence[Col], *,
               totals: dict[str, Any] | None = None, totals_label: str = "Total",
               title: str | None = None) -> Table:
    """Rows from dicts or pydantic models, formatted per column kind. `totals` maps a field to
    its total (formatted by the column kind); the first column gets `totals_label`."""

    def get(item, f):
        return item.get(f) if isinstance(item, dict) else getattr(item, f)

    rows = [[fmt_cell(get(it, c.field), c.kind) for c in columns] for it in items]
    tot = None
    if totals is not None:
        tot = [fmt_cell(totals[c.field], c.kind) if c.field in totals else "" for c in columns]
        tot[0] = tot[0] or totals_label
    return Table(columns=columns, rows=rows, totals=tot, title=title)


def sum_fields(items: Iterable[Any], fields: Iterable[str]) -> dict[str, Decimal]:
    items = list(items)
    out = {}
    for f in fields:
        out[f] = sum((Decimal(it[f] if isinstance(it, dict) else getattr(it, f))
                      for it in items), Decimal(0))
    return out


# ---------------------------------------------------------------- rendering

_CELL = ParagraphStyle("cell", fontName="Helvetica", fontSize=7.5, leading=9.5, textColor=INK)
_CELL_R = ParagraphStyle("cell_r", parent=_CELL, alignment=TA_RIGHT)
_HEAD = ParagraphStyle("head", parent=_CELL, fontName="Helvetica-Bold", textColor=white)
_HEAD_R = ParagraphStyle("head_r", parent=_HEAD, alignment=TA_RIGHT)
_TOT = ParagraphStyle("tot", parent=_CELL, fontName="Helvetica-Bold")
_TOT_R = ParagraphStyle("tot_r", parent=_TOT, alignment=TA_RIGHT)
_SUB = ParagraphStyle("sub", parent=_CELL, fontSize=9, leading=12, textColor=MUTED,
                      alignment=TA_LEFT)
_H2 = ParagraphStyle("h2", parent=_CELL, fontName="Helvetica-Bold", fontSize=9.5,
                     leading=12, textColor=SLATE, spaceBefore=4, spaceAfter=4)
_KPI_L = ParagraphStyle("kpi_l", parent=_CELL, fontSize=7, leading=9, textColor=MUTED)
_KPI_V = ParagraphStyle("kpi_v", parent=_CELL, fontName="Helvetica-Bold", fontSize=11,
                        leading=14)


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text), style)


def _numbered_canvas(report: Report, generated: str):
    """Canvas that defers pages so the footer can say "Page n of N"; draws the header band."""

    class _Canvas(rl_canvas.Canvas):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self._pages: list[dict] = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for i, state in enumerate(self._pages, start=1):
                self.__dict__.update(state)
                self._decorate(i, total)
                super().showPage()
            super().save()

        def _decorate(self, page: int, total: int):
            w, h = self._pagesize
            self.saveState()
            self.setFillColor(SLATE)
            self.rect(0, h - BAND, w, BAND, stroke=0, fill=1)
            self.setFillColor(white)
            self.setFont("Helvetica", 8.5)
            self.drawString(MARGIN, h - 20, report.company_name[:90])
            self.setFont("Helvetica-Bold", 15)
            self.drawString(MARGIN, h - 41, report.title[:80])
            self.setFont("Helvetica", 8)
            self.drawRightString(w - MARGIN, h - 20, generated)
            self.setStrokeColor(LINE)
            self.line(MARGIN, 30, w - MARGIN, 30)
            self.setFillColor(MUTED)
            self.setFont("Helvetica", 7.5)
            self.drawString(MARGIN, 18, f"{report.company_name} · {report.title}"[:120])
            self.drawRightString(w - MARGIN, 18, f"Page {page} of {total}")
            self.restoreState()

    return _Canvas


def _table_flowable(t: Table, width: float) -> RLTable:
    cols = list(t.columns)
    weights = sum(c.width for c in cols)
    widths = [width * c.width / weights for c in cols]
    data = [[_p(c.label, _HEAD_R if c.numeric else _HEAD) for c in cols]]
    body = t.rows or [["No records"] + [""] * (len(cols) - 1)]
    for r in body:
        data.append([_p(v, _CELL_R if c.numeric else _CELL) for c, v in zip(cols, r, strict=True)])
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), SLATE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
    ]
    style += [("BACKGROUND", (0, i), (-1, i), ZEBRA) for i in range(2, len(data), 2)]
    if not t.rows:
        style.append(("SPAN", (0, 1), (-1, 1)))
    if t.totals is not None:
        data.append([_p(v, _TOT_R if c.numeric else _TOT)
                     for c, v in zip(cols, t.totals, strict=True)])
        style += [("BACKGROUND", (0, -1), (-1, -1), TOTALS),
                  ("LINEABOVE", (0, -1), (-1, -1), 0.8, SLATE)]
    heights = None
    if t.row_height and t.rows:
        heights = [None] + [t.row_height] * len(t.rows) + [None] * (len(data) - 1 - len(t.rows))
    out = RLTable(data, colWidths=widths, rowHeights=heights, repeatRows=1)
    out.setStyle(TableStyle(style))
    return out


def _kpi_flowable(k: Kpis, width: float) -> RLTable:
    per = max(1, k.per_row)
    cells = [[_p(label, _KPI_L), _p(value, _KPI_V)] for label, value in k.items]
    while len(cells) % per:
        cells.append(["", ""])
    rows = [cells[i:i + per] for i in range(0, len(cells), per)]
    data = [[RLTable([[c[0]], [c[1]]], colWidths=[width / per - 10]) if c[0] else ""
             for c in row] for row in rows]
    out = RLTable(data, colWidths=[width / per] * per)
    out.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
        ("BACKGROUND", (0, 0), (-1, -1), ZEBRA),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return out


def render(report: Report, *, now: datetime | None = None) -> bytes:
    wide = any(isinstance(b, Table) and len(b.columns) > LANDSCAPE_OVER for b in report.blocks)
    size = landscape(A4) if wide else A4
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=size, leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=BAND + 16, bottomMargin=42, title=report.title,
                            author=report.company_name)
    width = size[0] - 2 * MARGIN
    story: list = [_p(s, _SUB) for s in report.subtitle]
    story.append(Spacer(1, 8))
    for b in report.blocks:
        head = [_p(b.title, _H2)] if b.title else []
        if isinstance(b, Kpis):
            story.append(KeepTogether([*head, _kpi_flowable(b, width)]))
        else:
            story += [*head, _table_flowable(b, width)]
        story.append(Spacer(1, 12))
    doc.build(story, canvasmaker=_numbered_canvas(report, generated_label(now)))
    return buf.getvalue()


def safe_name(s: str) -> str:
    """Limited to [A-Za-z0-9._-] so a filename cannot break the Content-Disposition header."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", s)


def pdf_response(content: bytes, name: str) -> Response:
    """`application/pdf`, inline, filename `<name>-<YYYY-MM-DD>.pdf` (today, Nairobi)."""
    filename = f"{name}-{clock.today():%Y-%m-%d}.pdf"
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{filename}"'})
