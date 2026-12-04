from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.auth.deps import CompanyContext, require_role
from app.models import Company

router = APIRouter(prefix="/api/company", tags=["company"])


class CompanyBrief(BaseModel):
    id: int
    name: str
    status: str


@router.get("", response_model=CompanyBrief)
def get_company(
    ctx: Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))],
) -> CompanyBrief:
    c = ctx.db.get(Company, ctx.company_id)
    return CompanyBrief(id=c.id, name=c.name, status=c.status)
