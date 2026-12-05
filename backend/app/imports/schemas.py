from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.tenants.schemas import MoneyOut


class ImportRowError(BaseModel):
    field: str  # template column
    code: str  # see app.imports.service.validate


class ImportRow(BaseModel):
    line: int  # 1-based row number in the file
    data: dict[str, str | None]  # cell text per template column
    errors: list[ImportRowError]
    new_property: bool
    new_unit: bool
    new_tenant: bool
    tenancy_id: int | None = None  # set by commit
    account_number: str | None = None  # set by commit (kept or allocated)


class ImportSummary(BaseModel):
    rows: int
    valid: int
    invalid: int
    new_properties: int
    new_units: int
    new_tenants: int
    opening_balance: MoneyOut  # total over valid rows (arrears +, credit −)
    deposit_held: MoneyOut


class ImportListItem(BaseModel):
    id: int
    filename: str
    status: str  # preview | committed | rolled_back
    created_at: datetime
    committed_at: datetime | None
    rolled_back_at: datetime | None
    uploaded_by_name: str | None
    summary: ImportSummary
    # why rollback is refused now (committed imports only): import_has_activity
    rollback_blocked: str | None = None


class ImportOut(ImportListItem):
    rows: list[ImportRow]

    @classmethod
    def build(cls, imp: Any, rows: list[dict], *, uploaded_by_name: str | None,
              summary: dict, rollback_blocked: str | None) -> "ImportOut":
        return cls(id=imp.id, filename=imp.filename, status=imp.status,
                   created_at=imp.created_at, committed_at=imp.committed_at,
                   rolled_back_at=imp.rolled_back_at, uploaded_by_name=uploaded_by_name,
                   summary=ImportSummary(**summary), rollback_blocked=rollback_blocked,
                   rows=[ImportRow.model_validate(r) for r in rows])
