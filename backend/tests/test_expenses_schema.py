import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.permissions import ALL_PERMISSIONS, DEFAULT_STAFF_PERMISSIONS
from app.config import get_settings
from app.db import set_context


def _expense(c, company_id, description, amount="100.00", status="unpaid", paid_on=None):
    return c.execute(
        text(
            "insert into expenses (company_id, expense_date, category, description, amount, status, paid_on) "
            "values (:c, '2026-03-05', 'repairs', :d, :a, :s, :p) returning id"
        ),
        {"c": company_id, "d": description, "a": amount, "s": status, "p": paid_on},
    ).scalar_one()


def _seed(owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("insert into companies (name) values ('Alpha'), ('Beta')"))
        _expense(c, 1, "Fix pipe")
        _expense(c, 2, "Fix roof")


def test_expenses_isolated_by_company(owner_engine):
    _seed(owner_engine)
    engine = create_engine(get_settings().database_url)
    try:
        db = Session(engine)
        set_context(db, company_id=1, user_id=None, tenant_id=None)
        rows = db.execute(text("select description from expenses")).scalars().all()
        assert rows == ["Fix pipe"]
        db.close()
    finally:
        engine.dispose()


def test_expenses_hidden_from_tenant_context(owner_engine):
    _seed(owner_engine)
    engine = create_engine(get_settings().database_url)
    try:
        db = Session(engine)
        set_context(db, company_id=1, user_id=None, tenant_id=7)
        assert db.execute(text("select count(*) from expenses")).scalar_one() == 0
        db.close()
    finally:
        engine.dispose()


def test_paid_requires_paid_on(owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("insert into companies (name) values ('Alpha')"))
    with pytest.raises(IntegrityError), owner_engine.begin() as c:
        _expense(c, 1, "x", status="paid", paid_on=None)
    with pytest.raises(IntegrityError), owner_engine.begin() as c:
        _expense(c, 1, "x", status="unpaid", paid_on="2026-03-06")
    with owner_engine.begin() as c:
        _expense(c, 1, "ok", status="paid", paid_on="2026-03-06")


def test_amount_must_be_positive(owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("insert into companies (name) values ('Alpha')"))
    with pytest.raises(IntegrityError), owner_engine.begin() as c:
        _expense(c, 1, "x", amount="0")


def test_opening_cash_both_or_neither(owner_engine):
    with owner_engine.begin() as c:
        c.execute(text("insert into companies (name) values ('Alpha')"))
    with pytest.raises(IntegrityError), owner_engine.begin() as c:
        c.execute(text("update companies set opening_cash_balance = 10 where id = 1"))
    with owner_engine.begin() as c:
        c.execute(
            text("update companies set opening_cash_balance = 10, opening_cash_date = '2026-01-01' where id = 1")
        )


def test_expense_permissions():
    assert {"expenses.view", "expenses.manage"} <= ALL_PERMISSIONS
    assert "expenses.view" not in DEFAULT_STAFF_PERMISSIONS
    assert "expenses.manage" not in DEFAULT_STAFF_PERMISSIONS
