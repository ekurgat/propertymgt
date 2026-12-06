import logging
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import platform_engine
from app.jobs import late_penalties, runner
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


def test_advisory_lock_skips_when_held(monkeypatch):
    ran = []
    monkeypatch.setattr(runner, "JOBS", [lambda today: ran.append(today)])
    with platform_engine.connect() as holder:
        assert holder.exec_driver_sql(
            "select pg_try_advisory_lock(%s)", (runner.LOCK_KEY,)).scalar()
        try:
            runner.run_due_jobs(TODAY)
        finally:
            holder.exec_driver_sql("select pg_advisory_unlock(%s)", (runner.LOCK_KEY,))
    assert ran == []
    runner.run_due_jobs(TODAY)  # lock free again (and released by the previous run)
    assert ran == [TODAY]


def test_failing_job_does_not_stop_next(monkeypatch):
    ran = []

    def bad(today):
        raise RuntimeError("boom")

    monkeypatch.setattr(runner, "JOBS", [bad, lambda today: ran.append(today)])
    runner.run_due_jobs(TODAY)
    assert ran == [TODAY]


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
