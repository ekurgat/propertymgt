from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import set_context


def test_statutory_seed_row(owner_engine):
    with owner_engine.connect() as c:
        row = c.execute(
            text("select effective_from, personal_relief, nssf_uel, shif_min from statutory_rates")
        ).one()
    assert tuple(row) == (date(2026, 2, 1), Decimal("2400.00"), Decimal("108000.00"), Decimal("300.00"))


def _employee(c, company_id, number, name):
    return c.execute(
        text(
            "insert into employees (company_id, number, full_name, start_date) "
            "values (:c, :n, :f, '2026-01-01') returning id"
        ),
        {"c": company_id, "n": number, "f": name},
    ).scalar_one()


def test_hr_tables_isolated(owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("insert into companies (name) values ('Alpha'), ('Beta')"))
        _employee(c, 1, "EMP1001", "Ann")
        _employee(c, 2, "EMP1001", "Bob")
    engine = create_engine(get_settings().database_url)
    try:
        db = Session(engine)
        set_context(db, company_id=1, user_id=None, tenant_id=None)
        assert db.execute(text("select count(*) from employees")).scalar_one() == 1
        assert db.execute(text("select count(*) from statutory_rates")).scalar_one() == 1
        db.close()
    finally:
        engine.dispose()


def test_one_regular_run_per_month(owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("insert into companies (name) values ('Alpha')"))
        c.execute(text("insert into payroll_runs (company_id, year, month) values (1, 2026, 3)"))
    with pytest.raises(IntegrityError), owner_engine.begin() as c:
        c.execute(text("insert into payroll_runs (company_id, year, month, sequence) values (1, 2026, 3, 2)"))
    with owner_engine.begin() as c:
        c.execute(
            text(
                "insert into payroll_runs (company_id, year, month, kind, sequence) "
                "values (1, 2026, 3, 'supplementary', 2)"
            )
        )
