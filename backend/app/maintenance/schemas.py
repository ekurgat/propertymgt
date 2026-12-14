from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, field_validator

from app.properties.schemas import Name, OptText
from app.tenants.schemas import OptEmail

Kind = Literal["complaint", "maintenance"]
Category = Literal["plumbing", "electrical", "water", "internet", "security", "cleaning", "structural",
                   "noise", "other"]
Priority = Literal["low", "normal", "high", "urgent"]
Status = Literal["open", "in_progress", "resolved", "closed"]
OPEN_STATUSES = ("open", "in_progress")
DONE_STATUSES = ("resolved", "closed")


def _strip(v):
    return v.strip() if isinstance(v, str) else v


def _max_len(n: int):
    def check(v):
        if v is not None and len(v) > n:
            raise ValueError(f"at most {n} characters")
        return v
    return AfterValidator(check)


Title = Annotated[Name, Field(max_length=120)]
Description = Annotated[str, BeforeValidator(_strip), Field(max_length=4000)]
Note = Annotated[OptText, _max_len(4000)]
Assignee = Annotated[OptText, _max_len(200)]


class PortalMaintenanceIn(BaseModel):
    kind: Kind
    category: Category
    title: Title
    description: Description = ""


class MaintenanceIn(PortalMaintenanceIn):
    property_id: int
    unit_id: int | None = None
    priority: Priority = "normal"


class MaintenancePatch(BaseModel):
    status: Status | None = None
    priority: Priority | None = None
    assigned_to: Assignee = None
    assigned_email: OptEmail = None  # the responsible person's email
    resolution_note: Note = None
    # email the request to the responsible person once the changes are saved
    # (422 assignee_email_required when there is no address)
    notify_assignee: bool = False

    @field_validator("status", "priority")
    @classmethod
    def _not_null(cls, v):
        if v is None:
            raise ValueError("cannot be null")
        return v


class MaintenanceOut(BaseModel):
    id: int
    property_id: int
    property_name: str
    unit_id: int | None
    unit_label: str | None
    tenancy_id: int | None
    tenant_name: str | None
    kind: str
    category: str
    priority: str
    title: str
    description: str
    status: str
    assigned_to: str | None
    assigned_email: str | None = None
    assignee_notified_at: datetime | None = None
    resolution_note: str | None
    # the office logged or changed it since the tenant last opened their requests
    unseen_update: bool = False
    reported_via: str
    reported_by_user_id: int | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    age_days: int  # whole days since created (Nairobi dates)


class MaintenanceReportRow(MaintenanceOut):
    days_open: int  # created -> resolved_at, or -> today while open (Nairobi dates)
