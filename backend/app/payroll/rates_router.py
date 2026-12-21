"""Statutory rates: managed by platform admins, readable by HR-enabled companies."""

from datetime import date
from decimal import Decimal
from itertools import pairwise
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, field_serializer
from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import clock
from app.audit import write_audit
from app.auth.deps import CompanyContext
from app.errors import DomainError
from app.hr.deps import require_hr
from app.models.hr import PayrollRun, StatutoryRate
from app.payroll.rules import lock_rate
from app.platform.router import Admin, PlatformDb

platform_router = APIRouter(prefix="/api/platform/statutory-rates", tags=["platform"])
router = APIRouter(prefix="/api/payroll/rates", tags=["payroll"])

RATE_FIELDS = ("nssf_rate", "shif_rate", "levy_employee_rate", "levy_employer_rate",
               "insurance_relief_rate")
MONEY_FIELDS = ("personal_relief", "disability_exemption", "nssf_lel", "nssf_uel", "shif_min",
                "shif_cap", "pension_cap", "insurance_relief_cap")


class BandIn(BaseModel):
    upto: Decimal | None
    rate: Decimal


class RateIn(BaseModel):
    effective_from: date
    paye_bands: list[BandIn]
    personal_relief: Decimal
    disability_exemption: Decimal
    nssf_rate: Decimal
    nssf_lel: Decimal
    nssf_uel: Decimal
    shif_rate: Decimal
    shif_min: Decimal
    shif_cap: Decimal | None = None
    levy_employee_rate: Decimal
    levy_employer_rate: Decimal
    pension_cap: Decimal
    insurance_relief_rate: Decimal
    insurance_relief_cap: Decimal
    nssf_deductible: bool = True
    shif_deductible: bool = True
    levy_deductible: bool = True
    notes: str | None = None


class RateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    effective_from: date
    paye_bands: list[dict[str, Any]]
    personal_relief: Decimal
    disability_exemption: Decimal
    nssf_rate: Decimal
    nssf_lel: Decimal
    nssf_uel: Decimal
    shif_rate: Decimal
    shif_min: Decimal
    shif_cap: Decimal | None
    levy_employee_rate: Decimal
    levy_employer_rate: Decimal
    pension_cap: Decimal
    insurance_relief_rate: Decimal
    insurance_relief_cap: Decimal
    nssf_deductible: bool
    shif_deductible: bool
    levy_deductible: bool
    notes: str | None
    rate_in_use: bool = False

    @field_serializer("personal_relief", "disability_exemption", "nssf_lel", "nssf_uel",
                      "shif_min", "shif_cap", "pension_cap", "insurance_relief_cap")
    def _money(self, v: Decimal | None) -> str | None:
        return None if v is None else f"{v:.2f}"

    @field_serializer("nssf_rate", "shif_rate", "levy_employee_rate", "levy_employer_rate",
                      "insurance_relief_rate")
    def _rate(self, v: Decimal) -> str:
        return f"{v:.5f}"


def _validate(body: RateIn) -> list[dict[str, Any]]:
    bands = body.paye_bands
    if not bands:
        raise DomainError(422, "invalid_bands", message="At least one band is required")
    if any(b.rate < 0 or b.rate > 1 for b in bands):
        raise DomainError(422, "invalid_bands", message="Band rates must be between 0 and 1")
    if bands[-1].upto is not None or any(b.upto is None for b in bands[:-1]):
        raise DomainError(422, "invalid_bands", message="Exactly one open band, and it must be last")
    limits = [b.upto for b in bands[:-1]]
    if any(u <= 0 for u in limits) or any(a >= b for a, b in pairwise(limits)):
        raise DomainError(422, "invalid_bands", message="Band limits must be strictly ascending")
    if any(getattr(body, f) < 0 or getattr(body, f) > 1 for f in RATE_FIELDS):
        raise DomainError(422, "invalid_rate", message="Rates must be between 0 and 1")
    if any((v := getattr(body, f)) is not None and v < 0 for f in MONEY_FIELDS):
        raise DomainError(422, "invalid_amount", message="Amounts cannot be negative")
    return [{"upto": None if b.upto is None else f"{b.upto:.2f}", "rate": str(b.rate)}
            for b in bands]


def _values(body: RateIn) -> dict[str, Any]:
    v = body.model_dump(exclude={"paye_bands"})
    v["paye_bands"] = _validate(body)
    return v


def _in_use(db: Session, rate_id: int) -> bool:
    return bool(db.scalar(select(exists().where(
        PayrollRun.statutory_rate_id == rate_id, PayrollRun.status != "draft"))))


def _out(db: Session, row: StatutoryRate) -> RateOut:
    out = RateOut.model_validate(row)
    out.rate_in_use = _in_use(db, row.id)
    return out


def _date_taken(db: Session, d: date, except_id: int | None = None) -> bool:
    q = select(StatutoryRate.id).where(StatutoryRate.effective_from == d)
    if except_id is not None:
        q = q.where(StatutoryRate.id != except_id)
    return db.scalar(q) is not None


@platform_router.get("", response_model=list[RateOut])
def list_rates(admin: Admin, db: PlatformDb) -> list[RateOut]:
    rows = db.scalars(select(StatutoryRate).order_by(StatutoryRate.effective_from.desc())).all()
    return [_out(db, r) for r in rows]


@platform_router.post("", response_model=RateOut, status_code=201)
def create_rate(body: RateIn, admin: Admin, db: PlatformDb) -> RateOut:
    values = _values(body)
    if _date_taken(db, body.effective_from):
        raise DomainError(409, "effective_date_taken")
    row = StatutoryRate(**values, created_by=admin.id)
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        raise DomainError(409, "effective_date_taken") from None
    write_audit(db, company_id=None, actor_user_id=admin.id,
                action="platform.statutory_rate.created", entity_type="statutory_rate",
                entity_id=row.id, data={"effective_from": body.effective_from.isoformat()})
    return _out(db, row)


@platform_router.put("/{rate_id}", response_model=RateOut)
def update_rate(rate_id: int, body: RateIn, admin: Admin, db: PlatformDb) -> RateOut:
    lock_rate(db, rate_id, exclusive=True)  # waits for a payroll approval using this row
    row = db.get(StatutoryRate, rate_id)
    if row is None:
        raise DomainError(404, "not_found")
    if _in_use(db, rate_id):
        raise DomainError(409, "rate_in_use")
    values = _values(body)
    if _date_taken(db, body.effective_from, rate_id):
        raise DomainError(409, "effective_date_taken")
    for k, v in values.items():
        setattr(row, k, v)
    db.flush()
    write_audit(db, company_id=None, actor_user_id=admin.id,
                action="platform.statutory_rate.updated", entity_type="statutory_rate",
                entity_id=row.id, data={"effective_from": body.effective_from.isoformat()})
    return _out(db, row)


@router.get("/current", response_model=RateOut)
def current_rate(ctx: Annotated[CompanyContext, Depends(require_hr("payroll.view"))]) -> RateOut:
    today = clock.today()
    row = ctx.db.scalars(
        select(StatutoryRate).where(StatutoryRate.effective_from <= date(today.year, today.month, 1))
        .order_by(StatutoryRate.effective_from.desc()).limit(1)
    ).first()
    if row is None:
        raise DomainError(422, "no_statutory_rates")
    return _out(ctx.db, row)
