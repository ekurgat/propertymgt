"""Invoice PDF (spec §10 "Invoice PDF", modelled on the reference `invoice Steve.pdf`)."""

import re
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any

from reportlab.graphics.barcode import code128
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app import clock

NAVY = HexColor("#0f3460")
INK = HexColor("#1f2937")
MUTED = HexColor("#6b7280")
LINE = HexColor("#dbe1ea")
PANEL = HexColor("#f5f8fb")
FAINT = HexColor("#eef2f7")
STATUS_COLOURS = {"open": "#c2570c", "closed": "#2f855a", "void": "#b91c1c",
                  "draft": "#6b7280"}

# Rows always shown in the charges table (0.00 when the invoice has no such line), in order.
STANDARD_ROWS = [("rent", "Rent"), ("water", "Water"), ("power", "Power"),
                 ("internet", "Internet"), ("service_charge", "Service Charge"),
                 ("garbage", None), ("deposit", "Deposit"), ("damages", "Damages"),
                 ("other", None)]

W, H = A4
LEFT, RIGHT = 60, W - 60


def _money(v: Decimal) -> str:
    return f"{v:,.2f}"


def _day(d: date | None) -> str:
    return "-" if d is None else f"{d.day} {d:%b %Y}"


def _charge_rows(data: dict[str, Any]) -> list[tuple[str, Decimal]]:
    bf_label = "Balance B/F (provisional)" if data.get("bf_provisional") else "Balance B/F"
    rows = [(bf_label, data["balance_bf"])]
    by_cat: dict[str, list[dict]] = {}
    for ln in data["lines"]:
        by_cat.setdefault(ln["category"], []).append(ln)
    for cat, label in STANDARD_ROWS:
        lines = by_cat.get(cat, [])
        if not lines and label is not None:
            rows.append((label, Decimal("0.00")))
        rows += [(ln["description"], ln["amount"]) for ln in lines]
    return rows


class _Doc:
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        self.buf = BytesIO()
        self.c = canvas.Canvas(self.buf, pagesize=A4)
        number = data["number"] or "DRAFT"
        self.c.setTitle(f"Invoice {number}")
        self.c.setAuthor(data["company"]["name"])

    # ---------------------------------------------------------------- primitives
    def text(self, x, y, s, *, size=9, bold=False, colour=INK, align="left"):
        c = self.c
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.setFillColor(colour)
        {"left": c.drawString, "right": c.drawRightString,
         "center": c.drawCentredString}[align](x, y, s)

    def panel(self, x, y, w, h, fill=PANEL):
        self.c.setFillColor(fill)
        self.c.setStrokeColor(LINE)
        self.c.roundRect(x, y, w, h, 6, stroke=1, fill=1)

    def fit(self, s: str, width: float, size=9, bold=False) -> str:
        font = "Helvetica-Bold" if bold else "Helvetica"
        while s and self.c.stringWidth(s, font, size) > width:
            s = s[:-2] + "…" if len(s) > 2 else ""
        return s

    # ---------------------------------------------------------------- page parts
    def background(self):
        c = self.c
        c.setFillColor(FAINT)
        c.circle(W - 60, H - 40, 120, stroke=0, fill=1)
        c.setFillColor(NAVY)
        c.rect(30, H - 10, W - 60, 10, stroke=0, fill=1)
        # faint company watermark
        c.saveState()
        c.setFillColor(FAINT)
        c.setFont("Helvetica-Bold", 72)
        c.drawCentredString(W / 2 + 20, H / 2 - 20, self.data["company"]["name"][:12].upper())
        c.restoreState()

    def header(self) -> float:
        d, co = self.data, self.data["company"]
        top = H - 50
        if co["logo_file"]:
            try:
                img = ImageReader(co["logo_file"])
                iw, ih = img.getSize()
                scale = min(120 / iw, 55 / ih)
                self.c.drawImage(img, LEFT, top - 55, iw * scale, ih * scale, mask="auto")
            except (OSError, ValueError):  # unreadable logo: fall back to the name block
                co = {**co, "logo_file": None}
        if not co["logo_file"]:
            self.c.setFillColor(NAVY)
            self.c.roundRect(LEFT, top - 55, 125, 55, 6, stroke=0, fill=1)
            self.text(LEFT + 62.5, top - 31, self.fit(co["name"], 115, 11, True), size=11,
                      bold=True, colour=white, align="center")
        self.text(RIGHT, top - 25, "INVOICE", size=26, bold=True, colour=NAVY, align="right")
        self.text(RIGHT, top - 42, f"No. {d['number'] or 'DRAFT'}", size=10, colour=MUTED,
                  align="right")
        status = d["status"]
        self.c.setFillColor(HexColor(STATUS_COLOURS.get(status, "#6b7280")))
        self.c.roundRect(RIGHT - 52, top - 72, 52, 18, 9, stroke=0, fill=1)
        self.text(RIGHT - 26, top - 66, status.upper(), size=8, bold=True, colour=white,
                  align="center")
        y = top - 80
        self.text(LEFT, y, co["name"], size=10, bold=True)
        for line in (co["email"], co["phone"], co["po_box"], co["address"]):
            if line:
                y -= 14
                self.text(LEFT, y, line, size=9, colour=MUTED)
        y -= 16
        self.c.setStrokeColor(LINE)
        self.c.line(LEFT, y, RIGHT, y)
        return y - 14

    def parties(self, y: float) -> float:
        d = self.data
        h, gap = 110, 12
        w = (RIGHT - LEFT - gap) / 2
        self.panel(LEFT, y - h, w, h)
        self.panel(LEFT + w + gap, y - h, w, h)
        x = LEFT + 12
        self.text(x, y - 18, "BILLED TO", size=8, bold=True, colour=NAVY)
        t = d["tenant"]
        name = f"{t['title']} {t['full_name']}" if t["title"] else t["full_name"]
        self.text(x, y - 38, self.fit(name, w - 24, 12, True), size=12, bold=True)
        rows = [f"Apartment: {d['property']['name']} - {d['unit']['label']}",
                f"Email: {t['email'] or '-'}", f"Contact: {t['phone'] or '-'}"]
        for i, s in enumerate(rows):
            self.text(x, y - 58 - i * 16, self.fit(s, w - 24), colour=MUTED)
        x2 = LEFT + w + gap + 12
        right = LEFT + 2 * w + gap - 12
        self.text(x2, y - 18, "INVOICE DETAILS", size=8, bold=True, colour=NAVY)
        details = [("Invoice No", d["number"] or "Draft"), ("Account No", d["account_number"]),
                   ("Month Billed", d["period"].strftime("%B %Y")),
                   ("Due Date", _day(d["due_on"])), ("Status", d["status"].capitalize())]
        for i, (k, v) in enumerate(details):
            yy = y - 38 - i * 16
            self.text(x2, yy, k, colour=MUTED)
            self.text(right, yy, v, bold=True, align="right")
        return y - h - 24

    def charges(self, y: float) -> float:
        c = self.c
        self.text(LEFT, y, "CHARGES", size=8, bold=True, colour=NAVY)
        y -= 26
        c.setFillColor(NAVY)
        c.roundRect(LEFT, y - 6, RIGHT - LEFT, 22, 4, stroke=0, fill=1)
        self.text(LEFT + 12, y + 1, "Description", size=9.5, bold=True, colour=white)
        self.text(RIGHT - 12, y + 1, "Amount (KSh)", size=9.5, bold=True, colour=white,
                  align="right")
        y -= 6
        for desc, amount in _charge_rows(self.data):
            if y < 140:
                c.showPage()
                self.background()
                y = H - 60
            y -= 20
            self.text(LEFT + 12, y + 6, self.fit(desc, RIGHT - LEFT - 130))
            self.text(RIGHT - 12, y + 6, _money(amount), align="right")
            c.setStrokeColor(LINE)
            c.line(LEFT, y, RIGHT, y)
        return y - 24

    def payment_and_totals(self, y: float) -> float:
        d, co = self.data, self.data["company"]
        if y < 230:
            self.c.showPage()
            self.background()
            y = H - 60
        h, gap = 82, 14
        w1 = (RIGHT - LEFT) * 0.54
        w2 = RIGHT - LEFT - w1 - gap
        self.panel(LEFT, y - h, w1, h)
        x = LEFT + 12
        self.text(x, y - 18, "PAYMENT DETAILS", size=8, bold=True, colour=NAVY)
        rows = []
        if co["paybill"]:
            rows.append((f"MPesa: PayBill No: {co['paybill']}", INK))
        rows.append((f"A/C. No: {d['account_number']}", INK))
        if co["token_paybill"]:
            rows.append((f"Buy Electricity Token via M-Pesa PayBill: {co['token_paybill']}",
                         MUTED))
        for i, (s, colour) in enumerate(rows):
            self.text(x, y - 36 - i * 15, self.fit(s, w1 - 24), colour=colour)
        x2 = LEFT + w1 + gap
        self.panel(x2, y - h, w2, h, fill=white)
        r = x2 + w2 - 12
        self.text(x2 + 12, y - 20, "Total Amount:", size=10, bold=True)
        self.text(r, y - 20, f"KSh {_money(d['total'])}", size=10, bold=True, align="right")
        self.text(x2 + 12, y - 38, "Amount Paid:", colour=MUTED)
        self.text(r, y - 38, f"KSh {_money(d['paid'])}", colour=MUTED, align="right")
        self.c.setFillColor(FAINT)
        self.c.rect(x2 + 1, y - h + 1, w2 - 2, 28, stroke=0, fill=1)
        self.text(x2 + 12, y - h + 11, "Balance Due:", size=11, bold=True, colour=NAVY)
        self.text(r, y - h + 11, f"KSh {_money(d['balance_due'])}", size=11, bold=True,
                  colour=NAVY, align="right")
        return y - h - 30

    def barcode(self, y: float) -> None:
        number = self.data["number"]
        if not number:
            return
        if y < 140:  # would run into the footer
            self.c.showPage()
            self.background()
            y = H - 60
        bc = code128.Code128(number, barHeight=34, barWidth=1.1, humanReadable=False)
        bc.drawOn(self.c, (W - bc.width) / 2, y - 34)
        self.text(W / 2, y - 46, number, size=7, colour=INK, align="center")

    def footer(self, printed: datetime) -> None:
        co = self.data["company"]
        self.c.setStrokeColor(LINE)
        self.c.line(LEFT, 80, RIGHT, 80)
        self.text(W / 2, 62, "Thank you for your prompt payment!", size=9.5, bold=True,
                  colour=NAVY, align="center")
        self.text(LEFT, 44, f"Printed: {printed:%d %b %Y, %H:%M}", size=7.5, colour=MUTED)
        tail = co["name"] + (f" · {co['email']}" if co["email"] else "")
        self.text(RIGHT, 44, tail, size=7.5, colour=MUTED, align="right")

    def render(self, printed: datetime) -> bytes:
        self.background()
        y = self.header()
        y = self.parties(y)
        y = self.charges(y)
        y = self.payment_and_totals(y)
        self.barcode(y)
        self.footer(printed)
        self.c.showPage()
        self.c.save()
        return self.buf.getvalue()


def render_invoice_pdf(data: dict[str, Any], printed_at: datetime | None = None) -> bytes:
    """Render `invoice_view.invoice_detail(...)` as an A4 PDF. `printed_at` defaults to now
    (Africa/Nairobi)."""
    return _Doc(data).render(printed_at or datetime.now(clock.TZ))


def pdf_filename(data: dict[str, Any]) -> str:
    """Content-Disposition filename: the invoice number (or draft-{id}), limited to
    [A-Za-z0-9._-] so it cannot break the header."""
    name = re.sub(r"[^A-Za-z0-9._-]", "_", data["number"] or f"draft-{data['id']}")
    return f"{name}.pdf"
