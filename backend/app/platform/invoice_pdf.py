"""The TenMS subscription invoice as a formal A4 PDF, issued by the platform owner
(settings.platform_owner_name) to a company. One page: issuer, invoice particulars, who is
billed, the itemised charges, the total in figures and in words, payment terms."""

from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from app import clock
from app.config import get_settings

INK = HexColor("#111827")
BODY = HexColor("#1f2937")
MUTED = HexColor("#6b7280")
RULE = HexColor("#111827")
HAIR = HexColor("#d1d5db")
PANEL = HexColor("#f3f4f6")
STATUS = {"sent": ("UNPAID", "#9a3412"), "paid": ("PAID", "#166534"), "void": ("VOID", "#991b1b")}

# The platform owner's logo mark (from "Logo light.png", for white paper); the invoice falls
# back to the name alone when the file is missing.
LOGO = Path(__file__).parent / "assets" / "owner-logo.png"
LOGO_H = 40  # points

W, H = A4
LEFT, RIGHT = 56, W - 56
REG, BOLD = "Helvetica", "Helvetica-Bold"

_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["_", "_", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def _words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("-" + _ONES[n % 10] if n % 10 else "")
    if n < 1000:
        rest = n % 100
        return f"{_ONES[n // 100]} hundred" + (f" and {_words(rest)}" if rest else "")
    for size, name in ((1_000_000_000, "billion"), (1_000_000, "million"), (1000, "thousand")):
        if n >= size:
            rest = n % size
            joiner = " and " if 0 < rest < 100 else " "
            return f"{_words(n // size)} {name}" + (joiner + _words(rest) if rest else "")
    raise AssertionError(n)


def amount_in_words(amount: Decimal) -> str:
    """'Kenya Shillings ten thousand six hundred only' (cents added when there are any)."""
    cents = int((amount * 100).to_integral_value())
    shillings, cents = divmod(cents, 100)
    text = f"Kenya Shillings {_words(shillings)}"
    if cents:
        text += f" and {_words(cents)} cents"
    return text + " only"


def _money(v: Decimal) -> str:
    return f"{Decimal(v):,.2f}"


def _day(d: date | None) -> str:
    return "-" if d is None else f"{d.day} {d:%B %Y}"


def _fit(text: str, font: str, size: float, width: float) -> str:
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "...", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "..."


def _wrap(text: str, font: str, size: float, width: float) -> list[str]:
    lines: list[str] = []
    for para in text.splitlines():
        line = ""
        for word in para.split():
            trial = f"{line} {word}".strip()
            if line and stringWidth(trial, font, size) > width:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
    return lines


def receipt_number(inv: dict[str, Any]) -> str:
    return f"RCT-{inv['number']}"


def render_platform_invoice(inv: dict[str, Any], company: dict[str, Any],
                            printed_at: datetime | None = None, *, receipt: bool = False) -> bytes:
    """`inv`: a platform_invoices row. `company`: name, and email / phone when known.
    `receipt`: the receipt for a paid invoice instead (same layout: what was received, when
    and how)."""
    s = get_settings()
    owner = s.platform_owner_name
    printed_at = printed_at or datetime.now(clock.TZ)
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, pageCompression=0)
    doc = "receipt" if receipt else "invoice"
    c.setTitle(f"Receipt {receipt_number(inv)}" if receipt else f"Invoice {inv['number']}")
    c.setAuthor(owner)
    c.setSubject(f"TenMS subscription, {inv['period']:%B %Y}")

    def text(x, y, value, font=REG, size=9.5, colour=BODY, right=False):
        c.setFont(font, size)
        c.setFillColor(colour)
        (c.drawRightString if right else c.drawString)(x, y, value)

    def rule(y, colour=HAIR, width=0.6, x0=LEFT, x1=RIGHT):
        c.setStrokeColor(colour)
        c.setLineWidth(width)
        c.line(x0, y, x1, y)

    def label(x, y, value, right=False):
        text(x, y, value.upper(), BOLD, 7, MUTED, right)

    # ---- issuer and document title
    y = H - 64
    x = LEFT
    if LOGO.exists():
        logo = ImageReader(str(LOGO))
        lw, lh = logo.getSize()
        width = LOGO_H * lw / lh
        c.drawImage(logo, LEFT, y - LOGO_H + 14, width=width, height=LOGO_H)
        x = LEFT + width + 12
    text(x, y, owner, BOLD, 15, INK)
    text(RIGHT, y - 2, doc.upper(), BOLD, 22, INK, right=True)
    y -= 15
    text(x, y, "TenMS property management software", REG, 9, MUTED)
    for line in (s.platform_owner_details or "").splitlines():
        if line.strip():
            y -= 12
            text(x, y, _fit(line.strip(), REG, 9, 300 - (x - LEFT)), REG, 9, MUTED)
    y = min(y, H - 64 - LOGO_H + 14) if x > LEFT else y
    word, colour = STATUS.get(inv.get("status", "sent"), STATUS["sent"])
    text(RIGHT, H - 84, word, BOLD, 9, HexColor(colour), right=True)
    y = min(y, H - 84) - 18
    rule(y, RULE, 1.4)

    # ---- billed to (left) and invoice particulars (right)
    y -= 22
    top = y
    label(LEFT, y, "Received from" if receipt else "Billed to")
    y -= 15
    text(LEFT, y, _fit(company["name"], BOLD, 11.5, 270), BOLD, 11.5, INK)
    for value in (company.get("email"), company.get("phone")):
        if value:
            y -= 13
            text(LEFT, y, _fit(str(value), REG, 9.5, 270))
    left_bottom = y

    facts = [("Invoice number", inv["number"]), ("Invoice date", _day(inv["issued_on"])),
             ("Due date", _day(inv["due_on"])), ("Billing period", f"{inv['period']:%B %Y}")]
    if inv.get("paid_on"):
        facts.append(("Date paid", _day(inv["paid_on"])))
    if receipt:
        facts = [("Receipt number", receipt_number(inv)), ("For invoice", inv["number"]),
                 ("Date paid", _day(inv["paid_on"])), ("Billing period", f"{inv['period']:%B %Y}")]
    y = top
    for name, value in facts:
        text(RIGHT - 190, y, name, REG, 9.5, MUTED)
        text(RIGHT, y, str(value), BOLD, 9.5, INK, right=True)
        y -= 15
    y = min(left_bottom, y + 15) - 30

    # ---- charges
    cols = {"qty": RIGHT - 250, "rate": RIGHT - 120, "amount": RIGHT - 10}
    c.setFillColor(INK)
    c.rect(LEFT, y - 7, RIGHT - LEFT, 22, stroke=0, fill=1)
    text(LEFT + 10, y, "DESCRIPTION", BOLD, 7.5, white)
    text(cols["qty"], y, "UNITS", BOLD, 7.5, white, right=True)
    text(cols["rate"], y, "RATE (KSH)", BOLD, 7.5, white, right=True)
    text(cols["amount"], y, "AMOUNT (KSH)", BOLD, 7.5, white, right=True)
    y -= 7

    rows: list[tuple[str, str, str, str, str]] = []
    if inv["subscription"] or not inv["onboarding_fee"]:
        rows.append((f"TenMS subscription for {inv['period']:%B %Y}",
                     "Charged per active unit, per month", str(inv["unit_count"]),
                     _money(inv["unit_rate"]), _money(inv["subscription"])))
    if inv["onboarding_fee"]:
        rows.append(("Onboarding fee", "One-off, on the first invoice", "1",
                     _money(inv["onboarding_fee"]), _money(inv["onboarding_fee"])))
    for title, note, qty, rate, amount in rows:
        y -= 20
        text(LEFT + 10, y, title, BOLD, 10, INK)
        text(cols["qty"], y, qty, right=True)
        text(cols["rate"], y, rate, right=True)
        text(cols["amount"], y, amount, right=True)
        y -= 12
        text(LEFT + 10, y, note, REG, 8.5, MUTED)
        y -= 10
        rule(y)

    # ---- totals
    y -= 20
    x0 = RIGHT - 250
    text(x0, y, "Subtotal", REG, 9.5, MUTED)
    text(cols["amount"], y, _money(inv["total"]), right=True)
    y -= 12
    c.setFillColor(PANEL)
    c.rect(x0 - 10, y - 22, RIGHT - x0 + 10, 28, stroke=0, fill=1)
    y -= 12
    text(x0, y, "TOTAL RECEIVED (KSH)" if receipt else "TOTAL DUE (KSH)" if inv.get("status") != "paid" else "TOTAL PAID (KSH)", BOLD, 9, INK)
    text(cols["amount"], y - 1, _money(inv["total"]), BOLD, 13, INK, right=True)
    y -= 34
    label(LEFT, y, "Amount in words")
    y -= 14
    for line in _wrap(amount_in_words(Decimal(inv["total"])), REG, 9.5, RIGHT - LEFT):
        text(LEFT, y, line, REG, 9.5, INK)
        y -= 13

    # ---- payment and terms
    y -= 14
    rule(y)
    y -= 20
    if inv.get("status") == "paid":
        label(LEFT, y, "Payment received")
        paid = f"Received on {_day(inv['paid_on'])}"
        if inv.get("paid_method"):
            paid += f" by {inv['paid_method']}"
        if inv.get("paid_reference"):
            paid += f", reference {inv['paid_reference']}"
        y -= 14
        text(LEFT, y, _fit(paid + ". Thank you.", REG, 9.5, RIGHT - LEFT))
    elif inv.get("status") == "void":
        label(LEFT, y, "Void")
        y -= 14
        text(LEFT, y, "This invoice has been cancelled and is not payable.")
    else:
        label(LEFT, y, "Payment terms")
        terms = [f"Payment is due on or before {_day(inv['due_on'])}.",
                 f"Please quote invoice number {inv['number']} with your payment."]
        if s.platform_payment_instructions:
            terms += _wrap(s.platform_payment_instructions, REG, 9.5, RIGHT - LEFT)
        for line in terms:
            y -= 14
            text(LEFT, y, line)

    # ---- footer
    rule(62)
    text(LEFT, 48, f"{owner}. This is a computer-generated {doc} and requires no signature.",
         REG, 7.5, MUTED)
    text(RIGHT, 48, f"Generated {printed_at.day} {printed_at:%b %Y, %H:%M}", REG, 7.5, MUTED,
         right=True)
    c.showPage()
    c.save()
    return buf.getvalue()
