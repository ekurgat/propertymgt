"""Deliver queued transactional emails (the email_outbox table, migration 0016).

`deliver` sends one email: right after the queuing request commits (a background task,
app.emailer.OutboxSender) and from `drain_outbox`, the runner's 60-second job that retries
failed sends. A failed attempt is retried after 1, 5, 15, 60 and 240 minutes; after 6 failed
attempts the email is marked 'failed'. Bodies are never logged, and are wiped once the email
is sent or has finally failed. Delivery is at-least-once: a crash between the SMTP send and
the commit leaves the row pending, so it is sent again.
"""

import logging
from datetime import date, timedelta

from sqlalchemy import func, select

from app.crypto import decrypt
from app.db import PlatformSession
from app.emailer import EmailSender, get_email_sender
from app.models import EmailOutbox

logger = logging.getLogger(__name__)

RETRY_MINUTES = (1, 5, 15, 60, 240)
MAX_ATTEMPTS = len(RETRY_MINUTES) + 1
BATCH = 50
ERROR_CHARS = 500


def _attempt(outbox_id: int, sender: EmailSender, *, due_only: bool) -> str | None:
    """Claim and send one pending email. Returns 'sent', 'failed' (this attempt failed) or
    None when the row is not claimable (locked by another deliverer, not pending, or not
    due when `due_only`)."""
    with PlatformSession() as db:
        q = select(EmailOutbox).where(EmailOutbox.id == outbox_id,
                                      EmailOutbox.status == "pending")
        if due_only:
            q = q.where(EmailOutbox.next_attempt_at <= func.now())
        row = db.scalars(q.with_for_update(skip_locked=True)).first()
        if row is None:
            return None
        try:
            sender.send(row.to_addr, row.subject, decrypt(row.body_enc or ""))
        except Exception as e:  # noqa: BLE001 - any failure is retried
            row.attempts += 1
            row.last_error = f"{type(e).__name__}: {e}"[:ERROR_CHARS]
            if row.attempts >= MAX_ATTEMPTS:
                row.status, row.body_enc = "failed", None
                logger.error("jobs: email_outbox %s failed after %d attempts: %s",
                             row.id, row.attempts, type(e).__name__)
            else:
                row.next_attempt_at = func.now() + timedelta(
                    minutes=RETRY_MINUTES[row.attempts - 1])
                logger.warning("jobs: email_outbox %s attempt %d failed: %s",
                               row.id, row.attempts, type(e).__name__)
            db.commit()
            return "failed"
        row.status, row.sent_at, row.body_enc = "sent", func.now(), None
        db.commit()
        return "sent"


def deliver(outbox_id: int, sender: EmailSender, *, due_only: bool = False) -> bool:
    """Send one queued email now; True when it was sent. Never raises for a send failure
    (the attempt is recorded and retried by the job)."""
    return _attempt(outbox_id, sender, due_only=due_only) == "sent"


def drain_outbox(today: date | None) -> tuple[int, int]:
    """Send up to BATCH due pending emails; returns (sent, failed attempts). Rows locked by
    another deliverer are skipped."""
    with PlatformSession() as db:
        ids = list(db.scalars(
            select(EmailOutbox.id)
            .where(EmailOutbox.status == "pending", EmailOutbox.next_attempt_at <= func.now())
            .order_by(EmailOutbox.next_attempt_at, EmailOutbox.id)
            .limit(BATCH)
            .with_for_update(skip_locked=True)))
        db.rollback()  # release the claim: each email is re-claimed in its own transaction
    sender = get_email_sender()
    sent = failed = 0
    for outbox_id in ids:
        try:
            result = _attempt(outbox_id, sender, due_only=True)
        except Exception:
            logger.exception("jobs: email_outbox %s could not be processed", outbox_id)
            continue
        sent += result == "sent"
        failed += result == "failed"
    if sent or failed:
        logger.info("jobs: email_outbox sent %d failed %d", sent, failed)
    return sent, failed
