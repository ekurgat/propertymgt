"""Dev-only list of the seeded demo accounts, for the login page's "Demo accounts" modal.

Picking an account there fills the sign-in form, so the response carries the demo
passwords. It is therefore empty unless ENV=dev (ENV defaults to prod), and only ever
holds the accounts named by the DEMO_* settings in backend/.env.
"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import get_settings

router = APIRouter(prefix="/api/auth", tags=["auth"])

DemoKey = Literal["platform_admin", "company_admin", "company_staff", "tenant"]


class DemoAccountOut(BaseModel):
    key: DemoKey
    label: str
    email: str
    password: str


@router.get("/demo-accounts", response_model=list[DemoAccountOut])
def demo_accounts() -> list[DemoAccountOut]:
    s = get_settings()
    if s.env != "dev":
        return []
    configured = (
        ("platform_admin", "Platform admin", s.demo_platform_admin_email,
         s.demo_platform_admin_password),
        ("company_admin", "Company admin", s.demo_admin_email, s.demo_admin_password),
        ("company_staff", "Company staff", s.demo_staff_email, s.demo_staff_password),
        ("tenant", "Tenant", s.demo_tenant_email, s.demo_tenant_password),
    )
    return [
        DemoAccountOut(key=key, label=label, email=email.strip().lower(), password=password)
        for key, label, email, password in configured
        if email and email.strip() and password
    ]
