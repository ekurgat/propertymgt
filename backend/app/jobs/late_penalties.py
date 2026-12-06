import logging
from datetime import date

from sqlalchemy import select

from app.billing.penalties import apply_late_penalties
from app.db import AppSession, PlatformSession, set_context
from app.models import Company

logger = logging.getLogger(__name__)


def run_late_penalties(today: date) -> int:
    """Charge late-rent penalties for every active company that has them on.

    Each company runs in its own RLS-scoped transaction; a failure rolls back that company
    only. Returns the number of penalties charged.
    """
    with PlatformSession() as db:
        company_ids = list(db.scalars(
            select(Company.id)
            .where(Company.status == "active", Company.late_penalty_rate.is_not(None))
            .order_by(Company.id)))
    total = 0
    for company_id in company_ids:
        try:
            with AppSession() as db:
                set_context(db, company_id=company_id, user_id=None)
                charged = apply_late_penalties(db, company_id, today)
                db.commit()
            total += len(charged)
        except Exception:
            logger.exception("jobs: late_penalties failed for company %s", company_id)
    logger.info("jobs: late_penalties charged %d", total)
    return total
