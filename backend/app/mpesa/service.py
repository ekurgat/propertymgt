"""Daraja C2B confirmation callbacks → payments (spec §8.3).

A callback arrives with no session. Its URL token is resolved to a company by the SECURITY
DEFINER function `daraja_company_for_token` (migration 0009); everything else runs on the app
role under that company's RLS context, so a token can only ever write into its own company.

The raw callback is committed first (its own transaction), then processed in a second one; if
processing fails, that transaction is rolled back and the error is recorded on the callback
row in a third. Nothing Safaricom sends is lost, and staff can enter a failed one by hand.
The receipt email is queued only once the processing transaction has committed.

Logging: ids and error codes/classes only; the payload holds payer names and phone numbers.
"""

import logging
import re
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import clock
from app.billing import service
from app.db import AppSession, set_context
from app.emailer import EmailSender
from app.errors import DomainError
from app.models import DarajaCallback, Payment, Tenancy
from app.payments.router import notify_payment
from app.payments.statements import parse_amount

log = logging.getLogger(__name__)

WHITESPACE = re.compile(r"\s+")


def company_for_token(db: Session, token: str) -> int | None:
    """The company whose callback URLs carry `token`, or None."""
    if not token or len(token) > 200:
        return None
    return db.scalar(text("SELECT daraja_company_for_token(:t)"), {"t": token})


def _str(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _paid_at(v: Any, received_at: datetime) -> datetime | None:
    """TransTime `YYYYMMDDHHmmss`, Nairobi local time. None when it is unparsable or more
    than a day after the callback was received."""
    try:
        paid_at = datetime.strptime(_str(v) or "", "%Y%m%d%H%M%S").replace(tzinfo=clock.TZ)
    except ValueError:
        return None
    return None if paid_at > received_at + timedelta(days=1) else paid_at


def normalise_account(v: str | None) -> str | None:
    """Account matching key: upper case with all whitespace removed (leading, trailing and
    internal, e.g. "a 1001 " → "A1001"). Hyphens and other characters are kept, so
    "A-1001" only matches an account number written with the hyphen."""
    key = WHITESPACE.sub("", v or "").upper()
    return key or None


def _tenancy_for_account(db: Session, key: str) -> int | None:
    """The tenancy whose account number has this key (same normalisation on both sides);
    an active tenancy wins over an ended one."""
    col = func.upper(func.regexp_replace(Tenancy.account_number, r"\s+", "", "g"))
    return db.scalar(
        select(Tenancy.id).where(col == key)
        .order_by((Tenancy.status == "active").desc(), Tenancy.id.desc()).limit(1))


def record_confirmation(db: Session, raw: dict[str, Any],
                        received_at: datetime) -> tuple[Payment, bool, str | None]:
    """Create the payment of one confirmation (source 'daraja', method 'mpesa') under the
    current company context: matched when BillRefNumber is a tenancy's account number
    (`normalise_account`), else unmatched (suspense). A TransTime that is unparsable or more
    than a day in the future sends the payment to suspense with paid_at = received time and
    is reported as the warning 'invalid_trans_time'.

    Returns (payment, matched, warning). DomainError invalid_callback / invalid_amount, or
    duplicate_reference when the TransID is already recorded."""
    reference = _str(raw.get("TransID"))
    if reference is None:
        raise DomainError(422, "invalid_callback")
    amount = parse_amount(raw.get("TransAmount"))
    if amount is None or not amount.is_finite() or amount <= Decimal(0):
        raise DomainError(422, "invalid_amount")
    account_ref = _str(raw.get("BillRefNumber"))
    paid_at = _paid_at(raw.get("TransTime"), received_at)
    names = [_str(raw.get(k)) for k in ("FirstName", "MiddleName", "LastName")]
    common = {
        "amount": amount, "paid_at": paid_at or received_at, "method": "mpesa",
        "reference": reference.upper(), "account_ref": account_ref,
        "payer_name": " ".join(n for n in names if n) or None,
        "payer_phone": _str(raw.get("MSISDN")), "source": "daraja", "actor_user_id": None,
    }
    if paid_at is None:
        return service.record_unmatched_payment(db, **common), False, "invalid_trans_time"
    key = normalise_account(account_ref)
    tenancy_id = _tenancy_for_account(db, key) if key else None
    if tenancy_id is not None:
        return service.record_payment(db, tenancy_id=tenancy_id, **common), True, None
    return service.record_unmatched_payment(db, **common), False, None


def strip_nul(v: Any) -> Any:
    """Postgres text/jsonb cannot hold NUL: drop it from every string in the payload."""
    if isinstance(v, str):
        return v.replace("\x00", "")
    if isinstance(v, dict):
        return {strip_nul(k): strip_nul(x) for k, x in v.items()}
    if isinstance(v, list):
        return [strip_nul(x) for x in v]
    return v


def handle_confirmation(company_id: int, raw: dict[str, Any], sender: EmailSender) -> None:
    """Log the raw callback, then process it. Never raises for a processing failure: the
    error is stored on the callback row (Safaricom is still told the callback was accepted)."""
    raw = strip_nul(raw)
    with AppSession() as db:
        set_context(db, company_id=company_id, user_id=None)
        cb = DarajaCallback(company_id=company_id, raw=raw)
        db.add(cb)
        db.flush()
        db.refresh(cb)
        cb_id, received_at = cb.id, cb.received_at
        db.commit()

    error: str | None = None
    notify_id: int | None = None
    with AppSession() as db:
        try:
            set_context(db, company_id=company_id, user_id=None)
            cb = db.get(DarajaCallback, cb_id)
            try:
                payment, matched, warning = record_confirmation(db, raw, received_at)
            except DomainError as e:
                if e.code != "duplicate_reference":
                    raise
                cb.error, cb.processed_at = "duplicate_reference", func.now()
            else:
                cb.payment_id, cb.processed_at, cb.error = payment.id, func.now(), warning
                if warning:
                    log.error("Daraja callback %s (company %s): %s, held in suspense",
                              cb_id, company_id, warning)
                if matched:
                    notify_id = payment.id
            db.commit()
        except Exception as e:  # noqa: BLE001 - any failure is recorded on the callback row
            db.rollback()
            error = e.code if isinstance(e, DomainError) else type(e).__name__
            log.error("Daraja callback %s (company %s) failed: %s", cb_id, company_id, error)

    if error is not None:
        with AppSession() as db:
            set_context(db, company_id=company_id, user_id=None)
            db.get(DarajaCallback, cb_id).error = error[:200]
            db.commit()
        return

    if notify_id is not None:  # committed: queue the receipt (sent after the response)
        try:
            with AppSession() as db:
                set_context(db, company_id=company_id, user_id=None)
                notify_payment(db, db.get(Payment, notify_id), sender)
                db.commit()
        except Exception as e:  # noqa: BLE001 - the payment is recorded; a lost receipt is not fatal
            log.error("Daraja callback %s (company %s): receipt not queued: %s",
                      cb_id, company_id, type(e).__name__)
