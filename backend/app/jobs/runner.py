import asyncio
import logging
import os
from collections.abc import Callable
from datetime import date

from app import clock
from app.config import get_settings
from app.db import platform_engine
from app.jobs.late_penalties import run_late_penalties

logger = logging.getLogger(__name__)

LOCK_KEY = 7351001
FIRST_RUN_DELAY = int(os.environ.get("JOBS_FIRST_RUN_DELAY", "60"))  # seconds; env for dev checks
INTERVAL = 3600

JOBS: list[Callable[[date], object]] = [run_late_penalties]

# handle of the background loop; None when jobs are not running
task: asyncio.Task | None = None


def run_due_jobs(today: date) -> None:
    """Run every job once, under a cluster-wide advisory lock so that only one
    process (of several workers) runs them at a time."""
    with platform_engine.connect() as conn:
        if not conn.exec_driver_sql("select pg_try_advisory_lock(%s)", (LOCK_KEY,)).scalar():
            logger.info("jobs: another process holds the lock, skipping")
            return
        try:
            for job in JOBS:
                try:
                    job(today)
                except Exception:
                    logger.exception("jobs: %s failed", getattr(job, "__name__", job))
        finally:
            try:
                conn.exec_driver_sql("select pg_advisory_unlock(%s)", (LOCK_KEY,))
            finally:
                conn.rollback()


async def _loop() -> None:
    await asyncio.sleep(FIRST_RUN_DELAY)
    while True:
        try:
            await asyncio.to_thread(lambda: run_due_jobs(clock.today()))
        except Exception:
            logger.exception("jobs: run failed")
        await asyncio.sleep(INTERVAL)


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
