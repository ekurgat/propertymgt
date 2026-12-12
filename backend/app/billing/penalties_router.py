"""Late-penalty actions (admin only)."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, field_validator

from app.auth.deps import CompanyContext, require_perm, require_role
from app.billing import penalties
from app.billing.service import money
from app.errors import DomainError
from app.models import LatePenalty
from app.tenants.schemas import MoneyOut

router = APIRouter(prefix="/api/penalties", tags=["penalties"])

AdminOnly = Annotated[CompanyContext, Depends(require_role("company_admin"))]
CanPenaltiesWaive = Annotated[CompanyContext, Depends(require_perm("penalties.waive"))]


class WaiveIn(BaseModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        v = v.strip()
        if not 1 <= len(v) <= 200:
            raise ValueError("reason must be 1-200 characters")
        return v


class WaivedOut(BaseModel):
    id: int
    amount: MoneyOut
    waived_at: datetime
    waive_reason: str


@router.post("/{penalty_id}/waive", response_model=WaivedOut)
def waive(penalty_id: int, body: WaiveIn, ctx: CanPenaltiesWaive) -> WaivedOut:
    p = ctx.db.get(LatePenalty, penalty_id)
    if p is None:
        raise DomainError(404, "not_found")
    penalties.waive_penalty(ctx.db, p, reason=body.reason, actor_user_id=ctx.user.id)
    return WaivedOut(id=p.id, amount=money(p.amount), waived_at=p.waived_at,
                     waive_reason=p.waive_reason)
