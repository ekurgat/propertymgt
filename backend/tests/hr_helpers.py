"""Shared fixtures for HR tests: a company with HR switched on and its admin logged in."""

from sqlalchemy import text

from tests.factories import add_membership, login, make_company, make_user


def hr_world(owner_engine) -> dict:
    """Company 'Acme' with hr_enabled, an admin and a staff user (default role)."""
    with owner_engine.begin() as c:
        co = make_company(c, "Acme")
        c.execute(text("update companies set hr_enabled = true where id = :c"), {"c": co})
        admin = make_user(c, "admin@acme.co.ke")
        staff = make_user(c, "staff@acme.co.ke")
        add_membership(c, co, admin, "company_admin")
        staff_m = add_membership(c, co, staff, "company_staff")
    return {"company": co, "staff_m": staff_m}


def as_user(client, email):
    other = client.__class__(client.app)
    login(other, email)
    return other


def employee_body(**kw) -> dict:
    body = {"full_name": "Jane Wanjiru", "start_date": "2026-01-01", "pay_method": "cash"}
    body.update(kw)
    return body
