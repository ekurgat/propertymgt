"""Statement of account for one tenancy (staff tenant page and tenant portal).

The rows are the tenancy's ledger entries (as GET /api/tenancies/{id}/ledger gives them,
ordered by entry_date, id) dated within [first, last], preceded by an opening-balance row
(entry_type/category "balance_bf", id 0) carrying the balance of every earlier entry.
Running balances continue from the opening balance. Positive amounts are debits, negative
credits.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.billing.service import ZERO
from app.errors import DomainError
from app.models import Company, LedgerEntry, Property, Tenancy, Tenant, Unit
from app.reports import pdf

ENTRY_FIELDS = ("id", "entry_date", "entry_type", "category", "amount", "description",
                "invoice_id", "payment_id")


def statement_rows(db: Session, tenancy: Tenancy, first: date | None,
                   last: date | None) -> list[dict]:
    if first and last and first > last:
        raise DomainError(422, "invalid_date_range")
    entries = db.scalars(
        select(LedgerEntry).where(LedgerEntry.tenancy_id == tenancy.id)
        .order_by(LedgerEntry.entry_date, LedgerEntry.id)
    ).all()
    opening = sum((e.amount for e in entries if first and e.entry_date < first), ZERO)
    shown = [e for e in entries
             if (first is None or e.entry_date >= first) and (last is None or e.entry_date <= last)]
    opening_on = first or (shown[0].entry_date if shown else tenancy.start_date)
    rows = [{"id": 0, "entry_date": opening_on, "entry_type": "balance_bf",
             "category": "balance_bf", "amount": opening, "description": "Opening balance",
             "invoice_id": None, "payment_id": None, "balance": opening}]
    running = opening
    for e in shown:
        running += e.amount
        rows.append({**{k: getattr(e, k) for k in ENTRY_FIELDS}, "balance": running})
    return rows


def _describe(row: dict) -> str:
    return row["description"] or row["category"].replace("_", " ").capitalize()


def statement_pdf(db: Session, tenancy: Tenancy, rows: list[dict], first: date | None,
                  last: date | None) -> bytes:
    tenant = db.get(Tenant, tenancy.tenant_id)
    unit = db.get(Unit, tenancy.unit_id)
    prop = db.get(Property, unit.property_id)
    company = db.get(Company, tenancy.company_id)
    opening, closing = rows[0]["balance"], rows[-1]["balance"]
    period_from = pdf.fmt_day(first) if first else pdf.fmt_day(rows[0]["entry_date"])
    period_to = pdf.fmt_day(last) if last else "today"
    body = rows[1:]
    debits = sum((r["amount"] for r in body if r["amount"] > 0), ZERO)
    credits = -sum((r["amount"] for r in body if r["amount"] < 0), ZERO)

    def cells(r: dict, label: str | None = None) -> list[str]:
        a: Decimal = r["amount"]
        return [pdf.fmt_day(r["entry_date"]), label or _describe(r),
                pdf.fmt_money(a) if a > 0 and label is None else "",
                pdf.fmt_money(-a) if a < 0 and label is None else "",
                pdf.fmt_money(r["balance"])]

    columns = [pdf.Col("date", "Date", width=1.1), pdf.Col("description", "Description",
                                                           width=3.4),
               pdf.Col("debit", "Debit", "money", 1.2), pdf.Col("credit", "Credit", "money", 1.2),
               pdf.Col("balance", "Balance", "money", 1.3)]
    table = pdf.Table(
        columns=columns,
        rows=[cells(rows[0], "Opening balance"), *(cells(r) for r in body)],
        totals=["", "Closing balance", pdf.fmt_money(debits), pdf.fmt_money(credits),
                pdf.fmt_money(closing)],
    )
    details = pdf.Kpis(per_row=4, items=[
        ("Tenant", tenant.full_name), ("Account", tenancy.account_number),
        ("Property", prop.name), ("Unit", unit.label),
        ("Period", f"{period_from} – {period_to}"),
        ("Opening balance", f"KSh {pdf.fmt_money(opening)}"),
        ("Closing balance", f"KSh {pdf.fmt_money(closing)}"),
        ("Status", tenancy.status.capitalize()),
    ])
    return pdf.render(pdf.Report(
        company_name=company.name, title="Statement of account",
        subtitle=[f"{tenant.full_name} · {tenancy.account_number} · {prop.name} {unit.label}"],
        blocks=[details, table]))
