import asyncio
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from app import clock
from app.config import get_settings
from app.db import platform_engine
from app.jobs.email_outbox import drain_outbox
from app.jobs.late_penalties import run_late_penalties
from app.platform.billing import run_platform_billing

logger = logging.getLogger(__name__)

FIRST_RUN_DELAY = int(os.environ.get("JOBS_FIRST_RUN_DELAY", "60"))  # seconds; env for dev checks
TICK = 60  # seconds between checks for due jobs


@dataclass(frozen=True)
class Job:
    fn: Callable[[date], object]
    interval: int  # seconds between runs
    lock_key: int  # cluster-wide advisory lock: one process runs the job at a time

    @property
    def name(self) -> str:
        return getattr(self.fn, "__name__", repr(self.fn))


PENALTIES = Job(run_late_penalties, 3600, 7351001)
EMAIL_OUTBOX = Job(drain_outbox, 60, 7351002)
# Jobs must be idempotent: every worker process runs the loop and may run each job once per
# interval (the advisory lock only stops two running at the same instant).
PLATFORM_BILLING = Job(run_platform_billing, 3600, 7351004)
JOBS: list[Job] = [PENALTIES, EMAIL_OUTBOX, PLATFORM_BILLING]

# monotonic time of each job's last run in this process
_last_run: dict[Job, float] = {}

# handle of the background loop; None when jobs are not running
task: asyncio.Task | None = None


def run_job(job: Job, today: date) -> bool:
    """Run one job under its advisory lock, so that only one process (of several workers)
    runs it at a time. False when another process holds the lock (not run)."""
    with platform_engine.connect() as conn:
        if not conn.exec_driver_sql("select pg_try_advisory_lock(%s)", (job.lock_key,)).scalar():
            logger.info("jobs: another process holds the %s lock, skipping", job.name)
            return False
        try:
            try:
                job.fn(today)
            except Exception:
                logger.exception("jobs: %s failed", job.name)
            return True
        finally:
            try:
                conn.exec_driver_sql("select pg_advisory_unlock(%s)", (job.lock_key,))
            finally:
                conn.rollback()


def run_due_jobs(today: date, now: float | None = None) -> None:
    """Run every job whose interval has elapsed since its last run here (a job skipped
    because another process held its lock is tried again on the next tick)."""
    now = time.monotonic() if now is None else now
    for job in JOBS:
        last = _last_run.get(job)
        if last is not None and now - last < job.interval:
            continue
        if run_job(job, today):
            _last_run[job] = now


async def _loop() -> None:
    await asyncio.sleep(FIRST_RUN_DELAY)
    while True:
        try:
            await asyncio.to_thread(lambda: run_due_jobs(clock.today()))
        except Exception:
            logger.exception("jobs: run failed")
        await asyncio.sleep(TICK)


def _configure_logging() -> None:
    """uvicorn leaves the root logger at WARNING, so make app.jobs emit INFO itself."""
    log = logging.getLogger("app.jobs")
    log.setLevel(logging.INFO)
    if not log.handlers:
        h = logging.StreamHandler()
        h.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
        log.addHandler(h)
        log.propagate = False  # no duplicate lines via root handlers


def start() -> None:
    global task
    s = get_settings()
    if s.env == "test" or not s.jobs_enabled:
        return
    _configure_logging()
    task = asyncio.create_task(_loop())


async def stop() -> None:
    global task
    if task is None:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    task = None
