import calendar
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError

from app import clock
from app.audit import write_audit
from app.auth.deps import CompanyContext, require_perm, require_role
from app.billing import service
from app.billing.service import LineSpec, money
from app.emailer import EmailSender, get_after_commit_sender
from app.errors import DomainError
from app.models import (
    BillingRun,
    Company,
    Invoice,
    LatePenalty,
    LedgerEntry,
    Membership,
    MeterReading,
    MoveOutCharge,
    Payment,
    Property,
    Tenancy,
    TenancyCharge,
    Tenant,
    Unit,
)
from app.readings import service as readings
from app.staff.router import create_invitation
from app.tenants.documents import agreement_out, find_agreement
from app.tenants.schemas import (
    ApplyDepositIn,
    ChargeIn,
    ChargeOut,
    EndIn,
    EndOut,
    EnrolIn,
    EnrolOut,
    InvoiceSummary,
    LedgerEntryOut,
    MoveOutChargeIn,
    MoveOutChargeOut,
    MoveOutChargePatch,
    PaymentOut,
    ReadingOut,
    RefundIn,
    TenancyOut,
    TenancyPatch,
    TenantDetail,
    TenantListItem,
    TenantPatch,
)
from app.tenants.service import TENANT_FIELDS, account_taken, flush_tenancy

router = APIRouter(prefix="/api", tags=["tenants"])

Ctx = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
CanTenantsViewOrPaymentsRecord = Annotated[CompanyContext, Depends(require_perm("tenants.view", "payments.record"))]
CanTenantsView = Annotated[CompanyContext, Depends(require_perm("tenants.view"))]
CanTenantsManage = Annotated[CompanyContext, Depends(require_perm("tenants.manage"))]
CanTenanciesEnd = Annotated[CompanyContext, Depends(require_perm("tenancies.end"))]
Sender = Annotated[EmailSender, Depends(get_after_commit_sender)]  # sent after commit


# ---------------------------------------------------------------- helpers

def _audit(ctx: CompanyContext, action: str, etype: str, eid: int, data=None) -> None:
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id, action=action,
                entity_type=etype, entity_id=eid, data=data)


def _get_tenant(ctx: CompanyContext, tid: int) -> Tenant:
    t = ctx.db.get(Tenant, tid)  # RLS hides other companies' rows
    if t is None:
        raise DomainError(404, "not_found")
    return t


def _get_tenancy(ctx: CompanyContext, tid: int, *, lock: bool = False) -> Tenancy:
    t = ctx.db.get(Tenancy, tid, with_for_update=lock)
    if t is None:
        raise DomainError(404, "not_found")
    return t


def _flush_unique(ctx: CompanyContext, code: str) -> None:
    try:
        with ctx.db.begin_nested():
            ctx.db.flush()
    except IntegrityError as e:
        raise DomainError(409, code) from e


def _month_label(d: date) -> str:
    return d.strftime("%B %Y")


def _save_reading(ctx: CompanyContext, unit_id: int, on: date, value: Decimal) -> MeterReading:
    return readings.save_reading(ctx.db, company_id=ctx.company_id, user_id=ctx.user.id,
                                 unit_id=unit_id, on=on, value=value)


def _latest_reading_by(ctx: CompanyContext, unit_id: int, on: date) -> readings.BilledPoint | None:
    r = ctx.db.scalars(
        select(MeterReading).where(MeterReading.unit_id == unit_id,
                                   MeterReading.reading_date <= on)
        .order_by(MeterReading.reading_date.desc())
    ).first()
    return None if r is None else readings.BilledPoint(r.value, r.reading_date)


def _tenancy_out(ctx: CompanyContext, t: Tenancy) -> TenancyOut:
    unit = ctx.db.get(Unit, t.unit_id)
    prop = ctx.db.get(Property, unit.property_id)
    charges = ctx.db.scalars(
        select(TenancyCharge).where(TenancyCharge.tenancy_id == t.id).order_by(TenancyCharge.id)
    ).all()
    return TenancyOut(
        id=t.id, tenant_id=t.tenant_id, unit_id=t.unit_id, unit_label=unit.label,
        property_id=prop.id, property_name=prop.name, start_date=t.start_date,
        end_date=t.end_date, monthly_rent=t.monthly_rent, deposit_amount=t.deposit_amount,
        account_number=t.account_number, status=t.status,
        charges=[ChargeOut.model_validate(c, from_attributes=True) for c in charges],
        balance=service.tenancy_balance(ctx.db, t.id),
        deposit_held=service.deposit_held(ctx.db, t.id),
        agreement=agreement_out(find_agreement(ctx, t.id)),
    )


def _tenant_detail(ctx: CompanyContext, tenant: Tenant) -> TenantDetail:
    tenancies = ctx.db.scalars(
        select(Tenancy).where(Tenancy.tenant_id == tenant.id)
        .order_by(Tenancy.start_date.desc(), Tenancy.id.desc())
    ).all()
    return TenantDetail(
        **{f: getattr(tenant, f) for f in TENANT_FIELDS}, id=tenant.id,
        vehicles=tenant.vehicles or [],
        has_portal_account=tenant.user_id is not None,
        tenancies=[_tenancy_out(ctx, t) for t in tenancies],
    )


def _set_charges(ctx: CompanyContext, t: Tenancy, charges: list[ChargeIn]) -> None:
    for c in charges:
        ctx.db.add(TenancyCharge(company_id=ctx.company_id, tenancy_id=t.id,
                                 category=c.category, name=c.name, amount=c.amount))
    ctx.db.flush()


def _charges_json(charges: list[ChargeIn]) -> list[dict]:
    return [{"category": c.category, "name": c.name, "amount": str(c.amount)} for c in charges]


def _move_in_lines(ctx: CompanyContext, company: Company, t: Tenancy,
                   charges: list[ChargeIn]) -> list[LineSpec]:
    """Spec §8.5: deposit + rent and recurring charges for the rest of the move-in month,
    pro-rated (days remaining incl. move-in day ÷ days in month, 2dp half-up) unless the
    company charges the full first month; plus, in full, every later month whose billing run
    is already issued (the tenant joins the normal cycle; covers backdated move-ins)."""
    start = t.start_date
    dim = calendar.monthrange(start.year, start.month)[1]
    days = dim - start.day + 1
    full = company.move_in_charge_mode == "full" or days == dim
    label = _month_label(start)
    if full:
        suffix = ""
    else:
        last = start.replace(day=dim)
        suffix = f" ({start.day}–{last.day} {start:%b}, {days}/{dim} days)"

    def part(amount: Decimal) -> Decimal:
        return amount if full else money(amount * days / dim)

    lines = []
    if t.deposit_amount > 0:
        lines.append(LineSpec("deposit", "Deposit", t.deposit_amount))
    lines.append(LineSpec("rent", f"Rent {label}{suffix}", part(t.monthly_rent)))
    for c in charges:
        lines.append(LineSpec(c.category, f"{c.name} {label}{suffix}", part(c.amount)))

    issued_periods = ctx.db.scalars(
        select(BillingRun.period)
        .where(BillingRun.period > start.replace(day=1), BillingRun.status == "issued")
        .order_by(BillingRun.period)
    ).all()
    for period in issued_periods:
        note = f"{_month_label(period)} (billing run already issued)"
        lines.append(LineSpec("rent", f"Rent {note}", t.monthly_rent))
        for c in charges:
            lines.append(LineSpec(c.category, f"{c.name} {note}", c.amount))
    return lines


def _invite_tenant(ctx: CompanyContext, tenant: Tenant, sender: EmailSender) -> int:
    if not tenant.email:
        raise DomainError(422, "tenant_email_required")
    if tenant.user_id is not None:
        member = ctx.db.scalar(
            select(Membership.id).where(Membership.company_id == ctx.company_id,
                                        Membership.user_id == tenant.user_id,
                                        Membership.role == "tenant", Membership.is_active)
        )
        if member is not None:
            raise DomainError(409, "already_member")
    return create_invitation(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                             email=tenant.email, full_name=tenant.full_name, role="tenant",
                             sender=sender, tenant_id=tenant.id)


# ---------------------------------------------------------------- tenants

@router.get("/tenants", response_model=list[TenantListItem])
def list_tenants(ctx: CanTenantsViewOrPaymentsRecord, q: str | None = None,
                 status: Literal["active", "ended", "all"] = "active") -> list[TenantListItem]:
    # Each tenant's current tenancy: the active one, else the most recent.
    latest = (
        select(Tenancy.id.label("tid"), Tenancy.tenant_id)
        .distinct(Tenancy.tenant_id)
        .order_by(Tenancy.tenant_id, (Tenancy.status == "active").desc(),
                  Tenancy.start_date.desc(), Tenancy.id.desc())
        .subquery()
    )
    bal = (
        select(LedgerEntry.tenancy_id, func.sum(LedgerEntry.amount).label("bal"))
        .group_by(LedgerEntry.tenancy_id)
        .subquery()
    )
    stmt = (
        select(Tenant, Tenancy, Unit, Property, bal.c.bal)
        .outerjoin(latest, latest.c.tenant_id == Tenant.id)
        .outerjoin(Tenancy, Tenancy.id == latest.c.tid)
        .outerjoin(Unit, Unit.id == Tenancy.unit_id)
        .outerjoin(Property, Property.id == Unit.property_id)
        .outerjoin(bal, bal.c.tenancy_id == Tenancy.id)
    )
    if status != "all":
        stmt = stmt.where(Tenancy.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Tenant.full_name.ilike(like), Tenant.email.ilike(like),
                              Tenant.phone.ilike(like), Tenancy.account_number.ilike(like),
                              Unit.label.ilike(like), Property.name.ilike(like)))
    out = []
    for tn, ty, u, p, b in ctx.db.execute(stmt.order_by(func.lower(Tenant.full_name),
                                                        Tenant.id)):
        out.append(TenantListItem(
            id=tn.id, full_name=tn.full_name, email=tn.email, phone=tn.phone,
            tenancy_id=ty and ty.id, tenancy_status=ty and ty.status,
            account_number=ty and ty.account_number, unit_id=u and u.id,
            unit_label=u and u.label, property_id=p and p.id, property_name=p and p.name,
            balance=None if ty is None else money(b or 0),
        ))
    return out


@router.post("/tenants/enrol", response_model=EnrolOut, status_code=201)
def enrol(body: EnrolIn, ctx: CanTenantsManage, sender: Sender) -> EnrolOut:
    db = ctx.db
    # Lock the unit so concurrent enrolments on it queue (the unique index is the backstop).
    unit = db.scalars(select(Unit).where(Unit.id == body.unit_id).with_for_update()).first()
    if unit is None or not unit.is_active:
        raise DomainError(404, "unit_not_found")
    occupied = db.scalar(
        select(Tenancy.id).where(Tenancy.unit_id == unit.id, Tenancy.status == "active")
    )
    if occupied is not None:
        raise DomainError(409, "unit_occupied")
    last_end = db.scalar(select(func.max(Tenancy.end_date)).where(Tenancy.unit_id == unit.id))
    if last_end is not None and body.start_date < last_end:
        raise DomainError(409, "tenancy_overlap")
    if body.invite and not body.email:
        raise DomainError(422, "tenant_email_required")
    if body.account_number and account_taken(db, body.account_number):
        raise DomainError(409, "duplicate_account_number")

    tenant = None
    if body.email:  # reuse the company's tenant record with this email (profile kept)
        tenant = db.scalars(select(Tenant).where(Tenant.email == body.email)).first()
    if tenant is None:
        tenant = Tenant(company_id=ctx.company_id,
                        **{f: getattr(body, f) for f in TENANT_FIELDS})
        db.add(tenant)
    if body.vehicles or tenant.vehicles is None:  # a returning tenant keeps theirs unless new ones are given
        tenant.vehicles = [v.model_dump() for v in body.vehicles]
    _flush_unique(ctx, "duplicate_email")

    account = body.account_number or service.allocate_account_number(db)
    rent = unit.default_rent if body.monthly_rent is None else body.monthly_rent
    tenancy = Tenancy(company_id=ctx.company_id, tenant_id=tenant.id, unit_id=unit.id,
                      start_date=body.start_date, monthly_rent=rent,
                      deposit_amount=body.deposit_amount, account_number=account,
                      status="active")
    db.add(tenancy)
    flush_tenancy(db)
    _set_charges(ctx, tenancy, body.charges)
    if body.opening_reading is not None:
        _save_reading(ctx, unit.id, body.start_date, body.opening_reading)

    company = db.get(Company, ctx.company_id)
    today = clock.today()
    start_month = body.start_date.replace(day=1)
    # the move-in bills through the latest already-issued run month it adds (else the start)
    last_issued = db.scalar(select(func.max(BillingRun.period)).where(
        BillingRun.period > start_month, BillingRun.status == "issued"))
    invoice = service.create_invoice(
        db, tenancy, kind="move_in", period=start_month,
        lines=_move_in_lines(ctx, company, tenancy, body.charges),
        billed_on=today, due_on=max(body.start_date, today + service.ISSUE_GRACE),
        covers_through=last_issued or start_month,
    )
    service.issue_invoice(db, invoice, actor_user_id=ctx.user.id)
    _audit(ctx, "tenancy.enrolled", "tenancy", tenancy.id, {
        "tenant_id": tenant.id, "unit_id": unit.id, "start_date": body.start_date.isoformat(),
        "monthly_rent": str(rent), "deposit_amount": str(body.deposit_amount),
        "account_number": account, "charges": _charges_json(body.charges),
        "opening_reading": None if body.opening_reading is None else str(body.opening_reading),
        "move_in_invoice_id": invoice.id, "vehicles": tenant.vehicles,
    })
    invitation_id = _invite_tenant(ctx, tenant, sender) if body.invite else None
    return EnrolOut(tenant_id=tenant.id, tenancy_id=tenancy.id, account_number=account,
                    invoice_id=invoice.id, invoice_number=invoice.number,
                    invitation_id=invitation_id)


@router.get("/tenants/{tenant_id}", response_model=TenantDetail)
def get_tenant(tenant_id: int, ctx: CanTenantsView) -> TenantDetail:
    return _tenant_detail(ctx, _get_tenant(ctx, tenant_id))


@router.patch("/tenants/{tenant_id}", response_model=TenantDetail)
def update_tenant(tenant_id: int, body: TenantPatch, ctx: CanTenantsManage) -> TenantDetail:
    tenant = _get_tenant(ctx, tenant_id)
    changes = body.model_dump(exclude_unset=True)  # vehicles dump to plain dicts
    for k, v in changes.items():
        setattr(tenant, k, v)
    if changes:
        _flush_unique(ctx, "duplicate_email")
        _audit(ctx, "tenant.updated", "tenant", tenant.id, changes)
    return _tenant_detail(ctx, tenant)


@router.post("/tenants/{tenant_id}/invite", status_code=201)
def invite_tenant(tenant_id: int, ctx: CanTenantsManage, sender: Sender) -> dict:
    return {"invitation_id": _invite_tenant(ctx, _get_tenant(ctx, tenant_id), sender)}


# ---------------------------------------------------------------- tenancies

@router.patch("/tenancies/{tenancy_id}", response_model=TenancyOut)
def update_tenancy(tenancy_id: int, body: TenancyPatch, ctx: CanTenantsManage) -> TenancyOut:
    """Rent and recurring charges for future invoices; issued invoices are not touched."""
    t = _get_tenancy(ctx, tenancy_id, lock=True)
    if t.status != "active":
        raise DomainError(409, "tenancy_ended")
    changes = body.model_dump(exclude_unset=True)
    data = {}
    if "monthly_rent" in changes:
        data["monthly_rent"] = {"from": str(t.monthly_rent), "to": str(body.monthly_rent)}
        t.monthly_rent = body.monthly_rent
    if "charges" in changes:
        ctx.db.execute(delete(TenancyCharge).where(TenancyCharge.tenancy_id == t.id))
        _set_charges(ctx, t, body.charges)
        data["charges"] = _charges_json(body.charges)
    if data:
        ctx.db.flush()
        _audit(ctx, "tenancy.updated", "tenancy", t.id, data)
    return _tenancy_out(ctx, t)


@router.post("/tenancies/{tenancy_id}/end", response_model=EndOut)
def end_tenancy(tenancy_id: int, body: EndIn, ctx: CanTenanciesEnd) -> EndOut:
    """Move-out (spec §8.4): final invoice (water from the final reading, measured from the
    last billed reading, else the unit's latest reading on or before end_date; no rent
    pro-rating; then a line per pending move-out charge, each linked to the invoice; a
    negative 'Deposit applied' line when apply_deposit credits the whole deposit held, any
    excess being a credit that /refund pays out; none if it would have no lines), tenancy
    ended (unit becomes vacant)."""
    db = ctx.db
    t = _get_tenancy(ctx, tenancy_id, lock=True)
    if t.status != "active":
        raise DomainError(409, "tenancy_ended")
    if body.end_date < t.start_date:
        raise DomainError(422, "end_before_start")
    # Drafts of an ending tenancy are never issued (a billing run would void them too); void
    # them now so the final water reading bills from the last *issued* point.
    for draft in db.scalars(select(Invoice).where(Invoice.tenancy_id == t.id,
                                                  Invoice.status == "draft")).all():
        service.void_draft(db, draft, reason="tenancy ended", actor_user_id=ctx.user.id)

    lines: list[LineSpec] = []
    if body.final_reading is not None:
        prev = readings.last_billed_reading(db, t)
        if prev is None:
            # e.g. an imported tenancy whose imported reading is dated after its start and
            # that was never billed for water: measure from the unit's latest reading
            prev = _latest_reading_by(ctx, t.unit_id, body.end_date)
        if prev is None:
            raise DomainError(422, "no_previous_reading")
        prev_value, prev_date = prev.value, prev.on
        if body.end_date <= prev_date:
            raise DomainError(422, "end_before_last_reading")
        if body.final_reading < prev_value:
            raise DomainError(422, "reading_below_previous")
        reading = _save_reading(ctx, t.unit_id, body.end_date, body.final_reading)
        unit = db.get(Unit, t.unit_id)
        prop = db.get(Property, unit.property_id)
        company = db.get(Company, ctx.company_id)
        rate = (prop.water_rate_override if prop.water_rate_override is not None
                else company.water_rate)
        qty = body.final_reading - prev_value
        lines.append(LineSpec(
            "water", f"Water {qty} m³ × {rate} (final reading)", qty * rate,
            quantity=qty, rate=rate,
            meta={"prev_value": str(prev_value), "prev_date": prev_date.isoformat(),
                  "curr_value": str(body.final_reading),
                  "curr_date": body.end_date.isoformat(), "reading_id": reading.id},
        ))

    # Pending move-out charges (the tenancy lock above keeps them from changing meanwhile).
    pending = db.scalars(
        select(MoveOutCharge).where(MoveOutCharge.tenancy_id == t.id,
                                    MoveOutCharge.invoice_id.is_(None))
        .order_by(MoveOutCharge.id)
    ).all()
    for c in pending:
        lines.append(LineSpec(c.category, c.description, c.amount))

    today = clock.today()
    applied = Decimal("0.00")
    if body.apply_deposit:
        # Credit the whole deposit held as a negative 'deposit' line of the final invoice, so
        # the invoice (and its PDF) shows what the ledger holds. Its charge entry is the
        # application (`service.deposit_held` counts it as applied). Any excess over the
        # balance leaves a credit that POST /tenancies/{id}/refund pays out.
        applied = service.deposit_held(db, t.id)
        if applied > 0:
            lines.append(LineSpec("deposit", "Deposit applied", -applied))
    invoice = None
    if lines:
        invoice = service.create_invoice(db, t, kind="final",
                                         period=body.end_date.replace(day=1), lines=lines,
                                         billed_on=today, due_on=today)
        service.issue_invoice(db, invoice, actor_user_id=ctx.user.id)
        for c in pending:
            c.invoice_id = invoice.id
    if applied > 0:
        _audit(ctx, "tenancy.deposit_applied", "tenancy", t.id,
               {"amount": str(applied), "invoice_id": invoice.id})

    t.status, t.end_date = "ended", body.end_date
    db.flush()
    _audit(ctx, "tenancy.ended", "tenancy", t.id, {
        "end_date": body.end_date.isoformat(),
        "final_invoice_id": invoice and invoice.id,
        "final_reading": None if body.final_reading is None else str(body.final_reading),
        "deposit_applied": str(applied),
        "move_out_charges": [c.id for c in pending],
        "move_out_charges_total": str(money(sum((c.amount for c in pending), Decimal(0)))),
    })
    return EndOut(tenancy=_tenancy_out(ctx, t), final_invoice_id=invoice and invoice.id,
                  final_invoice_number=invoice and invoice.number, deposit_applied=applied)


# ---------------------------------------------------------------- move-out charges
# Pending while invoice_id is NULL; End tenancy bills them on the final invoice. Changes lock
# the tenancy (the lock End takes), so none can slip in or change while it bills them.

def _charge_out(c: MoveOutCharge) -> MoveOutChargeOut:
    return MoveOutChargeOut.model_validate(c, from_attributes=True)


def _charge_json(c: MoveOutCharge) -> dict:
    return {"tenancy_id": c.tenancy_id, "category": c.category,
            "description": c.description, "amount": str(money(c.amount))}


def _pending_charge(ctx: CompanyContext, charge_id: int) -> MoveOutCharge:
    """The charge, its tenancy locked, still pending on an active tenancy."""
    # RLS hides other companies' rows
    tid = ctx.db.scalar(select(MoveOutCharge.tenancy_id).where(MoveOutCharge.id == charge_id))
    if tid is None:
        raise DomainError(404, "not_found")
    t = _get_tenancy(ctx, tid, lock=True)
    # read after the lock: as committed by an End or a delete that held it
    c = ctx.db.get(MoveOutCharge, charge_id, populate_existing=True)
    if c is None:
        raise DomainError(404, "not_found")
    if c.invoice_id is not None:
        raise DomainError(409, "charge_billed")
    if t.status != "active":
        raise DomainError(409, "tenancy_ended")
    return c


@router.get("/tenancies/{tenancy_id}/move-out-charges", response_model=list[MoveOutChargeOut])
def list_move_out_charges(tenancy_id: int, ctx: CanTenantsView) -> list[MoveOutChargeOut]:
    t = _get_tenancy(ctx, tenancy_id)
    return [_charge_out(c) for c in ctx.db.scalars(
        select(MoveOutCharge).where(MoveOutCharge.tenancy_id == t.id).order_by(MoveOutCharge.id))]


@router.post("/tenancies/{tenancy_id}/move-out-charges", response_model=MoveOutChargeOut,
             status_code=201)
def add_move_out_charge(tenancy_id: int, body: MoveOutChargeIn, ctx: CanTenanciesEnd) -> MoveOutChargeOut:
    t = _get_tenancy(ctx, tenancy_id, lock=True)
    if t.status != "active":
        raise DomainError(409, "tenancy_ended")
    c = MoveOutCharge(company_id=ctx.company_id, tenancy_id=t.id, category=body.category,
                      description=body.description, amount=body.amount,
                      created_by=ctx.user.id)
    ctx.db.add(c)
    ctx.db.flush()
    ctx.db.refresh(c)
    _audit(ctx, "move_out_charge.created", "move_out_charge", c.id, _charge_json(c))
    return _charge_out(c)


@router.patch("/move-out-charges/{charge_id}", response_model=MoveOutChargeOut)
def update_move_out_charge(charge_id: int, body: MoveOutChargePatch,
                           ctx: CanTenanciesEnd) -> MoveOutChargeOut:
    c = _pending_charge(ctx, charge_id)
    data = {}
    for k, v in body.model_dump(exclude_unset=True).items():
        old = getattr(c, k)
        if k == "amount":
            old, v = money(old), money(v)
        if old != v:
            data[k] = {"from": str(old), "to": str(v)}
            setattr(c, k, v)
    if data:
        ctx.db.flush()
        _audit(ctx, "move_out_charge.updated", "move_out_charge", c.id,
               {"tenancy_id": c.tenancy_id, **data})
    return _charge_out(c)


@router.delete("/move-out-charges/{charge_id}", status_code=204)
def delete_move_out_charge(charge_id: int, ctx: CanTenanciesEnd) -> Response:
    c = _pending_charge(ctx, charge_id)
    data = _charge_json(c)
    ctx.db.delete(c)
    ctx.db.flush()
    _audit(ctx, "move_out_charge.deleted", "move_out_charge", charge_id, data)
    return Response(status_code=204)


@router.post("/tenancies/{tenancy_id}/apply-deposit", response_model=LedgerEntryOut,
             status_code=201)
def apply_deposit(tenancy_id: int, body: ApplyDepositIn, ctx: CanTenanciesEnd) -> LedgerEntryOut:
    """Apply (part of) the deposit held to the balance, on an active or ended tenancy (e.g. a
    deposit not applied at move-out): ledger `adjustment` −amount, category
    'deposit_applied' (what `service.deposit_held` subtracts). Default amount: the whole
    deposit held. 409 no_deposit_held / deposit_exceeds_held."""
    t = _get_tenancy(ctx, tenancy_id, lock=True)
    held = service.deposit_held(ctx.db, t.id)
    if held <= 0:
        raise DomainError(409, "no_deposit_held")
    amount = held if body.amount is None else money(body.amount)
    if amount > held:
        raise DomainError(409, "deposit_exceeds_held")
    e = service.post_deposit_application(ctx.db, t, amount, actor_user_id=ctx.user.id)
    _audit(ctx, "tenancy.deposit_applied", "tenancy", t.id,
           {"amount": str(amount), "ledger_entry_id": e.id, "deposit_held_before": str(held)})
    return LedgerEntryOut.model_validate(
        {**_entry_dict(e), "balance": service.tenancy_balance(ctx.db, t.id)})


@router.post("/tenancies/{tenancy_id}/refund", response_model=LedgerEntryOut, status_code=201)
def refund(tenancy_id: int, body: RefundIn, ctx: CanTenanciesEnd) -> LedgerEntryOut:
    """Money paid back to the tenant: ledger `refund` +amount (moves a credit toward zero).
    Only a credit can be refunded: amount <= −balance, else 409 refund_exceeds_credit (a
    deposit still held is applied first: /apply-deposit)."""
    t = _get_tenancy(ctx, tenancy_id, lock=True)
    credit = -service.tenancy_balance(ctx.db, t.id)
    if body.amount > credit:
        raise DomainError(409, "refund_exceeds_credit")
    e = LedgerEntry(company_id=ctx.company_id, tenancy_id=t.id, entry_date=clock.today(),
                    entry_type="refund", category="refund", amount=body.amount,
                    description=body.reason, created_by=ctx.user.id)
    ctx.db.add(e)
    ctx.db.flush()
    _audit(ctx, "tenancy.refund", "ledger_entry", e.id,
           {"tenancy_id": t.id, "amount": str(body.amount), "reason": body.reason})
    return LedgerEntryOut.model_validate(
        {**_entry_dict(e), "balance": service.tenancy_balance(ctx.db, t.id)})


def _entry_dict(e: LedgerEntry) -> dict:
    return {k: getattr(e, k) for k in ("id", "entry_date", "entry_type", "category", "amount",
                                       "description", "invoice_id", "payment_id")}


@router.get("/tenancies/{tenancy_id}/ledger", response_model=list[LedgerEntryOut])
def tenancy_ledger(tenancy_id: int, ctx: CanTenantsView) -> list[LedgerEntryOut]:
    t = _get_tenancy(ctx, tenancy_id)
    entries = ctx.db.scalars(
        select(LedgerEntry).where(LedgerEntry.tenancy_id == t.id)
        .order_by(LedgerEntry.entry_date, LedgerEntry.id)
    ).all()
    pens = {p.ledger_entry_id: p for p in ctx.db.scalars(
        select(LatePenalty).where(LatePenalty.tenancy_id == t.id))}
    running = Decimal("0.00")
    out = []
    for e in entries:
        running += e.amount
        pen = pens.get(e.id)
        out.append(LedgerEntryOut.model_validate({
            **_entry_dict(e), "balance": running,
            "penalty_id": pen.id if pen else None,
            "penalty_waived": bool(pen and pen.waived_at)}))
    return out


@router.get("/tenancies/{tenancy_id}/invoices", response_model=list[InvoiceSummary])
def tenancy_invoices(tenancy_id: int, ctx: CanTenantsView) -> list[InvoiceSummary]:
    t = _get_tenancy(ctx, tenancy_id)
    invoices = ctx.db.scalars(
        select(Invoice).where(Invoice.tenancy_id == t.id)
        .order_by(Invoice.period.desc(), Invoice.id.desc())
    ).all()
    out = []
    for inv in invoices:
        tot = service.invoice_totals(ctx.db, inv)
        out.append(InvoiceSummary(
            id=inv.id, number=inv.number, kind=inv.kind, period=inv.period,
            billed_on=inv.billed_on, due_on=inv.due_on, status=inv.status,
            charges=tot.charges, balance_bf=tot.balance_bf, total=tot.total, paid=tot.paid,
            balance_due=tot.balance_due,
        ))
    return out


@router.get("/tenancies/{tenancy_id}/payments", response_model=list[PaymentOut])
def tenancy_payments(tenancy_id: int, ctx: CanTenantsView) -> list[Payment]:
    t = _get_tenancy(ctx, tenancy_id)
    return list(ctx.db.scalars(
        select(Payment).where(Payment.tenancy_id == t.id)
        .order_by(Payment.paid_at.desc(), Payment.id.desc())
    ))


@router.get("/tenancies/{tenancy_id}/readings", response_model=list[ReadingOut])
def tenancy_readings(tenancy_id: int, ctx: CanTenantsView) -> list[MeterReading]:
    """Readings of the unit during the tenancy, from its opening reading to its end."""
    t = _get_tenancy(ctx, tenancy_id)
    opening = readings.opening_reading(ctx.db, t)
    since = opening.reading_date if opening is not None else t.start_date
    stmt = select(MeterReading).where(MeterReading.unit_id == t.unit_id,
                                      MeterReading.reading_date >= since)
    if t.end_date is not None:
        stmt = stmt.where(MeterReading.reading_date <= t.end_date)
    return list(ctx.db.scalars(stmt.order_by(MeterReading.reading_date)))
