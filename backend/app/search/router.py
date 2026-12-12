from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from app.auth.deps import CompanyContext, require_role
from app.models import Invoice, Payment, Property, Tenancy, Tenant, Unit
from app.payments.router import like

router = APIRouter(prefix="/api", tags=["search"])

Ctx = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
PER_KIND = 5
MIN_CHARS = 2


class SearchResult(BaseModel):
    kind: Literal["tenant", "invoice", "payment", "property"]
    id: int
    title: str
    subtitle: str
    url: str


class SearchOut(BaseModel):
    results: list[SearchResult]


def _join(*parts: str | None, sep: str = " · ") -> str:
    return sep.join(p for p in parts if p)


def _tenants(db, pat: str) -> list[SearchResult]:
    ids = [i for (i,) in db.execute(
        select(Tenant.id).outerjoin(Tenancy, Tenancy.tenant_id == Tenant.id)
        .outerjoin(Unit, Unit.id == Tenancy.unit_id)
        .where(or_ilike(pat, Tenant.full_name, Tenant.phone, Tenancy.account_number, Unit.label))
        .group_by(Tenant.id).order_by(func.min(func.lower(Tenant.full_name)), Tenant.id)
        .limit(PER_KIND))]
    if not ids:
        return []
    names = {i: n for i, n in db.execute(select(Tenant.id, Tenant.full_name).where(Tenant.id.in_(ids)))}
    best: dict[int, tuple] = {}
    for tenant_id, account, unit, prop in db.execute(
        select(Tenancy.tenant_id, Tenancy.account_number, Unit.label, Property.name)
        .join(Unit, Unit.id == Tenancy.unit_id).join(Property, Property.id == Unit.property_id)
        .where(Tenancy.tenant_id.in_(ids))
        .order_by((Tenancy.status == "active").asc(), Tenancy.id.asc())
    ):
        best[tenant_id] = (account, unit, prop)  # last row wins: active, newest
    return [SearchResult(kind="tenant", id=i, title=names[i],
                         subtitle=_join(*best.get(i, ())), url=f"/tenants/{i}") for i in ids]


def or_ilike(pat: str, *cols):
    return or_(*(c.ilike(pat, escape="\\") for c in cols))


@router.get("/search", response_model=SearchOut)
def search(ctx: Ctx, q: str = "") -> SearchOut:
    """Global search over tenants, invoices, payments and properties (≤ 5 each). Tenants,
    invoices and payments are searched only when the user may view them."""
    q = q.strip()
    if len(q) < MIN_CHARS:
        return SearchOut(results=[])
    db, pat = ctx.db, like(q)
    out = _tenants(db, pat) if ctx.can("tenants.view") else []
    for inv, tenant in db.execute(
        select(Invoice, Tenant).join(Tenancy, Tenancy.id == Invoice.tenancy_id)
        .join(Tenant, Tenant.id == Tenancy.tenant_id)
        .where(or_ilike(pat, Invoice.number)).order_by(Invoice.period.desc(), Invoice.id.desc())
        .limit(PER_KIND)
    ) if ctx.can("billing.view") else ():
        out.append(SearchResult(kind="invoice", id=inv.id, title=inv.number or "",
                                subtitle=_join(tenant.full_name, f"{inv.period:%b %Y}"),
                                url=f"/invoices/{inv.id}"))
    for pay, tenant in db.execute(
        select(Payment, Tenant).outerjoin(Tenancy, Tenancy.id == Payment.tenancy_id)
        .outerjoin(Tenant, Tenant.id == Tenancy.tenant_id)
        .where(or_ilike(pat, Payment.reference))
        .order_by(Payment.paid_at.desc(), Payment.id.desc()).limit(PER_KIND)
    ) if ctx.can("payments.view") else ():
        out.append(SearchResult(
            kind="payment", id=pay.id, title=pay.reference or "",
            subtitle=f"{tenant.full_name if tenant else 'Suspense'} · KSh {pay.amount:,.2f}",
            url=f"/payments?q={quote(pay.reference or '', safe='')}"))
    units = (select(func.count()).where(Unit.property_id == Property.id, Unit.is_active)
             .scalar_subquery())
    for prop, n in db.execute(
        select(Property, units).where(or_ilike(pat, Property.name))
        .order_by(func.lower(Property.name), Property.id).limit(PER_KIND)
    ):
        out.append(SearchResult(kind="property", id=prop.id, title=prop.name,
                                subtitle=f"{n} units", url=f"/properties/{prop.id}"))
    return SearchOut(results=out)
