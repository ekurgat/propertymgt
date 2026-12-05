"""M-Pesa PayBill statement import: parse (CSV/XLSX) → classify → preview → commit.

Parsing is pure (no DB). Classification and commit run under the caller's RLS context.
"""

import csv
import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.billing import service
from app.billing.service import money
from app.errors import DomainError
from app.models import Payment, StatementImport, Tenancy, Tenant, Unit
from app.tenants.service import account_key_sql, normalise_account

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20_000  # more rows than this → 413 file_too_large

# normalised header → field. Normalising: lower case, single spaces, no trailing '.'
HEADERS = {
    "receipt no": "reference",
    "completion time": "paid_at",
    "details": "details",
    "transaction status": "status",
    "paid in": "paid_in",
    "a/c no": "account",
    "account no": "account",
    "account number": "account",
    "other party info": "other_party",
}
REQUIRED = ("reference", "paid_at", "paid_in")
DATE_FORMATS = (
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y/%m/%d %H:%M:%S",
    "%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M",
    "%d/%m/%Y %I:%M:%S %p", "%d/%m/%Y %I:%M %p", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d",
    "%d/%m/%Y",
)


def _norm(h: Any) -> str:
    return re.sub(r"\s+", " ", str(h or "")).strip().lower().rstrip(".").strip()


def _text(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def read_table(filename: str, content: bytes) -> list[list[Any]]:
    """Rows of the first sheet (XLSX) or of the CSV. 415 unsupported_file otherwise."""
    name = (filename or "").lower()
    if name.endswith(".xlsx") or content.startswith(b"PK\x03\x04"):
        from openpyxl import load_workbook  # lazy: only needed for XLSX uploads

        try:
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as e:  # any unreadable workbook
            raise DomainError(415, "unsupported_file") from e
        try:
            return _capped(wb.worksheets[0].iter_rows(values_only=True))
        finally:
            wb.close()
    if not name.endswith((".csv", ".txt")) or b"\x00" in content[:4096]:
        raise DomainError(415, "unsupported_file")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("latin-1")
    return _capped(csv.reader(io.StringIO(text)))


def _capped(rows) -> list[list[Any]]:
    """The rows as lists; 413 file_too_large past MAX_ROWS (read lazily, so a huge sheet is
    never loaded whole)."""
    out = []
    for row in rows:
        if len(out) >= MAX_ROWS:
            raise DomainError(413, "file_too_large")
        out.append(list(row))
    return out


def parse_datetime(v: Any) -> datetime | None:
    """Completion Time as an aware datetime; naive values are Africa/Nairobi local time."""
    if isinstance(v, datetime):
        dt = v
    else:
        s = _text(v)
        if s is None:
            return None
        dt = None
        for fmt in DATE_FORMATS:
            try:
                dt = datetime.strptime(s, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            return None
    return dt.replace(tzinfo=clock.TZ) if dt.tzinfo is None else dt


def parse_amount(v: Any) -> Decimal | None:
    """'1,234.50' → Decimal('1234.50'); blank → 0; unparseable → None."""
    if isinstance(v, (int, float, Decimal)):
        return money(Decimal(str(v)))
    s = (_text(v) or "").replace(",", "").replace(" ", "")
    if not s:
        return Decimal("0.00")
    try:
        return money(Decimal(s))
    except InvalidOperation:
        return None


def split_other_party(v: Any) -> tuple[str | None, str | None]:
    """'254722000111 - JOHN DOE' → (phone, name). A left part that is not phone-like (digits,
    '*', '+') means the whole text is the name."""
    s = _text(v)
    if s is None:
        return None, None
    left, sep, right = s.partition(" - ")
    if sep and re.fullmatch(r"[\d*+ ]{6,}", left.strip()):
        return left.strip(), _text(right)
    return None, s


def parse_statement(table: list[list[Any]]) -> list[dict]:
    """Statement rows → payment candidates (status 'candidate' or 'invalid' with a reason).

    The header row is the first row with a cell starting "Receipt No". Only rows whose
    Transaction Status is Completed (when that column exists) and whose Paid In is > 0 are
    kept; others (withdrawals, charges, failed) are skipped. 422 statement_header_not_found /
    statement_columns_missing.
    """
    header_at = next((i for i, row in enumerate(table)
                      if any(_norm(c).startswith("receipt no") for c in row)), None)
    if header_at is None:
        raise DomainError(422, "statement_header_not_found")
    cols: dict[str, int] = {}
    for j, h in enumerate(table[header_at]):
        field = HEADERS.get(_norm(h))
        if field and field not in cols:
            cols[field] = j
    if any(f not in cols for f in REQUIRED):
        raise DomainError(422, "statement_columns_missing")

    def cell(row: list[Any], field: str) -> Any:
        j = cols.get(field)
        return row[j] if j is not None and j < len(row) else None

    out = []
    for i, row in enumerate(table[header_at + 1:], start=header_at + 2):
        if not any(_text(c) for c in row):
            continue
        status = _text(cell(row, "status"))
        if "status" in cols and (status or "").lower() != "completed":
            continue
        amount = parse_amount(cell(row, "paid_in"))
        if amount is not None and amount <= 0:
            continue
        phone, name = split_other_party(cell(row, "other_party"))
        paid_at = parse_datetime(cell(row, "paid_at"))
        reference = _text(cell(row, "reference"))
        reason = ("missing_reference" if reference is None else
                  "invalid_amount" if amount is None else
                  "invalid_date" if paid_at is None else None)
        out.append({
            "line": i, "reference": reference.upper() if reference else None,
            "paid_at": paid_at.isoformat() if paid_at else None,
            "amount": str(amount) if amount is not None else None,
            "account_ref": _text(cell(row, "account")), "payer_name": name,
            "payer_phone": phone, "details": _text(cell(row, "details")),
            "status": "invalid" if reason else "candidate", "reason": reason,
        })
    return out


def _tenancies_by_account(db: Session, accounts: set[str]) -> dict[str, tuple]:
    """normalised account (`normalise_account`) → (tenancy_id, tenant name, account number,
    unit label). An active tenancy wins over an ended one with the same account number."""
    if not accounts:
        return {}
    key = account_key_sql()
    rows = db.execute(
        select(key, Tenancy.id, Tenant.full_name, Tenancy.account_number, Unit.label)
        .join(Tenant, Tenant.id == Tenancy.tenant_id).join(Unit, Unit.id == Tenancy.unit_id)
        .where(key.in_(accounts))
        .order_by((Tenancy.status == "active").asc(), Tenancy.id)  # last one wins below
    ).all()
    return {k: rest for k, *rest in rows}


def classify(db: Session, rows: list[dict]) -> list[dict]:
    """Set each valid row's status: duplicate (reference already in the company's payments, or
    repeated earlier in the same file), matched (A/C No. = a tenancy's account number by
    `normalise_account`: case-insensitive, all whitespace removed, as Daraja) or unmatched. Invalid rows are kept as they are."""
    refs = {r["reference"] for r in rows if r["status"] != "invalid"}
    existing = set(db.scalars(
        select(func.upper(Payment.reference)).where(func.upper(Payment.reference).in_(refs))
    )) if refs else set()
    accounts = {k for r in rows if (k := normalise_account(r.get("account_ref")))}
    by_account = _tenancies_by_account(db, accounts)
    seen: set[str] = set()
    for r in rows:
        if r["status"] == "invalid":
            continue
        r.update(status=None, reason=None, tenancy_id=None, tenant_name=None,
                 account_number=None, unit_label=None)
        ref = r["reference"]
        if ref in existing:
            r.update(status="duplicate", reason="reference_exists")
        elif ref in seen:
            r.update(status="duplicate", reason="repeated_in_file")
        else:
            key = normalise_account(r.get("account_ref"))
            match = by_account.get(key) if key else None
            if match:
                tid, name, acc, unit = match
                r.update(status="matched", tenancy_id=tid, tenant_name=name,
                         account_number=acc, unit_label=unit)
            else:
                r["status"] = "unmatched"
        seen.add(ref)
    return rows


def preview(db: Session, *, company_id: int, user_id: int, filename: str,
            content: bytes) -> StatementImport:
    """Parse and classify an upload and store it as a `preview` import (no payments yet)."""
    rows = classify(db, parse_statement(read_table(filename, content)))
    imp = StatementImport(company_id=company_id, filename=filename[:255] or "statement",
                          uploaded_by=user_id, status="preview", rows=rows)
    db.add(imp)
    db.flush()
    db.refresh(imp)
    return imp


def commit(db: Session, import_id: int, *, actor_user_id: int) -> tuple[StatementImport,
                                                                         list[Payment]]:
    """Create the payments of a preview import (source 'statement', method 'mpesa').

    Rows are re-classified first (payments recorded since the preview become duplicates,
    tenancies enrolled since then match). matched → `service.record_payment`, unmatched →
    `service.record_unmatched_payment` (suspense). The tenancies are locked up front in id
    order (lock order) and rows are inserted in reference order. A duplicate_reference raised by the unique index (a concurrent
    insert) turns the row into a duplicate. 409 statement_committed. Returns the import and
    the matched payments (for the emails).
    """
    imp = db.scalars(select(StatementImport).where(StatementImport.id == import_id)
                     .with_for_update().execution_options(populate_existing=True)).first()
    if imp is None:
        raise DomainError(404, "not_found")
    if imp.status != "preview":
        raise DomainError(409, "statement_committed")
    rows = classify(db, [dict(r) for r in imp.rows])
    # tenancies first (lock order), then the inserts in reference order: two imports sharing
    # receipts wait on the same unique-index entries in the same order (no deadlock)
    service.lock_tenancies(db, sorted({r["tenancy_id"] for r in rows
                                       if r["status"] == "matched"}))
    matched: list[Payment] = []
    for r in sorted(rows, key=lambda r: r["reference"] or ""):
        if r["status"] not in ("matched", "unmatched"):
            continue
        common = {"amount": Decimal(r["amount"]), "paid_at": datetime.fromisoformat(r["paid_at"]),
                  "method": "mpesa", "reference": r["reference"],
                  "account_ref": r["account_ref"], "payer_name": r["payer_name"],
                  "payer_phone": r["payer_phone"], "source": "statement",
                  "statement_import_id": imp.id, "actor_user_id": actor_user_id}
        try:
            if r["status"] == "matched":
                p = service.record_payment(db, tenancy_id=r["tenancy_id"], **common)
                matched.append(p)
            else:
                p = service.record_unmatched_payment(db, **common)
        except DomainError as e:
            if e.code != "duplicate_reference":
                raise
            r.update(status="duplicate", reason="reference_exists", tenancy_id=None)
            continue
        r["payment_id"] = p.id
    imp.rows, imp.status, imp.committed_at = rows, "committed", func.now()
    db.flush()
    db.refresh(imp)
    return imp, matched
