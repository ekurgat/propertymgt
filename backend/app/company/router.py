import re
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, UploadFile
from pydantic import BaseModel, Field, field_serializer, field_validator

from app import clock, storage
from app.audit import write_audit
from app.auth.deps import CompanyContext, require_perm, require_role
from app.errors import DomainError
from app.models import Company

router = APIRouter(prefix="/api/company", tags=["company"])

AnyStaff = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
AdminOnly = Annotated[CompanyContext, Depends(require_role("company_admin"))]
CanSettingsCompany = Annotated[CompanyContext, Depends(require_perm("settings.company"))]

MAX_LOGO_BYTES = 1024 * 1024
# `{n}` exactly once, surrounded only by printable, CSV/PDF-safe characters.
NUMBER_FORMAT = re.compile(r"[A-Za-z0-9 _./#-]*\{n\}[A-Za-z0-9 _./#-]*")
LOGO_TYPES = {"png": "image/png", "jpg": "image/jpeg"}


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return v or None


class CompanySettingsIn(BaseModel):
    name: str
    email: str | None = None
    phone: str | None = None
    po_box: str | None = None
    address: str | None = None
    paybill: str | None = None
    token_paybill: str | None = None
    water_rate: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    billing_day: int = Field(ge=1, le=28)
    due_day: int = Field(ge=1, le=28)
    move_in_charge_mode: Literal["prorated", "full"]
    # Percent of unpaid rent charged as a late penalty; explicit null = off, omitted = unchanged.
    late_penalty_rate: Decimal | None = Field(default=None, gt=0, le=50, max_digits=5, decimal_places=2)
    # Days after the due day to wait before charging (late-recorded payments); omitted = unchanged.
    late_penalty_grace_days: int | None = Field(default=None, ge=0, le=15)
    # Omitted (None) keeps the current format. `{n}` is the only placeholder and must appear once.
    invoice_number_format: str | None = None
    account_number_format: str | None = None
    # Cash in hand and at the bank at the START of `opening_cash_date` (before that day's
    # receipts and payments), for the cashflow statement; may be negative (overdrawn). Both or
    # neither (422 opening_cash_incomplete); omitted keeps the current pair, explicit nulls clear it.
    opening_cash_balance: Decimal | None = Field(
        default=None, max_digits=14, decimal_places=2,
        description="Cash at the start of opening_cash_date; negative when overdrawn.")
    opening_cash_date: date | None = Field(
        default=None, description="The day the opening balance is at the start of.")

    # Printed on statutory returns; omitted keeps the stored value, empty text clears it.
    kra_pin: str | None = None
    nssf_employer_number: str | None = None
    sha_employer_code: str | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name required")
        return v

    @field_validator("email", "phone", "po_box", "address", "paybill", "token_paybill",
                     "nssf_employer_number", "sha_employer_code")
    @classmethod
    def _opt(cls, v: str | None) -> str | None:
        return _clean(v)

    @field_validator("invoice_number_format", "account_number_format")
    @classmethod
    def _fmt(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if len(v) > 40 or not NUMBER_FORMAT.fullmatch(v):
            raise ValueError("format must contain {n} once, with letters, digits, space or _./#-")
        return v


KRA_PIN = re.compile(r"[A-Z][0-9]{9}[A-Z]")
FORMAT_FIELDS = {"invoice_number_format", "account_number_format"}
KEPT_WHEN_OMITTED = {"kra_pin", "nssf_employer_number", "sha_employer_code"}
OPENING_FIELDS = ("opening_cash_balance", "opening_cash_date")


class CompanyOut(CompanySettingsIn):
    id: int
    status: str
    invoice_number_format: str
    account_number_format: str
    late_penalty_since: date | None = None
    late_penalty_grace_days: int

    @field_serializer("late_penalty_rate")
    def _lpr(self, v: Decimal | None) -> str | None:
        return None if v is None else f"{v:.2f}"

    @field_serializer("opening_cash_balance")
    def _ocb(self, v: Decimal | None) -> str | None:
        return None if v is None else f"{v:.2f}"

    @field_serializer("water_rate")
    def _wr(self, v: Decimal) -> str:
        return f"{v:.2f}"


def _out(c: Company) -> CompanyOut:
    return CompanyOut.model_validate(c, from_attributes=True)


def _opening_change(body: CompanySettingsIn, c: Company) -> dict[str, dict]:
    """The opening cash fields that differ from the company's, as {field: {"new": value}}.
    422 opening_cash_incomplete when only one of the pair would be set."""
    if not body.model_fields_set & set(OPENING_FIELDS):
        return {}
    new = {f: getattr(body, f) for f in OPENING_FIELDS}
    if (new["opening_cash_balance"] is None) != (new["opening_cash_date"] is None):
        raise DomainError(422, "opening_cash_incomplete")
    return {f: {"new": v} for f, v in new.items() if getattr(c, f) != v}


@router.get("", response_model=CompanyOut)
def get_company(ctx: AnyStaff) -> CompanyOut:
    return _out(ctx.db.get(Company, ctx.company_id))


@router.put("", response_model=CompanyOut)
def update_company(body: CompanySettingsIn, ctx: CanSettingsCompany) -> CompanyOut:
    c = ctx.db.get(Company, ctx.company_id)
    changed: dict[str, dict] = {}
    opening = _opening_change(body, c)
    if "kra_pin" in body.model_fields_set:
        pin = _clean(body.kra_pin)
        pin = pin.upper() if pin else None
        if pin is not None and not KRA_PIN.fullmatch(pin):
            raise DomainError(422, "invalid_kra_pin")
        body.kra_pin = pin
    for field, new in body.model_dump().items():
        if field in OPENING_FIELDS:
            continue  # audited on its own, below
        if field in KEPT_WHEN_OMITTED and field not in body.model_fields_set:
            continue
        if new is None and field in FORMAT_FIELDS | {"late_penalty_grace_days"}:
            continue
        if field == "late_penalty_rate" and field not in body.model_fields_set:
            continue  # omitted keeps the current rate; only an explicit null switches it off
        old = getattr(c, field)
        if old != new:
            changed[field] = {
                "old": str(old) if isinstance(old, Decimal) else old,
                "new": str(new) if isinstance(new, Decimal) else new,
            }
            setattr(c, field, new)
    if "late_penalty_rate" in changed:
        # Switched on: only months due from today are charged. Switched off: forget it.
        # A mere rate change keeps the original date.
        since = None if body.late_penalty_rate is None else (c.late_penalty_since or clock.today())
        if since != c.late_penalty_since:
            c.late_penalty_since = since
            changed["late_penalty_since"] = {"new": since.isoformat() if since else None}
    if opening:
        for field, v in opening.items():
            setattr(c, field, v["new"])
        ctx.db.flush()
        write_audit(
            ctx.db, company_id=c.id, actor_user_id=ctx.user.id,
            action="company.opening_cash_set", entity_type="company", entity_id=c.id,
            data={k: None if v["new"] is None else str(v["new"]) for k, v in opening.items()},
        )
    if changed:
        ctx.db.flush()
        write_audit(
            ctx.db,
            company_id=c.id,
            actor_user_id=ctx.user.id,
            action="company.settings.updated",
            entity_type="company",
            entity_id=c.id,
            data={k: v["new"] for k, v in changed.items()},
        )
    return _out(c)


def _logo_key(company_id: int, ext: str) -> str:
    return f"logos/{company_id}.{ext}"


def _sniff(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    return None


@router.post("/logo")
async def upload_logo(file: UploadFile, ctx: CanSettingsCompany) -> dict[str, str]:
    data = await file.read(MAX_LOGO_BYTES + 1)
    if len(data) > MAX_LOGO_BYTES:
        raise DomainError(422, "invalid_logo")
    ext = _sniff(data)
    if ext is None:
        raise DomainError(422, "invalid_logo")
    for other in LOGO_TYPES:
        if other != ext:
            storage.delete(_logo_key(ctx.company_id, other))
    storage.write(_logo_key(ctx.company_id, ext), data)
    c = ctx.db.get(Company, ctx.company_id)
    c.logo_path = _logo_key(ctx.company_id, ext)
    write_audit(
        ctx.db,
        company_id=c.id,
        actor_user_id=ctx.user.id,
        action="company.logo.updated",
        entity_type="company",
        entity_id=c.id,
    )
    return {"logo_path": c.logo_path}


def find_logo(company_id: int) -> tuple[str, str] | None:
    """The storage key of the company's logo and its media type, if one was uploaded."""
    for ext, mime in LOGO_TYPES.items():
        key = _logo_key(company_id, ext)
        if storage.exists(key):
            return key, mime
    return None


def logo_response(company_id: int) -> Response:
    """Serve the company's logo (staff settings and the tenant portal), or 404 not_found."""
    found = find_logo(company_id)
    data = storage.read(found[0]) if found else None
    if data is None:
        raise DomainError(404, "not_found")
    return Response(data, media_type=found[1])


@router.get("/logo")
def get_logo(ctx: AnyStaff) -> Response:
    return logo_response(ctx.company_id)
