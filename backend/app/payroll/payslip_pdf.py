"""Payslips: the data of one approved payroll line, and its PDF (one per A4 page, or two).

Everything on a payslip comes from what the approved run stored (line figures, items and the
snapshot of the employee taken when the line was built); only the company letterhead and the
loan balances are read live. The same drawing code serves both page layouts: it is laid out in
points from the top-left of its slot and scaled down when a slip with many items would not
otherwise fit the slot.
"""

import hashlib
import re
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any, Literal

from PIL import Image
from reportlab.lib.colors import white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app import clock, storage
from app.billing.pdf import INK, LINE, MUTED, NAVY, PANEL, _money
from app.errors import DomainError
from app.models import Company, EmployeeLoan, PayrollLine, PayrollLineItem, PayrollRun

ZERO = Decimal(0)
W, H = A4
MARGIN = 40
STATUTORY_ORDER = (("PAYE", "PAYE"), ("NSSF", "NSSF"), ("SHIF", "SHIF"), ("LEVY", "Housing Levy"))
METHOD_LABELS = {"mpesa": "M-Pesa", "bank": "Bank", "cash": "Cash", "cheque": "Cheque"}


# --- data ------------------------------------------------------------------------------------


def _mask(v: str | None) -> str:
    """Last four characters only: `****1234`."""
    v = (v or "").strip()
    return f"****{v[-4:]}" if v else ""


def pay_method_text(snap: dict) -> str:
    method = snap.get("pay_method") or ""
    label = METHOD_LABELS.get(method, method.capitalize())
    if method == "bank":
        tail = " ".join(x for x in (snap.get("bank_name"), _mask(snap.get("bank_account_number"))) if x)
    elif method == "mpesa":
        tail = _mask(snap.get("mpesa_destination"))
    else:
        tail = ""
    return f"{label} {tail}".strip() if tail else label


def loan_balance_after(db: Session, loan_id: int, run: PayrollRun) -> Decimal:
    """What the loan still owed once `run` was approved: principal, less what was recovered
    before the loan was entered, less recoveries in approved runs up to and including `run`."""
    loan = db.get(EmployeeLoan, loan_id)
    if loan is None:
        return ZERO
    paid = db.scalar(
        select(func.coalesce(func.sum(PayrollLineItem.amount), 0))
        .join(PayrollLine, (PayrollLine.id == PayrollLineItem.line_id)
              & (PayrollLine.company_id == PayrollLineItem.company_id))
        .join(PayrollRun, (PayrollRun.id == PayrollLine.run_id)
              & (PayrollRun.company_id == PayrollLine.company_id))
        .where(PayrollLineItem.loan_id == loan_id, PayrollRun.status != "draft",
               PayrollLine.skipped.is_(False),
               tuple_(PayrollRun.year, PayrollRun.month, PayrollRun.sequence)
               <= tuple_(run.year, run.month, run.sequence)))
    return loan.principal - loan.opening_recovered - paid


LOGO_BOX_PX = (300, 120)  # the logo is drawn at most 90 x 36 pt: ~240 dpi at this size
_small_logos: dict[bytes, bytes | None] = {}  # sha256 of the uploaded logo -> payslip logo


def small_logo(raw: bytes | None) -> bytes | None:
    """The company logo as a payslip needs it: scaled down to fit LOGO_BOX_PX and re-encoded as
    JPEG (transparency flattened onto the white page), so a payslip stays a few tens of KB
    instead of carrying the full upload. Cached per logo content, so print-all and each
    payslip email decode the upload once per process. None when it cannot be decoded."""
    if not raw:
        return None
    key = hashlib.sha256(raw).digest()
    if key in _small_logos:
        return _small_logos[key]
    try:
        with Image.open(BytesIO(raw)) as im:
            im.thumbnail(LOGO_BOX_PX)
            rgba = im.convert("RGBA")
            flat = Image.new("RGB", rgba.size, (255, 255, 255))
            flat.paste(rgba, mask=rgba.getchannel("A"))
            out = BytesIO()
            flat.save(out, "JPEG", quality=85, optimize=True)
            small = out.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        small = None
    if len(_small_logos) >= 32:
        _small_logos.clear()
    _small_logos[key] = small
    return small


def company_profile(db: Session, company_id: int) -> dict[str, Any]:
    co = db.get(Company, company_id)
    return {"name": co.name, "email": co.email, "phone": co.phone, "po_box": co.po_box,
            "address": co.address,
            "logo_file": small_logo(storage.read(co.logo_path)) if co.logo_path else None}


def approved_run(db: Session, run_id: int) -> PayrollRun:
    """The run; 404 unknown, 409 `run_not_approved` while it is a draft."""
    run = db.get(PayrollRun, run_id)
    if run is None:
        raise DomainError(404, "run_not_found")
    if run.status == "draft":
        raise DomainError(409, "run_not_approved")
    return run


def printable_lines(db: Session, run: PayrollRun, pay_method: str | None = None,
                    property_id: int | None = None) -> list[PayrollLine]:
    """The run's payslips in employee-number order: skipped lines out, optionally only one pay
    method and/or property (as recorded on the line when it was built)."""
    lines = db.scalars(select(PayrollLine).where(PayrollLine.run_id == run.id,
                                                 PayrollLine.skipped.is_(False))
                       .order_by(PayrollLine.id)).all()
    out = []
    for l in lines:
        snap = l.snapshot or {}
        if pay_method and snap.get("pay_method") != pay_method:
            continue
        if property_id is not None and snap.get("property_id") != property_id:
            continue
        out.append(l)
    return sorted(out, key=lambda l: ((l.snapshot or {}).get("number") or "", l.id))


def approved_line(db: Session, line_id: int) -> tuple[PayrollRun, PayrollLine]:
    """The line and its run; 404 unknown, 409 `run_not_approved` for a draft run."""
    line = db.get(PayrollLine, line_id)
    if line is None:
        raise DomainError(404, "line_not_found")
    run = db.get(PayrollRun, line.run_id)
    if run.status == "draft":
        raise DomainError(409, "run_not_approved")
    return run, line


def payslip_data(db: Session, line_id: int, *, company: dict[str, Any] | None = None) -> dict:
    run, line = approved_line(db, line_id)
    snap = line.snapshot or {}
    items = list(db.scalars(select(PayrollLineItem).where(PayrollLineItem.line_id == line.id)
                            .order_by(PayrollLineItem.id)))
    by_code = {i.code: i for i in items if i.kind == "statutory"}
    statutory = [(name, by_code[code].amount) for code, name in STATUTORY_ORDER if code in by_code]
    loans, other = [], []
    for i in items:
        if i.kind != "deduction":
            continue
        if i.loan_id is not None:
            loans.append({"name": i.name, "amount": i.amount,
                          "balance": loan_balance_after(db, i.loan_id, run)})
        else:
            other.append((i.name, i.amount))
    employer = {i.code: i.amount for i in items if i.kind == "employer"}
    reliefs = snap.get("reliefs") or {}
    return {
        "company": company or company_profile(db, line.company_id),
        "period": date(run.year, run.month, 1), "run_kind": run.kind, "sequence": run.sequence,
        "employee": {
            "name": snap.get("full_name") or "", "number": snap.get("number") or "",
            "job_title": snap.get("job_title"), "grade": snap.get("grade"),
            "kra_pin": snap.get("kra_pin"), "nssf_number": snap.get("nssf_number"),
            "sha_number": snap.get("sha_number"), "property": snap.get("property"),
            "pay_method": pay_method_text(snap)},
        "days_worked": line.days_worked, "days_in_month": line.days_in_month,
        "earnings": [(i.name, i.amount) for i in items if i.kind == "earning"],
        "statutory": statutory, "loans": loans, "other": other,
        "reliefs": {"personal": Decimal(reliefs.get("personal", 0)),
                    "insurance": Decimal(reliefs.get("insurance", 0))},
        "employer": [("NSSF", employer.get("NSSF_ER", ZERO)),
                     ("Housing Levy", employer.get("LEVY_ER", ZERO))],
        "gross": line.gross, "total_deductions": line.gross - line.net, "net": line.net,
    }


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", s)


def payslip_filename(data: dict) -> str:
    p = data["period"]
    seq = f"-S{data['sequence']}" if data["run_kind"] == "supplementary" else ""
    return f"Payslip-{_slug(data['employee']['number'] or 'employee')}-{p:%Y-%m}{seq}.pdf"


def payslips_filename(run: PayrollRun) -> str:
    seq = f"-S{run.sequence}" if run.kind == "supplementary" else ""
    return f"Payslips-{run.year}-{run.month:02d}{seq}.pdf"


def payslip_attachment(db: Session, line_id: int,
                       company_id: int | None) -> tuple[str, bytes] | None:
    """(filename, PDF) for a payslip email; None unless the line is `company_id`'s and its run
    is still approved."""
    if company_id is None:
        return None
    line = db.get(PayrollLine, line_id)
    if line is None or line.company_id != company_id:
        return None
    run = db.get(PayrollRun, line.run_id)
    if run.status == "draft" or line.skipped:
        return None
    data = payslip_data(db, line_id)
    return payslip_filename(data), render_payslip_pdf(data)


# --- drawing ---------------------------------------------------------------------------------


def fit_text(c: canvas.Canvas, s: str, width: float, size: float, bold: bool = False) -> str:
    """`s` cut (with "...") so it is at most `width` points wide; "" if not even that fits."""
    font = "Helvetica-Bold" if bold else "Helvetica"
    s = str(s)
    if c.stringWidth(s, font, size) <= width:
        return s
    while s and c.stringWidth(s + "...", font, size) > width:
        s = s[:-1]
    return s + "..." if s else ""


class _Slip:
    """One payslip drawn into a slot: origin top-left, y grows downward in `_y` terms."""

    def __init__(self, c: canvas.Canvas, d: dict, size: float, row: float) -> None:
        self.c, self.d, self.size, self.row = c, d, size, row
        self.x0, self.x1 = 0.0, W - 2 * MARGIN
        self.y = 0.0  # how far down from the slot top we are (positive)

    def _t(self, x, s, *, bold=False, colour=INK, align="left", size=None, dy=0.0):
        c = self.c
        font = "Helvetica-Bold" if bold else "Helvetica"
        c.setFont(font, size or self.size)
        c.setFillColor(colour)
        {"left": c.drawString, "right": c.drawRightString,
         "center": c.drawCentredString}[align](x, -(self.y + dy), s)

    def _fit(self, s: str, width: float, size=None, bold=False) -> str:
        return fit_text(self.c, s, width, size or self.size, bold)

    def _rule(self, colour=LINE):
        self.c.setStrokeColor(colour)
        self.c.line(self.x0, -self.y, self.x1, -self.y)

    # -- sections: each draws at self.y and advances it
    def header(self):
        d, co = self.d, self.d["company"]
        top = self.y
        logo = co.get("logo_file")
        drawn = False
        if logo:
            try:
                img = ImageReader(BytesIO(logo))
                iw, ih = img.getSize()
                s = min(90 / iw, 36 / ih)
                self.c.drawImage(img, self.x0, -(top + ih * s), iw * s, ih * s, mask="auto")
                drawn = True
            except (OSError, ValueError):
                drawn = False
        if not drawn:
            self.c.setFillColor(NAVY)
            self.c.roundRect(self.x0, -(top + 34), 100, 34, 5, stroke=0, fill=1)
            self._t(self.x0 + 50, self._fit(co["name"], 92, 9, True), bold=True, colour=white,
                    align="center", size=9, dy=21)
        self._t(self.x1, "PAYSLIP", bold=True, colour=NAVY, align="right", size=20, dy=18)
        title = f"{d['period']:%B %Y}"
        if d["run_kind"] == "supplementary":
            title += f"  -  Supplementary run {d['sequence']}"
        self._t(self.x1, title, colour=MUTED, align="right", size=self.size + 1, dy=33)
        self.y = top + 44
        contact = "  |  ".join(x for x in (co["name"], co["email"], co["phone"], co["po_box"],
                                            co["address"]) if x)
        self._t(self.x0, self._fit(contact, self.x1 - self.x0, self.size - 1),
                colour=MUTED, size=self.size - 1)
        self.y += 8
        self._rule()
        self.y += 8

    def employee(self):
        e, d = self.d["employee"], self.d
        top = self.y
        number = f"Employee No: {e['number']}"
        room = self.x1 - self.x0 - self.c.stringWidth(number, "Helvetica-Bold", self.size) - 12
        self._t(self.x0, self._fit(e["name"], room, self.size + 3, True), bold=True,
                size=self.size + 3, dy=11)
        role = " | ".join(x for x in (e["job_title"], e["grade"]) if x)
        self._t(self.x1, number, bold=True, align="right", dy=11)
        self.y = top + 17
        mid = self.x0 + (self.x1 - self.x0) / 2
        left = [("Position", role or "-"), ("Property", e["property"] or "-"),
                ("Paid by", e["pay_method"] or "-")]
        right = [("KRA PIN", e["kra_pin"] or "-"), ("NSSF No", e["nssf_number"] or "-"),
                 ("SHA No", e["sha_number"] or "-")]
        if d["days_worked"] is not None and d["days_in_month"]:
            left.append(("Days worked", f"{d['days_worked']} of {d['days_in_month']}"))
        for i in range(max(len(left), len(right))):
            self.y += self.row
            if i < len(left):
                self._t(self.x0, left[i][0], colour=MUTED)
                self._t(mid - 14, self._fit(left[i][1], mid - self.x0 - 80), bold=True, align="right")
            if i < len(right):
                self._t(mid + 14, right[i][0], colour=MUTED)
                self._t(self.x1, self._fit(right[i][1], mid - self.x0 - 80), bold=True, align="right")
        self.y += 8

    def _table(self, x0: float, x1: float, title: str, rows: list[tuple[str, Any, str | None]]):
        """Heading bar then rows (label, amount, note); returns the y after the last row."""
        c = self.c
        y = self.y
        c.setFillColor(NAVY)
        c.roundRect(x0, -(y + self.row + 3), x1 - x0, self.row + 3, 3, stroke=0, fill=1)
        self.y = y
        self._t(x0 + 6, title.upper(), bold=True, colour=white, size=self.size - 1, dy=self.row - 2)
        self._t(x1 - 6, "Amount", bold=True, colour=white, align="right", size=self.size - 1,
                dy=self.row - 2)
        self.y = y + self.row + 3
        for label, amount, note in rows:
            self.y += self.row
            text = label if not note else f"{label}"
            self._t(x0 + 6, self._fit(text, x1 - x0 - 90), dy=-3)
            self._t(x1 - 6, _money(amount), align="right", dy=-3)
            if note:
                self.y += self.row - 3
                self._t(x0 + 14, self._fit(note, x1 - x0 - 30, self.size - 1), colour=MUTED,
                        size=self.size - 1, dy=-3)
            c.setStrokeColor(LINE)
            c.line(x0, -(self.y + 2), x1, -(self.y + 2))
        end = self.y
        self.y = y
        return end

    def tables(self):
        d = self.d
        gap = 14
        mid = self.x0 + (self.x1 - self.x0) / 2
        earn = [(n, a, None) for n, a in d["earnings"]]
        ded = [(n, a, None) for n, a in d["statutory"]]
        for ln in d["loans"]:
            ded.append((ln["name"], ln["amount"], f"Balance after this run: {_money(ln['balance'])}"))
        ded += [(n, a, None) for n, a in d["other"]]
        e_end = self._table(self.x0, mid - gap / 2, "Earnings", earn)
        d_end = self._table(mid + gap / 2, self.x1, "Deductions", ded)
        self.y = max(e_end, d_end) + 8

    def reliefs_and_employer(self):
        d = self.d
        rel = d["reliefs"]
        # Like every other section: advance a row first, then draw on that baseline. (Drawing at
        # the bare `self.y` put the baseline only ~8pt under the last table row's separator.)
        self.y += self.row
        self._t(self.x0, "Reliefs (reduce PAYE)", bold=True, colour=NAVY, size=self.size - 1)
        self._t(self.x1, f"Personal relief {_money(rel['personal'])}    "
                         f"Insurance relief {_money(rel['insurance'])}", align="right")
        self.y += self.row
        er = "    ".join(f"{n} {_money(a)}" for n, a in d["employer"])
        self._t(self.x0, "Employer contributions (not deducted)", bold=True, colour=NAVY,
                size=self.size - 1)
        self._t(self.x1, er, align="right")
        self.y += 10

    def totals(self):
        d = self.d
        h = self.row * 3 + 14
        self.c.setFillColor(PANEL)
        self.c.setStrokeColor(LINE)
        self.c.roundRect(self.x0, -(self.y + h), self.x1 - self.x0, h, 5, stroke=1, fill=1)
        r = self.x1 - 10
        self.y += self.row + 1
        self._t(self.x0 + 10, "Gross pay", colour=MUTED)
        self._t(r, _money(d["gross"]), align="right")
        self.y += self.row
        self._t(self.x0 + 10, "Total deductions", colour=MUTED)
        self._t(r, _money(d["total_deductions"]), align="right")
        self.y += self.row + 3
        self._t(self.x0 + 10, "NET PAY", bold=True, colour=NAVY, size=self.size + 3)
        self._t(r, _money(d["net"]), bold=True, colour=NAVY, align="right", size=self.size + 3)
        self.y += 10
        self._t(self.x1, "Amounts in KSh", colour=MUTED, align="right", size=self.size - 2, dy=10)
        self.y += 10

    def draw(self) -> float:
        self.header()
        self.employee()
        self.tables()
        self.reliefs_and_employer()
        self.totals()
        return self.y


def _height(d: dict, size: float, row: float) -> float:
    """The slip's height in points at this size (a throwaway draw on a scratch canvas)."""
    scratch = canvas.Canvas(BytesIO(), pagesize=A4)
    return _Slip(scratch, d, size, row).draw()


def _draw_slip(c: canvas.Canvas, d: dict, top: float, avail: float, size: float, row: float) -> None:
    need = _height(d, size, row)
    scale = min(1.0, avail / need)
    c.saveState()
    c.translate(MARGIN, top)
    c.scale(scale, scale)
    _Slip(c, d, size, row).draw()
    c.restoreState()


def render_payslips_pdf(datas: list[dict], per_page: Literal[1, 2] = 1) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle("Payslips")
    if datas:
        c.setAuthor(datas[0]["company"]["name"])
    c.setCreator("TenMS")
    if per_page == 1:
        size, row, slot = 10, 17.0, H - 2 * MARGIN
    else:
        size, row, slot = 8.5, 13.0, H / 2 - 1.5 * MARGIN
    for i in range(0, max(len(datas), 1), per_page):
        for j, d in enumerate(datas[i:i + per_page]):
            top = H - MARGIN - j * (H / 2)
            _draw_slip(c, d, top, slot, size, row)
        if per_page == 2 and len(datas[i:i + per_page]) == 2:
            c.setStrokeColor(LINE)
            c.setDash(4, 3)
            c.line(MARGIN, H / 2, W - MARGIN, H / 2)
            c.setDash()
        c.setFont("Helvetica", 7)
        c.setFillColor(MUTED)
        c.drawRightString(W - MARGIN, 22, f"Printed {datetime.now(clock.TZ):%d %b %Y, %H:%M}")
        c.showPage()
    c.save()
    return buf.getvalue()


def render_payslip_pdf(data: dict) -> bytes:
    pdf = render_payslips_pdf([data], 1)
    return pdf
