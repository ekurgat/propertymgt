import logging
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import platform_engine
from app.jobs import email_outbox, late_penalties, runner
from app.platform.billing import run_platform_billing
from tests.factories import make_company

TODAY = date(2026, 11, 10)


@pytest.fixture
def companies(owner_engine):
    with owner_engine.begin() as c:
        ids = [make_company(c, n) for n in ("A Ltd", "B Ltd", "C Ltd")]
        c.execute(text("update companies set late_penalty_rate = 10 where id in (:a, :b)"),
                  {"a": ids[0], "b": ids[1]})
    return ids


def _fake_apply(calls, fail_for=()):
    def fake(db, company_id, today):
        if company_id in fail_for:
            raise RuntimeError("boom")
        calls.append(company_id)
        return [object(), object()]
    return fake


def test_run_late_penalties_across_companies(companies, monkeypatch):
    calls = []
    monkeypatch.setattr(late_penalties, "apply_late_penalties", _fake_apply(calls))
    assert late_penalties.run_late_penalties(TODAY) == 4
    assert calls == companies[:2]


def test_one_company_failure_isolated(companies, monkeypatch, caplog):
    calls = []
    monkeypatch.setattr(late_penalties, "apply_late_penalties",
                        _fake_apply(calls, fail_for={companies[0]}))
    with caplog.at_level(logging.INFO):
        assert late_penalties.run_late_penalties(TODAY) == 2
    assert calls == [companies[1]]
    assert "jobs: late_penalties charged 2" in caplog.text


@pytest.fixture(autouse=True)
def fresh_schedule(monkeypatch):
    monkeypatch.setattr(runner, "_last_run", {})


def _job(fn, interval=60, lock_key=runner.PENALTIES.lock_key):
    return runner.Job(fn, interval, lock_key)


def test_advisory_lock_skips_when_held(monkeypatch):
    ran = []
    monkeypatch.setattr(runner, "JOBS", [_job(lambda today: ran.append(today))])
    with platform_engine.connect() as holder:
        assert holder.exec_driver_sql(
            "select pg_try_advisory_lock(%s)", (runner.PENALTIES.lock_key,)).scalar()
        try:
            runner.run_due_jobs(TODAY)
        finally:
            holder.exec_driver_sql("select pg_advisory_unlock(%s)", (runner.PENALTIES.lock_key,))
    assert ran == []
    runner.run_due_jobs(TODAY)  # lock free again (and released by the previous run)
    assert ran == [TODAY]


def test_failing_job_does_not_stop_next(monkeypatch):
    ran = []

    def bad(today):
        raise RuntimeError("boom")

    monkeypatch.setattr(runner, "JOBS", [_job(bad), _job(lambda today: ran.append(today))])
    runner.run_due_jobs(TODAY)
    assert ran == [TODAY]


def test_registered_jobs_have_own_interval_and_lock():
    assert [(j.fn, j.interval, j.lock_key) for j in runner.JOBS] == [
        (late_penalties.run_late_penalties, 3600, 7351001),
        (email_outbox.drain_outbox, 60, 7351002),
        (run_platform_billing, 3600, 7351004)]


def test_each_job_runs_on_its_own_interval(monkeypatch):
    ran = []
    hourly = _job(lambda today: ran.append("hourly"), 3600, 7351001)
    minutely = _job(lambda today: ran.append("minutely"), 60, 7351002)
    monkeypatch.setattr(runner, "JOBS", [hourly, minutely])
    for t in (0, 60, 120, 3600):
        runner.run_due_jobs(TODAY, now=1000.0 + t)
    assert ran == ["hourly", "minutely", "minutely", "minutely", "hourly", "minutely"]


def test_job_lock_held_elsewhere_does_not_block_other_jobs(monkeypatch):
    ran = []
    monkeypatch.setattr(runner, "JOBS", [_job(lambda today: ran.append("p"), 3600, 7351001),
                                         _job(lambda today: ran.append("e"), 60, 7351002)])
    with platform_engine.connect() as holder:
        holder.exec_driver_sql("select pg_advisory_lock(7351002)")
        try:
            runner.run_due_jobs(TODAY, now=0.0)
        finally:
            holder.exec_driver_sql("select pg_advisory_unlock(7351002)")
    assert ran == ["p"]
    runner.run_due_jobs(TODAY, now=1.0)  # the skipped job is retried on the next tick
    assert ran == ["p", "e"]


def test_jobs_not_started_in_test_env():
    from app.main import app
    with TestClient(app):
        assert runner.task is None
    assert runner.task is None


@pytest.fixture
def restore_jobs_logger():
    """runner.start() configures the app.jobs logger; put it back so later caplog tests see
    its records."""
    log = logging.getLogger("app.jobs")
    saved = (log.level, list(log.handlers), log.propagate)
    yield
    log.setLevel(saved[0])
    log.handlers[:] = saved[1]
    log.propagate = saved[2]


def test_start_and_stop_task(monkeypatch, restore_jobs_logger):
    import asyncio

    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "env", "dev")
    monkeypatch.setattr(runner, "FIRST_RUN_DELAY", 3600)

    async def go():
        runner.start()
        assert logging.getLogger("app.jobs").getEffectiveLevel() == logging.INFO
        assert runner.task is not None and not runner.task.done()
        await runner.stop()
        assert runner.task is None

    asyncio.run(go())


def test_failure_after_write_rolls_back_only_that_company(companies, owner_engine, monkeypatch):
    calls = []

    def fake(db, company_id, today):
        db.execute(text("insert into audit_log (company_id, action) values (:c, 'jobs.test')"),
                   {"c": company_id})
        if company_id == companies[0]:
            raise RuntimeError("boom")
        calls.append(company_id)
        return [object()]

    monkeypatch.setattr(late_penalties, "apply_late_penalties", fake)
    assert late_penalties.run_late_penalties(TODAY) == 1
    with owner_engine.begin() as c:
        rows = c.execute(text("select company_id from audit_log where action = 'jobs.test'")).all()
    assert [r.company_id for r in rows] == [companies[1]]
