"""Payment lists and mark paid for approved payroll runs.

TenMS does not move money: it produces the lists the company pays from (an M-Pesa bulk list, a
bank transfer list, a cash list to sign) and records who was paid. Every figure and destination
comes from the approved run's line (net and snapshot), never from the live employee.
"""

import csv
from datetime import UTC, date, datetime
from decimal import Decimal
from io import StringIO

from fastapi import Response
from sqlalchemy import select

from app.audit import write_audit
from app.errors import DomainError
from app.exports.router import XLSX, ExportColumn, TableExportIn, build_xlsx
from app.models import Company, PayrollLine, PayrollRun
from app.payroll import runs
from app.reports import pdf

ZERO = Decimal(0)
# Kept in one place so the client's own upload template can be swapped in later.
MPESA_COLUMNS = ("Name", "Phone", "Amount")
BANK_COLUMNS = ("Name", "Bank", "Branch", "Account number", "Account name", "Amount")
CASH_COLUMNS = ("No.", "Employee no.", "Name", "Amount", "Signature")
_NUMERIC = {"Amount"}
METHOD_LABELS = {"mpesa": "M-Pesa", "bank": "Bank transfer", "cash": "Cash"}


def _plain(v: Decimal) -> str:
    return f"{runs.q(v):.2f}"


def _lines(db, run: PayrollRun, method: str) -> list[PayrollLine]:
    rows = db.scalars(select(PayrollLine).where(
        PayrollLine.run_id == run.id, PayrollLine.skipped.is_(False), PayrollLine.net > 0)).all()
    rows = [l for l in rows if (l.snapshot or {}).get("pay_method") == method]
    return sorted(rows, key=lambda l: ((l.snapshot or {}).get("number") or "", l.id))


def _phone(snap: dict) -> str:
    return snap.get("mpesa_destination") or snap.get("mpesa_number") or snap.get("phone") or ""


def _rows(method: str, lines: list[PayrollLine]) -> list[list[str]]:
    out = []
    for n, l in enumerate(lines, start=1):
        s, amount = l.snapshot or {}, _plain(l.net)
        name = s.get("full_name") or ""
        if method == "mpesa":
            out.append([name, _phone(s), amount])
        elif method == "bank":
            out.append([name, s.get("bank_name") or "", s.get("bank_branch") or "",
                        s.get("bank_account_number") or "", s.get("bank_account_name") or "", amount])
        else:
            out.append([str(n), str(s.get("number") or ""), name, amount, ""])
    return out


def _check_destinations(lines: list[PayrollLine]) -> None:
    missing = runs.missing_destinations(lines)
    if missing:
        raise DomainError(409, "payment_destination_missing", employees=missing)


def _safe_cell(v: str) -> str:
    """CSV text that a spreadsheet would read as a formula gets a leading quote."""
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def _render_pdf(db, run, title: str, headers, rows, total_row, method: str) -> bytes:
    cash = method == "cash"
    weights = {"No.": 0.6, "Employee no.": 1.4, "Name": 3.0, "Amount": 1.6, "Signature": 4.5}
    cols = [pdf.Col(field=str(i), label=h, kind="money" if h in _NUMERIC else "text",
                    width=weights[h] if cash else 1.0 if h in _NUMERIC else 2.0)
            for i, h in enumerate(headers)]
    n = len(rows)
    report = pdf.Report(
        company_name=db.get(Company, run.company_id).name, title=title,
        subtitle=[f"{n} record{'' if n == 1 else 's'}"],
        blocks=[pdf.Table(columns=cols, rows=rows, totals=total_row,
                          row_height=40 if cash else None)])
    return pdf.render(report)


def payment_filename(run: PayrollRun, method: str, ext: str) -> str:
    seq = f"-S{run.sequence}" if run.sequence > 1 else ""
    return f"Payroll-{run.year}-{run.month:02d}{seq}-{method}.{ext}"


def payment_list(db, run_id: int, method: str, fmt: str | None) -> Response:
    run = runs.get_run(db, run_id)
    if run.status == "draft":
        raise DomainError(409, "run_not_approved")
    fmt = fmt or ("pdf" if method == "cash" else "csv")
    headers = {"mpesa": MPESA_COLUMNS, "bank": BANK_COLUMNS, "cash": CASH_COLUMNS}[method]
    lines = _lines(db, run, method)
    _check_destinations(lines)
    rows = _rows(method, lines)
    name = payment_filename(run, method, fmt)
    if fmt == "csv":  # a clean upload file: header and payees only, no total row
        buf = StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow(headers)
        for r in rows:
            w.writerow([v if h in _NUMERIC else _safe_cell(v) for h, v in zip(headers, r, strict=True)])
        return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})
    total = sum((l.net for l in lines), ZERO)
    amount_i = headers.index("Amount")
    total_row = [""] * len(headers)
    total_row[0 if method != "cash" else 2] = "Total"
    total_row[amount_i] = _plain(total)
    title = f"{METHOD_LABELS[method]} payroll {date(run.year, run.month, 1):%B %Y}"
    if run.sequence > 1:
        title += f" (supplementary {run.sequence - 1})"
    cols = [ExportColumn(label=h, numeric=h in _NUMERIC) for h in headers]
    if fmt == "xlsx":
        body = TableExportIn(format="xlsx", title=title, columns=cols, rows=[*rows, total_row])
        return Response(build_xlsx(body), media_type=XLSX,
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})
    pdf_rows = [r[:amount_i] + [f"{Decimal(r[amount_i]):,.2f}"] + r[amount_i + 1:] for r in rows]
    total_row[amount_i] = f"{total:,.2f}"
    return Response(_render_pdf(db, run, title, headers, pdf_rows, total_row, method),
                    media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{name}"'})


def mark_paid(ctx, run_id: int, method: str | None, line_ids: list[int] | None,
              reference: str | None) -> dict:
    db = ctx.db
    if (method is None) == (line_ids is None):
        raise DomainError(422, "method_or_lines_required")
    run = runs.lock_run(db, run_id)
    if run.status == "draft":
        raise DomainError(409, "run_not_approved")
    payable = [l for l in db.scalars(select(PayrollLine).where(
        PayrollLine.run_id == run.id, PayrollLine.skipped.is_(False), PayrollLine.net > 0)
        .with_for_update().order_by(PayrollLine.id))]
    if method is not None:
        targets = [l for l in payable if (l.snapshot or {}).get("pay_method") == method]
        _check_destinations(targets)
    else:
        wanted = set(line_ids)
        in_run = {l.id: l for l in payable}
        if not wanted <= set(in_run):
            raise DomainError(404, "line_not_found")
        targets = [in_run[i] for i in sorted(wanted)]
    now = datetime.now(UTC)
    marked = already = 0
    for l in targets:
        if l.paid_at is not None:
            already += 1
            continue
        l.paid_at, l.paid_by, l.payment_ref = now, ctx.user.id, reference or None
        marked += 1
    db.flush()
    if all(l.paid_at is not None for l in payable):
        run.status = "paid"
    db.flush()
    write_audit(db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="payroll.lines.marked_paid", entity_type="payroll_run", entity_id=run.id,
                data={"count": marked, "method": method, "reference": reference})
    return {"marked": marked, "already_paid": already, "run_status": run.status}
