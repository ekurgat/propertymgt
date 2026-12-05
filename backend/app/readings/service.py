"""Meter-reading rules (one place): saving a reading, and which readings water is billed from.

Like app/billing/service.py, everything runs in the caller's transaction under its RLS context.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.models import Invoice, InvoiceLine, MeterReading, Tenancy


def reading_billed(db: Session, reading_id: int) -> bool:
    """True if a non-void invoice's water line references this reading (meta.reading_id)."""
    return db.scalar(
        select(InvoiceLine.id)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(Invoice.status != "void", InvoiceLine.category == "water",
               InvoiceLine.meta["reading_id"].astext == str(reading_id))
        .limit(1)
    ) is not None


def save_reading(db: Session, *, company_id: int, user_id: int | None, unit_id: int, on: date,
                 value: Decimal, allow_lower: bool = False) -> MeterReading:
    """Record the unit's reading on a date (insert, or correct an unbilled one).

    - below the unit's previous reading → 422 reading_below_previous (unless `allow_lower`,
      e.g. a replaced meter);
    - above the unit's next (later) reading → 422 reading_above_next;
    - a reading already billed is never changed: the same value is accepted as is, a different
      one is 409 reading_already_billed.
    """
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
    elif r.value != value:
        if reading_billed(db, r.id):
            raise DomainError(409, "reading_already_billed")
        r.value, r.entered_by = value, user_id
    db.flush()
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


def last_billed_reading(db: Session, t: Tenancy) -> BilledPoint | None:
    """Where water was last billed up to on this tenancy (latest non-void water line's
    `meta.curr_*`), else the opening reading; None if neither exists."""
    meta = db.scalars(
        select(InvoiceLine.meta)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(Invoice.tenancy_id == t.id, Invoice.status != "void",
               InvoiceLine.category == "water", InvoiceLine.meta["curr_date"].astext.isnot(None))
        .order_by(InvoiceLine.meta["curr_date"].astext.desc())
    ).first()
    if meta is not None:
        return BilledPoint(Decimal(str(meta["curr_value"])), date.fromisoformat(meta["curr_date"]))
    r = opening_reading(db, t)
    return None if r is None else BilledPoint(r.value, r.reading_date)


def fmt_reading(v: Decimal) -> str:
    """127.00 → '127', 127.50 → '127.5' (for descriptions)."""
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s or "0"
