"""Late-rent penalty: settings (rate, since) and the late_penalties table."""

from datetime import date

import pytest
from sqlalchemy import text

from app import clock
from tests.factories import add_membership, login, make_company, make_user

SETTINGS = {"name": "Palasy Ltd", "water_rate": "180.00", "billing_day": 27, "due_day": 6,
            "move_in_charge_mode": "prorated"}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 10, 1))


def _setup(owner_engine, client, role="company_admin"):
    with owner_engine.begin() as c:
        co = make_company(c, "Palasy Ltd")
        u = make_user(c, "a@palasy.co.ke")
        add_membership(c, co, u, role)
    login(client, "a@palasy.co.ke")
    return co


def _put(client, rate):
    return client.put("/api/company", json={**SETTINGS, "late_penalty_rate": rate})


def test_settings_rate_roundtrip(client, owner_engine):
    _setup(owner_engine, client)
    assert client.get("/api/company").json()["late_penalty_rate"] is None
    r = _put(client, "10")
    assert r.status_code == 200, r.text
    assert r.json()["late_penalty_rate"] == "10.00"
    assert r.json()["late_penalty_since"] == "2026-10-01"
    clock.today = lambda: date(2026, 11, 5)
    r = _put(client, "5")
    assert r.json()["late_penalty_rate"] == "5.00"
    assert r.json()["late_penalty_since"] == "2026-10-01"
    assert client.get("/api/company").json()["late_penalty_since"] == "2026-10-01"
    r = _put(client, None)
    assert r.json()["late_penalty_rate"] is None
    assert r.json()["late_penalty_since"] is None


def test_settings_rate_validation(client, owner_engine):
    _setup(owner_engine, client)
    for bad in ("0", "50.01", "-1"):
        assert _put(client, bad).status_code == 422, bad
    assert _put(client, "50").status_code == 200


def test_staff_cannot_set_rate(client, owner_engine):
    _setup(owner_engine, client, role="company_staff")
    assert _put(client, "10").status_code == 403


def test_late_penalties_table_columns(owner_engine):
    with owner_engine.begin() as c:
        cols = {r[0] for r in c.execute(text(
            "select column_name from information_schema.columns "
            "where table_name = 'late_penalties'"))}
    assert cols == {"id", "company_id", "tenancy_id", "invoice_id", "rate", "base_amount",
                    "amount", "ledger_entry_id", "waived_at", "waived_by", "waive_reason",
                    "waive_entry_id", "created_at"}
