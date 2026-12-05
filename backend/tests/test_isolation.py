"""Standing cross-company isolation suite.

Company A's admin must never see or change company B's data. Guessing a numeric id that
belongs to B yields 404. Later plans extend COMPANY_SCOPED_ROUTES whenever they add a route
with a path parameter; test_route_list_is_complete fails until they do.
"""

import re

import pytest
from sqlalchemy import text

from app.main import app
from tests.factories import add_membership, login, make_company, make_user

# (method, path_template, body). Templates use {property_id}, {unit_id}, {membership_id},
# {tenant_id}, {tenancy_id}.
COMPANY_SCOPED_ROUTES: list[tuple[str, str, dict | None]] = [
    ("GET", "/api/properties/{property_id}", None),
    ("PATCH", "/api/properties/{property_id}", {"name": "Hijacked"}),
    ("POST", "/api/properties/{property_id}/archive", None),
    ("GET", "/api/properties/{property_id}/units", None),
    (
        "POST",
        "/api/properties/{property_id}/units",
        {"label": "999", "unit_type": "studio", "default_rent": "1000"},
    ),
    ("PATCH", "/api/units/{unit_id}", {"label": "Hijacked"}),
    ("POST", "/api/units/{unit_id}/archive", None),
    ("POST", "/api/staff/{membership_id}/deactivate", None),
    ("GET", "/api/tenants/{tenant_id}", None),
    ("PATCH", "/api/tenants/{tenant_id}", {"full_name": "Hijacked"}),
    ("POST", "/api/tenants/{tenant_id}/invite", None),
    ("PATCH", "/api/tenancies/{tenancy_id}", {"monthly_rent": "1"}),
    ("POST", "/api/tenancies/{tenancy_id}/end", {"end_date": "2026-12-31", "apply_deposit": True}),
    ("POST", "/api/tenancies/{tenancy_id}/refund", {"amount": "1", "reason": "x"}),
    ("GET", "/api/tenancies/{tenancy_id}/ledger", None),
    ("GET", "/api/tenancies/{tenancy_id}/invoices", None),
    ("GET", "/api/tenancies/{tenancy_id}/payments", None),
    ("GET", "/api/tenancies/{tenancy_id}/readings", None),
]

# Names used in app route paths -> canonical names used in COMPANY_SCOPED_ROUTES.
PARAM_ALIASES = {"pid": "property_id", "uid": "unit_id"}
EXCLUDED_PREFIXES = ("/api/platform/", "/api/invitations/", "/api/auth/")


def _canonical(path: str) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: "{" + PARAM_ALIASES.get(m.group(1), m.group(1)) + "}", path)


@pytest.fixture
def world(owner_engine, client):
    ids: dict[str, dict] = {}
    with owner_engine.begin() as c:
        for key, name in (("a", "Alpha Ltd"), ("b", "Bravo Ltd")):
            co = make_company(c, name)
            admin = make_user(c, f"admin@{key}.co.ke", full_name=f"{name} Admin")
            admin_m = add_membership(c, co, admin, "company_admin")
            staff = make_user(c, f"staff@{key}.co.ke", full_name=f"{name} Staffer")
            staff_m = add_membership(c, co, staff, "company_staff")
            prop = c.execute(
                text(
                    "insert into properties (company_id, name, location) "
                    "values (:c, :n, 'Nairobi') returning id"
                ),
                {"c": co, "n": f"{name} Towers"},
            ).scalar_one()
            unit = c.execute(
                text(
                    "insert into units (company_id, property_id, label, unit_type, default_rent) "
                    "values (:c, :p, :l, 'studio', 5000) returning id"
                ),
                {"c": co, "p": prop, "l": f"{key.upper()}-101"},
            ).scalar_one()
            tenant = c.execute(
                text(
                    "insert into tenants (company_id, full_name, email) "
                    "values (:c, :n, :e) returning id"
                ),
                {"c": co, "n": f"{name} Tenant", "e": f"tenant@{key}.co.ke"},
            ).scalar_one()
            tenancy = c.execute(
                text(
                    "insert into tenancies (company_id, tenant_id, unit_id, start_date, "
                    "monthly_rent, account_number) values (:c, :t, :u, '2026-11-01', 5000, "
                    ":a) returning id"
                ),
                {"c": co, "t": tenant, "u": unit, "a": f"ACC-{key.upper()}"},
            ).scalar_one()
            ids[key] = {
                "company": co, "name": name, "admin_m": admin_m, "staff_m": staff_m,
                "property": prop, "unit": unit, "tenant": tenant, "tenancy": tenancy,
            }
    login(client, "admin@a.co.ke")
    return ids


def _snapshot(owner_engine, company_id: int) -> dict[str, list[tuple]]:
    with owner_engine.connect() as c:
        return {
            t: [tuple(r) for r in c.execute(
                text(f"select * from {t} where company_id = :c order by id"), {"c": company_id}
            )]
            for t in ("properties", "units", "memberships", "tenants", "tenancies",
                      "tenancy_charges", "invoices", "ledger_entries", "meter_readings",
                      "invitations")
        }


def test_list_endpoints_never_show_other_company(client, world):
    a, b = world["a"], world["b"]
    responses = [
        client.get("/api/properties"),
        client.get("/api/properties?include_archived=true"),
        client.get(f"/api/properties/{a['property']}/units"),
        client.get("/api/staff"),
        client.get("/api/tenants?status=all"),
    ]
    for r in responses:
        assert r.status_code == 200, r.text
        body = r.text
        assert b["name"] not in body
        assert "@b.co.ke" not in body
        assert "B-101" not in body
    props = responses[0].json()
    assert [p["id"] for p in props] == [a["property"]]
    members = {m["membership_id"] for m in responses[3].json()["members"]}
    assert members == {a["admin_m"], a["staff_m"]}
    assert not members & {b["admin_m"], b["staff_m"]}
    units = [u["id"] for u in responses[2].json()]
    assert units == [a["unit"]]
    assert [t["id"] for t in responses[4].json()] == [a["tenant"]]


@pytest.mark.parametrize(
    ("method", "template", "body"),
    COMPANY_SCOPED_ROUTES,
    ids=[f"{m} {p}" for m, p, _ in COMPANY_SCOPED_ROUTES],
)
def test_guessing_other_company_ids_is_404(client, owner_engine, world, method, template, body):
    b = world["b"]
    path = template.format(
        property_id=b["property"], unit_id=b["unit"], membership_id=b["staff_m"],
        tenant_id=b["tenant"], tenancy_id=b["tenancy"],
    )
    before = _snapshot(owner_engine, b["company"])
    assert before["properties"] and before["units"] and before["memberships"]

    r = client.request(method, path, json=body)

    assert r.status_code == 404, f"{method} {path} -> {r.status_code}: {r.text}"
    assert _snapshot(owner_engine, b["company"]) == before


def test_route_list_is_complete():
    covered = {(m, _canonical(p)) for m, p, _ in COMPANY_SCOPED_ROUTES}
    # app.routes holds lazy router wrappers in this FastAPI version, so the public OpenAPI
    # schema (which flattens every included router) is the reliable (method, path) source.
    actual = set()
    for path, operations in app.openapi()["paths"].items():
        if not path.startswith("/api/") or "{" not in path:
            continue
        if path.startswith(EXCLUDED_PREFIXES):
            continue
        for method in operations:
            if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                actual.add((method.upper(), _canonical(path)))
    missing = sorted(actual - covered)
    stale = sorted(covered - actual)
    assert not missing, (
        "Routes with a path parameter lack a cross-company isolation case in "
        f"COMPANY_SCOPED_ROUTES: {missing}"
    )
    assert not stale, f"COMPANY_SCOPED_ROUTES lists routes that no longer exist: {stale}"
