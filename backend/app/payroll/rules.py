"""Statutory rule sets, as immutable values the payslip calculator consumes."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.models.hr import StatutoryRate


@dataclass(frozen=True)
class Band:
    upto: Decimal | None  # None = the open top band
    rate: Decimal


@dataclass(frozen=True)
class Rules:
    id: int
    effective_from: date
    bands: tuple[Band, ...]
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


def _to_rules(r: StatutoryRate) -> Rules:
    bands = tuple(
        Band(None if b["upto"] is None else Decimal(str(b["upto"])), Decimal(str(b["rate"])))
        for b in r.paye_bands
    )
    return Rules(
        id=r.id, effective_from=r.effective_from, bands=bands,
        personal_relief=r.personal_relief, disability_exemption=r.disability_exemption,
        nssf_rate=r.nssf_rate, nssf_lel=r.nssf_lel, nssf_uel=r.nssf_uel,
        shif_rate=r.shif_rate, shif_min=r.shif_min, shif_cap=r.shif_cap,
        levy_employee_rate=r.levy_employee_rate, levy_employer_rate=r.levy_employer_rate,
        pension_cap=r.pension_cap, insurance_relief_rate=r.insurance_relief_rate,
        insurance_relief_cap=r.insurance_relief_cap, nssf_deductible=r.nssf_deductible,
        shif_deductible=r.shif_deductible, levy_deductible=r.levy_deductible,
    )


def rules_for(db: Session, year: int, month: int) -> Rules:
    """The rule set in force for a payroll month: latest effective_from on or before day 1."""
    row = db.scalars(
        select(StatutoryRate).where(StatutoryRate.effective_from <= date(year, month, 1))
        .order_by(StatutoryRate.effective_from.desc()).limit(1)
    ).first()
    if row is None:
        raise DomainError(422, "no_statutory_rates")
    return _to_rules(row)


def rules_by_id(db: Session, rate_id: int) -> Rules:
    row = db.get(StatutoryRate, rate_id)
    if row is None:
        raise DomainError(404, "not_found")
    return _to_rules(row)


# Advisory-lock class for statutory rate rows. Approving a payroll takes it shared and a
# platform edit of the row takes it exclusive, so a rate cannot change mid-approval. (The app
# role cannot SELECT ... FOR SHARE on statutory_rates: that needs UPDATE privilege.)
RATE_LOCK_CLASS = 7351027


def lock_rate(db: Session, rate_id: int, *, exclusive: bool = False) -> None:
    fn = "pg_advisory_xact_lock" if exclusive else "pg_advisory_xact_lock_shared"
    db.execute(text(f"select {fn}(CAST(:k AS integer), CAST(:r AS integer))"),
               {"k": RATE_LOCK_CLASS, "r": rate_id})
