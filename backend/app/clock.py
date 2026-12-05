"""Business clock: dates are Nairobi dates. Monkeypatch `today` in tests."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Africa/Nairobi")


def today() -> date:
    return datetime.now(TZ).date()
