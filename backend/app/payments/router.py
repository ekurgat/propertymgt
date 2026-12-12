from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app import clock
from app.audit import write_audit
from app.auth.deps import CompanyContext, require_perm, require_role
from app.billing import service
from app.config import get_settings
from app.emailer import EmailSender, get_after_commit_sender
from app.errors import DomainError
from app.models import (
    Company,
    Invoice,
    Payment,
    Property,
    StatementImport,
    Tenancy,
    Tenant,
    Unit,
)
from app.payments import statements
from app.payments.matching import attach_suggestions
from app.payments.schemas import (
    AssignIn,
    PaymentIn,
    PaymentRow,
    PaymentStatus,
    ReverseIn,
    StatementOut,
)

router = APIRouter(prefix="/api", tags=["payments"])

Ctx = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
CanPaymentsView = Annotated[CompanyContext, Depends(require_perm("payments.view"))]
CanPaymentsRecord = Annotated[CompanyContext, Depends(require_perm("payments.record"))]
CanPaymentsReverse = Annotated[CompanyContext, Depends(require_perm("payments.reverse"))]
Sender = Annotated[EmailSender, Depends(get_after_commit_sender)]  # sent after commit


def _rows_stmt() -> Select:
    """Payments with their (optional) tenancy, tenant, unit, property and invoice."""
    return (
        select(Payment, Tenancy, Tenant, Unit, Property, Invoice.number)
        .outerjoin(Tenancy, Tenancy.id == Payment.tenancy_id)
        .outerjoin(Tenant, Tenant.id == Tenancy.tenant_id)
        .outerjoin(Unit, Unit.id == Tenancy.unit_id)
        .outerjoin(Property, Property.id == Unit.property_id)
        .outerjoin(Invoice, Invoice.id == Payment.invoice_id)
    )


def _row(p: Payment, ty, tn, u, pr, invoice_number) -> PaymentRow:
    return PaymentRow(
        id=p.id, amount=p.amount, paid_at=p.paid_at, method=p.method, reference=p.reference,
        account_ref=p.account_ref, payer_name=p.payer_name, payer_phone=p.payer_phone,
        source=p.source, status=p.status, reversal_reason=p.reversal_reason,
        statement_import_id=p.statement_import_id, created_at=p.created_at,
        tenancy_id=p.tenancy_id, account_number=ty.account_number if ty else None,
        tenant_id=tn.id if tn else None, tenant_name=tn.full_name if tn else None,
        unit_label=u.label if u else None, property_name=pr.name if pr else None,
        invoice_id=p.invoice_id, invoice_number=invoice_number,
    )


def payment_rows(db: Session, *conds, limit: int | None = None) -> list[PaymentRow]:
    stmt = _rows_stmt().where(*conds).order_by(Payment.paid_at.desc(), Payment.id.desc())
    if limit:
        stmt = stmt.limit(limit)
    return attach_suggestions(db, [_row(*r) for r in db.execute(stmt)])


def _payment_row(db: Session, payment_id: int) -> PaymentRow:
    return payment_rows(db, Payment.id == payment_id)[0]


def like(q: str) -> str:
    """ILIKE pattern for a search text, with %, _ and \\ taken literally."""
    escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _audit(ctx: CompanyContext, action: str, eid: int, data: dict) -> None:
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id, action=action,
                entity_type="statement_import", entity_id=eid, data=data)


def _local_start(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=clock.TZ)


def notify_payment(db: Session, payment: Payment, sender: EmailSender) -> None:
    """'Payment received' email to the tenant (if they have an email), after commit."""
    tenant = db.scalar(select(Tenant).join(Tenancy, Tenancy.tenant_id == Tenant.id)
                       .where(Tenancy.id == payment.tenancy_id))
    if tenant is None or not tenant.email:
        return
    company = db.get(Company, payment.company_id)
    balance = service.tenancy_balance(db, payment.tenancy_id)
    ref = f" (ref {payment.reference})" if payment.reference else ""
    when = payment.paid_at.astimezone(clock.TZ)
    sender.send(
        tenant.email,
        f"Payment received: KSh {payment.amount:,.2f}",
        f"Dear {tenant.full_name},\n\n"
        f"{company.name} has received your payment of KSh {payment.amount:,.2f}{ref} "
        f"on {when:%d %b %Y %H:%M}.\n"
        + (f"Your balance is now KSh {balance:,.2f}.\n" if balance > 0 else
           f"Your account is fully paid (credit KSh {-balance:,.2f}).\n" if balance < 0 else
           "Your account is fully paid.\n")
        + f"\nSee your statement in the tenant portal: "
          f"{get_settings().frontend_base_url}/portal\n",
    )


# ---------------------------------------------------------------- payments

@router.get("/payments", response_model=list[PaymentRow])
def list_payments(
    ctx: CanPaymentsView, status: PaymentStatus | None = None, q: str | None = None,
    from_: Annotated[date | None, Query(alias="from")] = None, to: date | None = None,
) -> list[PaymentRow]:
    """Newest first. `from`/`to` are inclusive Nairobi dates of paid_at. `q` searches the
    reference, payer, account typed by the payer, tenant, account number and unit."""
    conds = []
    if status:
        conds.append(Payment.status == status)
    if from_:
        conds.append(Payment.paid_at >= _local_start(from_))
    if to:
        conds.append(Payment.paid_at < _local_start(to + timedelta(days=1)))
    if q and q.strip():
        pat = like(q)
        conds.append(or_(*(c.ilike(pat, escape="\\") for c in (
            Payment.reference, Payment.payer_name, Payment.payer_phone, Payment.account_ref,
            Tenant.full_name, Tenancy.account_number, Unit.label))))
    return payment_rows(ctx.db, *conds)


@router.post("/payments", response_model=PaymentRow, status_code=201)
def create_payment(body: PaymentIn, ctx: CanPaymentsRecord, sender: Sender) -> PaymentRow:
    paid_at = body.paid_at if body.paid_at.tzinfo else body.paid_at.replace(tzinfo=clock.TZ)
    if paid_at > datetime.now(UTC) + timedelta(days=1):
        raise DomainError(422, "paid_at_in_future")
    p = service.record_payment(
        ctx.db, tenancy_id=body.tenancy_id, amount=body.amount, paid_at=paid_at,
        method=body.method, reference=body.reference, payer_name=body.payer_name,
        payer_phone=body.payer_phone, source="manual", actor_user_id=ctx.user.id)
    notify_payment(ctx.db, p, sender)
    return _payment_row(ctx.db, p.id)


@router.post("/payments/{payment_id}/assign", response_model=PaymentRow)
def assign_payment(payment_id: int, body: AssignIn, ctx: CanPaymentsRecord, sender: Sender) -> PaymentRow:
    p = service.assign_payment(ctx.db, payment_id, tenancy_id=body.tenancy_id,
                               actor_user_id=ctx.user.id)
    notify_payment(ctx.db, p, sender)
    return _payment_row(ctx.db, p.id)


@router.post("/payments/{payment_id}/reverse", response_model=PaymentRow)
def reverse_payment(payment_id: int, body: ReverseIn, ctx: CanPaymentsReverse) -> PaymentRow:
    p = service.reverse_payment(ctx.db, payment_id, reason=body.reason,
                                actor_user_id=ctx.user.id)
    return _payment_row(ctx.db, p.id)


# ---------------------------------------------------------------- statements

@router.post("/statements", response_model=StatementOut, status_code=201)
def upload_statement(ctx: CanPaymentsRecord, file: Annotated[UploadFile, File()]) -> StatementOut:
    """M-Pesa PayBill statement (CSV or XLSX, ≤ 5 MB, ≤ 20,000 rows) → stored preview with
    classified rows. A Content-Length over the limit is refused before the body is read
    (`upload_limit` middleware in main.py). 413 file_too_large, 415 unsupported_file, 422 statement_header_not_found /
    statement_columns_missing."""
    content = file.file.read(statements.MAX_BYTES + 1)
    if len(content) > statements.MAX_BYTES:
        raise DomainError(413, "file_too_large")
    imp = statements.preview(ctx.db, company_id=ctx.company_id, user_id=ctx.user.id,
                             filename=file.filename or "statement", content=content)
    out = StatementOut.from_rows(imp, imp.rows)
    _audit(ctx, "statement.uploaded", imp.id,
           {"filename": imp.filename, **out.counts.model_dump()})
    return out


@router.get("/statements/{import_id}", response_model=StatementOut)
def get_statement(import_id: int, ctx: CanPaymentsRecord) -> StatementOut:
    imp = ctx.db.get(StatementImport, import_id)
    if imp is None:
        raise DomainError(404, "not_found")
    return StatementOut.from_rows(imp, imp.rows)


@router.post("/statements/{import_id}/commit", response_model=StatementOut)
def commit_statement(import_id: int, ctx: CanPaymentsRecord, sender: Sender) -> StatementOut:
    imp, matched = statements.commit(ctx.db, import_id, actor_user_id=ctx.user.id)
    out = StatementOut.from_rows(imp, imp.rows)
    _audit(ctx, "statement.committed", imp.id, out.counts.model_dump())
    for p in matched:
        notify_payment(ctx.db, p, sender)
    return out

