"""Meter-reading rules (one place): saving a reading, and which readings water is billed from.

Like app/billing/service.py, everything runs in the caller's transaction under its RLS context.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.billing.service import lock_tenancies
from app.errors import DomainError
from app.models import Invoice, InvoiceLine, MeterReading, Tenancy


def reading_billed(db: Session, reading_id: int) -> bool:
    """True if an issued (open/closed) invoice's water line references this reading
    (meta.reading_id). Readings referenced only by drafts may change: the drafts' water lines
    are recomputed."""
    return db.scalar(
        select(InvoiceLine.id)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(Invoice.status.in_(("open", "closed")), InvoiceLine.category == "water",
               InvoiceLine.meta["reading_id"].astext == str(reading_id))
        .limit(1)
    ) is not None


def lock_unit_tenancies(db: Session, unit_ids: list[int]) -> None:
    """Lock the active tenancies of these units (ascending id: the service lock order), so
    reading saves serialise with billing-run creation for the same tenancy."""
    ids = db.scalars(
        select(Tenancy.id).where(Tenancy.unit_id.in_(unit_ids), Tenancy.status == "active")
    ).all() if unit_ids else []
    lock_tenancies(db, sorted(ids))


def save_reading(db: Session, *, company_id: int, user_id: int | None, unit_id: int, on: date,
                 value: Decimal, allow_lower: bool = False) -> MeterReading:
    """Record the unit's reading on a date (insert, or correct an unbilled one).

    - below the unit's previous reading → 422 reading_below_previous (unless `allow_lower`,
      e.g. a replaced meter);
    - above the unit's next (later) reading → 422 reading_above_next;
    - a reading on an issued invoice is never changed: the same value is accepted as is, a
      different one is 409 reading_already_billed;
    - a concurrent insert of the same (unit, date) → 409 reading_conflict.
    Afterwards the water lines of draft invoices of the unit's active tenancy are recomputed
    (unless staff edited them manually).
    """
    lock_unit_tenancies(db, [unit_id])
    prev = db.scalars(
        select(MeterReading)
        .where(MeterReading.unit_id == unit_id, MeterReading.reading_date < on)
        .order_by(MeterReading.reading_date.desc())
    ).first()
    if prev is not None and value < prev.value and not allow_lower:
        raise DomainError(422, "reading_below_previous")
    nxt = db.scalars(
        select(MeterReading)
        .where(MeterReading.unit_id == unit_id, MeterReading.reading_date > on)
        .order_by(MeterReading.reading_date)
    ).first()
    if nxt is not None and value > nxt.value:
        raise DomainError(422, "reading_above_next")
    r = db.scalars(
        select(MeterReading).where(MeterReading.unit_id == unit_id,
                                   MeterReading.reading_date == on)
        .with_for_update()
    ).first()
    if r is None:
        r = MeterReading(company_id=company_id, unit_id=unit_id, reading_date=on, value=value,
                         entered_by=user_id)
        db.add(r)
        try:
            with db.begin_nested():
                db.flush()
        except IntegrityError as e:
            raise DomainError(409, "reading_conflict") from e
    elif r.value != value:
        if reading_billed(db, r.id):
            raise DomainError(409, "reading_already_billed")
        r.value, r.entered_by = value, user_id
        db.flush()
    from app.billing.runs import refresh_draft_water  # runs imports this module

    refresh_draft_water(db, unit_id)
    return r


def opening_reading(db: Session, t: Tenancy) -> MeterReading | None:
    """Latest reading of the unit on or before the tenancy start (captured at move-in)."""
    return db.scalars(
        select(MeterReading)
        .where(MeterReading.unit_id == t.unit_id, MeterReading.reading_date <= t.start_date)
        .order_by(MeterReading.reading_date.desc())
    ).first()


@dataclass
class BilledPoint:
    value: Decimal
    on: date


def last_billed_reading(db: Session, t: Tenancy,
                        exclude_invoice_id: int | None = None) -> BilledPoint | None:
    """Where water was last billed up to on this tenancy (latest non-void water line's
    `meta.curr_*`, ignoring `exclude_invoice_id`), else the opening reading; None if
    neither exists."""
    stmt = (
        select(InvoiceLine.meta)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(Invoice.tenancy_id == t.id, Invoice.status != "void",
               InvoiceLine.category == "water", InvoiceLine.meta["curr_date"].astext.isnot(None))
        .order_by(InvoiceLine.meta["curr_date"].astext.desc())
    )
    if exclude_invoice_id is not None:
        stmt = stmt.where(Invoice.id != exclude_invoice_id)
    meta = db.scalars(stmt).first()
    if meta is not None:
        return BilledPoint(Decimal(str(meta["curr_value"])), date.fromisoformat(meta["curr_date"]))
    r = opening_reading(db, t)
    return None if r is None else BilledPoint(r.value, r.reading_date)


def fmt_reading(v: Decimal) -> str:
    """127.00 → '127', 127.50 → '127.5' (for descriptions)."""
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s or "0"
