"""The P9 tax deduction card as a PDF: A4 landscape, one employee per page."""

from datetime import datetime
from decimal import Decimal
from io import BytesIO

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle
from sqlalchemy.orm import Session

from app import clock
from app.billing.pdf import INK, LINE, MUTED, NAVY, PANEL
from app.models import Company
from app.payroll.p9 import BROUGHT_FORWARD, P9, P9Row

W, H = landscape(A4)
MARGIN = 24
NOTE = "This card records pay and tax deducted in the year. Keep it for your own tax return."
HEADERS = ("Month", "Basic salary", "Other taxable pay", "Benefits non-cash", "Value of quarters", "Total gross pay",
           "Pension actual", "Pension limit", "Housing Levy", "SHIF", "NSSF",
           "Owner-occupied interest", "Total deductions", "Chargeable pay", "Tax charged",
           "Personal relief", "Insurance relief", "PAYE tax")
_HEAD = ParagraphStyle("p9head", fontName="Helvetica-Bold", fontSize=6.5, leading=7.5,
                       textColor=INK, alignment=1)


def company_header(db: Session, company_id: int) -> dict:
    co = db.get(Company, company_id)
    return {"name": co.name, "kra_pin": co.kra_pin}


def _m(v: Decimal | None) -> str:
    return "" if v is None else f"{v:,.2f}"


def _cells(r: P9Row) -> list[str]:
    zero = "" if r.label == BROUGHT_FORWARD else "0.00"  # no benefits or quarters are recorded
    return [r.label, _m(r.basic), _m(r.other_taxable), zero, zero, _m(r.gross), _m(r.pension), _m(r.pension_limit),
            _m(r.levy), _m(r.shif), _m(r.nssf), zero, _m(r.deductions), _m(r.chargeable),
            _m(r.tax_charged), _m(r.personal_relief), _m(r.insurance_relief), _m(r.paye)]


def _draw_card(c: canvas.Canvas, card: P9, company: dict) -> None:
    top = H - MARGIN
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(MARGIN, top - 14, "P9 TAX DEDUCTION CARD")
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(W - MARGIN, top - 14, f"Year {card.year}")
    c.setFillColor(INK)
    c.setFont("Helvetica", 9)
    c.drawString(MARGIN, top - 34, f"Employer: {company['name']}")
    c.drawString(MARGIN + 330, top - 34, f"Employer's PIN: {company['kra_pin'] or 'not set'}")
    c.drawString(MARGIN, top - 50, f"Employee: {card.name}")
    c.drawString(MARGIN + 330, top - 50, f"Employee's PIN: {card.kra_pin or 'not set'}")
    c.drawString(MARGIN + 560, top - 50, f"Employee no: {card.number or ''}")

    body = [_cells(r) for r in (*card.rows, card.totals)]
    data = [[Paragraph(h, _HEAD) for h in HEADERS], *body]
    first = (W - 2 * MARGIN) * 0.075
    rest = (W - 2 * MARGIN - first) / 17
    t = Table(data, colWidths=[first] + [rest] * 17, repeatRows=1)
    last = len(data) - 1
    t.setStyle(TableStyle([
        ("FONT", (0, 1), (-1, -1), "Helvetica", 6.8), ("TEXTCOLOR", (0, 1), (-1, -1), INK),
        ("FONT", (0, last), (-1, last), "Helvetica-Bold", 6.8),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, 0), PANEL), ("BACKGROUND", (0, last), (-1, last), PANEL),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 1), (-1, -1), 4), ("BOTTOMPADDING", (0, 1), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    _, h = t.wrapOn(c, W - 2 * MARGIN, H)
    t.drawOn(c, MARGIN, top - 66 - h)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 7.5)
    c.drawString(MARGIN, top - 66 - h - 14, NOTE)
    c.drawString(MARGIN, top - 66 - h - 25, "Amounts in KSh.")
    c.drawRightString(W - MARGIN, 18, f"Printed {datetime.now(clock.TZ):%d %b %Y, %H:%M}")


def render_p9_pdf(cards: list[P9], company: dict) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=landscape(A4))
    c.setTitle("P9 tax deduction cards")
    c.setAuthor(company["name"])
    c.setCreator("TenMS")
    for card in cards:
        _draw_card(c, card, company)
        c.showPage()
    c.save()
    return buf.getvalue()
