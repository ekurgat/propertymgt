"""Daraja C2B confirmation callbacks → payments (spec §8.3).

A callback arrives with no session. Its URL token is resolved to a company by the SECURITY
DEFINER function `daraja_company_for_token` (migration 0009); everything else runs on the app
role under that company's RLS context, so a token can only ever write into its own company.

The raw callback is committed first (its own transaction), then processed in a second one; if
processing fails, that transaction is rolled back and the error is recorded on the callback
row in a third. Nothing Safaricom sends is lost, and staff can enter a failed one by hand.
"""

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app import clock
from app.billing import service
from app.db import AppSession, set_context
from app.emailer import EmailSender
from app.errors import DomainError
from app.models import DarajaCallback, Payment
from app.payments.router import notify_payment
from app.payments.statements import _tenancies_by_account, parse_amount

log = logging.getLogger(__name__)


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


def _paid_at(v: Any) -> datetime:
    """TransTime `YYYYMMDDHHmmss`, Nairobi local time."""
    s = _str(v)
    try:
        return datetime.strptime(s or "", "%Y%m%d%H%M%S").replace(tzinfo=clock.TZ)
    except ValueError as e:
        raise DomainError(422, "invalid_trans_time") from e


def record_confirmation(db: Session, raw: dict[str, Any]) -> tuple[Payment, bool]:
    """Create the payment of one confirmation (source 'daraja', method 'mpesa') under the
    current company context: matched when BillRefNumber is a tenancy's account number
    (case-insensitive, stripped; an active tenancy wins), else unmatched (suspense).
    Returns (payment, matched). DomainError invalid_callback / invalid_amount /
    invalid_trans_time, or duplicate_reference when the TransID is already recorded."""
    reference = _str(raw.get("TransID"))
    if reference is None:
        raise DomainError(422, "invalid_callback")
    amount = parse_amount(raw.get("TransAmount"))
    if amount is None or not amount.is_finite() or amount <= Decimal(0):
        raise DomainError(422, "invalid_amount")
    account_ref = _str(raw.get("BillRefNumber"))
    names = [_str(raw.get(k)) for k in ("FirstName", "MiddleName", "LastName")]
    common = {
        "amount": amount, "paid_at": _paid_at(raw.get("TransTime")), "method": "mpesa",
        "reference": reference.upper(), "account_ref": account_ref,
        "payer_name": " ".join(n for n in names if n) or None,
        "payer_phone": _str(raw.get("MSISDN")), "source": "daraja", "actor_user_id": None,
    }
    match = _tenancies_by_account(db, {account_ref.upper()}) if account_ref else {}
    if match:
        tenancy_id = next(iter(match.values()))[0]
        return service.record_payment(db, tenancy_id=tenancy_id, **common), True
    return service.record_unmatched_payment(db, **common), False


def handle_confirmation(company_id: int, raw: dict[str, Any], sender: EmailSender) -> None:
    """Log the raw callback, then process it. Never raises for a processing failure: the
    error is stored on the callback row (Safaricom is still told the callback was accepted)."""
    with AppSession() as db:
        set_context(db, company_id=company_id, user_id=None)
        cb = DarajaCallback(company_id=company_id, raw=raw)
        db.add(cb)
        db.commit()
        cb_id = cb.id

    with AppSession() as db:
        try:
            set_context(db, company_id=company_id, user_id=None)
            cb = db.get(DarajaCallback, cb_id)
            try:
                payment, matched = record_confirmation(db, raw)
            except DomainError as e:
                if e.code != "duplicate_reference":
                    raise
                cb.error, cb.processed_at = "duplicate_reference", func.now()
            else:
                cb.payment_id, cb.processed_at = payment.id, func.now()
                if matched:
                    notify_payment(db, payment, sender)  # queued: sent after the response
            db.commit()
            return
        except Exception as e:
            db.rollback()
            error = e.code if isinstance(e, DomainError) else type(e).__name__
            log.exception("Daraja callback %s (company %s) failed: %s", cb_id, company_id, error)

    with AppSession() as db:
        set_context(db, company_id=company_id, user_id=None)
        cb = db.get(DarajaCallback, cb_id)
        cb.error = error[:200]
        db.commit()
