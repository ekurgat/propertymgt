"""Dev-only demo account list (app.auth.demo)."""

from types import SimpleNamespace

import pytest

from app.auth import demo

ADMIN = "admin@kilima.test"
STAFF = "staff@kilima.test"
TENANT = "tenant@kilima.test"


def _settings(monkeypatch, env, **values):
    base = dict.fromkeys(
        ("demo_platform_admin_email", "demo_platform_admin_password", "demo_admin_email",
         "demo_admin_password", "demo_staff_email", "demo_staff_password", "demo_tenant_email",
         "demo_tenant_password"))
    monkeypatch.setattr(demo, "get_settings", lambda: SimpleNamespace(env=env, **base | values))


def test_lists_configured_accounts_in_dev(client, monkeypatch):
    _settings(monkeypatch, "dev", demo_admin_email=" Admin@Kilima.test ",
              demo_admin_password="pw-admin", demo_staff_email=STAFF,
              demo_staff_password="pw-staff", demo_tenant_email=TENANT,
              demo_tenant_password="pw-tenant")
    assert client.get("/api/auth/demo-accounts").json() == [
        {"key": "company_admin", "label": "Company admin", "email": ADMIN,
         "password": "pw-admin"},
        {"key": "company_staff", "label": "Company staff", "email": STAFF,
         "password": "pw-staff"},
        {"key": "tenant", "label": "Tenant", "email": TENANT, "password": "pw-tenant"},
    ]


def test_account_without_a_password_is_left_out(client, monkeypatch):
    _settings(monkeypatch, "dev", demo_admin_email=ADMIN)
    assert client.get("/api/auth/demo-accounts").json() == []


@pytest.mark.parametrize("env", ["test", "prod"])
def test_empty_outside_dev(client, monkeypatch, env):
    _settings(monkeypatch, env, demo_admin_email=ADMIN, demo_admin_password="pw-admin")
    assert client.get("/api/auth/demo-accounts").json() == []


def test_no_passwordless_login_endpoint(client, monkeypatch):
    _settings(monkeypatch, "dev", demo_admin_email=ADMIN, demo_admin_password="pw-admin")
    r = client.post("/api/auth/demo-login", json={"key": "company_admin"})
    assert r.status_code in (403, 404, 405)
    assert "tenms_access" not in client.cookies
