"""Platform-managed statutory rates and effective-date lookup."""

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.payroll.rules import rules_for
from tests.factories import add_membership, login, make_company, make_user


def _body(effective_from="2026-07-01", **over):
    b = {
        "effective_from": effective_from,
        "paye_bands": [{"upto": "24000.00", "rate": "0.10"}, {"upto": None, "rate": "0.30"}],
        "personal_relief": "2400.00", "disability_exemption": "150000.00",
        "nssf_rate": "0.06", "nssf_lel": "9000.00", "nssf_uel": "108000.00",
        "shif_rate": "0.0275", "shif_min": "300.00", "shif_cap": None,
        "levy_employee_rate": "0.015", "levy_employer_rate": "0.015",
        "pension_cap": "30000.00", "insurance_relief_rate": "0.15",
        "insurance_relief_cap": "5000.00",
        "nssf_deductible": True, "shif_deductible": True, "levy_deductible": True,
        "notes": None,
    }
    b.update(over)
    return b


@pytest.fixture
def admin(client, owner_engine):
    with owner_engine.begin() as c:
        make_user(c, "root@tenms.io", is_platform_admin=True)
    login(client, "root@tenms.io")
    return client


def test_list_returns_seed(admin):
    r = admin.get("/api/platform/statutory-rates")
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 1 and rows[0]["effective_from"] == "2026-02-01"
    assert rows[0]["rate_in_use"] is False
    assert rows[0]["personal_relief"].count(".") == 1


def test_create_and_effective_lookup(admin, owner_engine):
    r = admin.post("/api/platform/statutory-rates", json=_body())
    assert r.status_code == 201, r.text
    new_id = r.json()["id"]
    with Session(owner_engine) as db:
        assert rules_for(db, 2026, 7).id == new_id
        seed = rules_for(db, 2026, 6)
        assert seed.id != new_id and seed.bands[-1].upto is None
        with pytest.raises(DomainError) as e:
            rules_for(db, 2026, 1)
        assert e.value.status == 422 and e.value.code == "no_statutory_rates"
    with owner_engine.begin() as c:
        n = c.execute(text("select count(*) from audit_log where action = "
                           "'platform.statutory_rate.created'")).scalar()
    assert n == 1


def test_duplicate_effective_date(admin):
    r = admin.post("/api/platform/statutory-rates", json=_body("2026-02-01"))
    assert r.status_code == 409 and r.json()["detail"] == "effective_date_taken"


@pytest.mark.parametrize("bands", [
    [{"upto": "24000.00", "rate": "0.10"}, {"upto": "50000.00", "rate": "0.30"}],
    [{"upto": None, "rate": "0.10"}, {"upto": "50000.00", "rate": "0.30"}],
    [{"upto": "50000.00", "rate": "0.10"}, {"upto": "24000.00", "rate": "0.30"}, {"upto": None, "rate": "0.3"}],
    [{"upto": "24000.00", "rate": "1.5"}, {"upto": None, "rate": "0.30"}],
    [],
])
def test_invalid_bands(admin, bands):
    r = admin.post("/api/platform/statutory-rates", json=_body(paye_bands=bands))
    assert r.status_code == 422
    assert "invalid_bands" in r.text


def test_put_in_use_conflict(admin, owner_engine):
    rid = admin.get("/api/platform/statutory-rates").json()[0]["id"]
    with owner_engine.begin() as c:
        co = make_company(c, "Acme")
        c.execute(text("insert into payroll_runs (company_id, year, month, status, statutory_rate_id) "
                       "values (:c, 2026, 3, 'approved', :r)"), {"c": co, "r": rid})
    r = admin.put(f"/api/platform/statutory-rates/{rid}", json=_body("2026-02-01"))
    assert r.status_code == 409 and "rate_in_use" in r.text


def test_put_updates_unused(admin):
    rid = admin.post("/api/platform/statutory-rates", json=_body()).json()["id"]
    r = admin.put(f"/api/platform/statutory-rates/{rid}", json=_body("2026-08-01", personal_relief="2500.00"))
    assert r.status_code == 200, r.text
    assert r.json()["personal_relief"] == "2500.00" and r.json()["effective_from"] == "2026-08-01"


def test_non_platform_forbidden(client, owner_engine):
    with owner_engine.begin() as c:
        co = make_company(c, "Acme")
        add_membership(c, co, make_user(c, "a@acme.co.ke"), "company_admin")
    login(client, "a@acme.co.ke")
    assert client.get("/api/platform/statutory-rates").status_code == 403
    assert client.post("/api/platform/statutory-rates", json=_body()).status_code == 403


def test_current_for_company(client, owner_engine):
    with owner_engine.begin() as c:
        co = make_company(c, "Acme")
        add_membership(c, co, make_user(c, "a@acme.co.ke"), "company_admin")
        make_user(c, "root@tenms.io", is_platform_admin=True)
    login(client, "a@acme.co.ke")
    assert client.get("/api/payroll/rates/current").status_code == 404
    with owner_engine.begin() as c:
        c.execute(text("update companies set hr_enabled = true where id = :c"), {"c": co})
    r = client.get("/api/payroll/rates/current")
    assert r.status_code == 200, r.text
    assert r.json()["effective_from"] == "2026-02-01"
