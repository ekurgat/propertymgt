"""M-Pesa Daraja C2B (spec §8.3): admin settings and the public Safaricom callbacks.

Admin (`/api/company/mpesa`): shortcode, environment and consumer key/secret (stored
encrypted, never returned, only whether they are set), the callback URLs, URL registration
and the recent callbacks.

Public (`/api/daraja/{token}/validation|confirmation`, CSRF-exempt): the token in the URL is
the only credential. Safaricom refuses callback URLs containing "mpesa"/"M-Pesa",
"safaricom", "exe", "cmd", "sql" or "query", hence the `daraja` path and a hex token.
"""

import json
import secrets
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, field_validator
from sqlalchemy import func, select

from app import crypto
from app.audit import write_audit
from app.auth.deps import CompanyContext, require_perm, require_role
from app.config import get_settings
from app.db import AppSession, set_context
from app.emailer import EmailSender, get_after_commit_sender
from app.errors import DomainError
from app.models import DarajaCallback, DarajaConfig, Payment
from app.mpesa import daraja, service

router = APIRouter(prefix="/api/company/mpesa", tags=["mpesa"])
public_router = APIRouter(prefix="/api/daraja", tags=["mpesa"])

AdminOnly = Annotated[CompanyContext, Depends(require_role("company_admin"))]
CanSettingsMpesa = Annotated[CompanyContext, Depends(require_perm("settings.mpesa"))]
Sender = Annotated[EmailSender, Depends(get_after_commit_sender)]

MAX_CALLBACK_BYTES = 64 * 1024
ACCEPTED = {"ResultCode": 0, "ResultDesc": "Accepted"}


def callback_urls(token: str) -> tuple[str, str]:
    """(confirmation, validation) URLs for a callback token."""
    base = f"{get_settings().public_base_url.rstrip('/')}/api/daraja/{token}"
    return f"{base}/confirmation", f"{base}/validation"


# ---------------------------------------------------------------- admin settings

class MpesaConfigIn(BaseModel):
    shortcode: str
    environment: Literal["sandbox", "production"]
    # Write-only. Omitted or blank keeps the stored value; required on the first save.
    consumer_key: str | None = None
    consumer_secret: str | None = None

    @field_validator("shortcode")
    @classmethod
    def _shortcode(cls, v: str) -> str:
        v = v.strip()
        if not (v.isascii() and v.isdigit() and 5 <= len(v) <= 10):
            raise ValueError("shortcode must be 5 to 10 digits")
        return v

    @field_validator("consumer_key", "consumer_secret")
    @classmethod
    def _secret(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        if len(v) > 200:
            raise ValueError("too long")
        return v or None


class MpesaConfigOut(BaseModel):
    configured: bool
    shortcode: str | None = None
    environment: Literal["sandbox", "production"] = "sandbox"
    consumer_key_set: bool = False
    consumer_secret_set: bool = False
    confirmation_url: str | None = None
    validation_url: str | None = None
    registered_at: datetime | None = None


class RegisterOut(MpesaConfigOut):
    message: str


class CallbackRow(BaseModel):
    id: int
    received_at: datetime
    processed_at: datetime | None
    trans_id: str | None
    amount: str | None
    account: str | None
    payer_phone: str | None
    # recorded (payment created) | duplicate | failed | pending (logged, not processed yet)
    status: Literal["recorded", "duplicate", "failed", "pending"]
    error: str | None
    payment_id: int | None
    payment_status: str | None


def new_token() -> str:
    """256-bit hex callback token: hex never spells a word Safaricom bans in callback URLs."""
    return secrets.token_hex(32)


def _snapshot(cfg: DarajaConfig) -> tuple:
    """What a registration depends on (to detect a change while Daraja is called)."""
    return (cfg.callback_token, cfg.shortcode, cfg.environment, cfg.consumer_key_enc,
            cfg.consumer_secret_enc)


def _config(ctx: CompanyContext, lock: bool = False) -> DarajaConfig | None:
    stmt = select(DarajaConfig)
    return ctx.db.scalar(stmt.with_for_update() if lock else stmt)


def _out(cfg: DarajaConfig | None) -> MpesaConfigOut:
    if cfg is None:
        return MpesaConfigOut(configured=False)
    confirmation, validation = callback_urls(cfg.callback_token)
    return MpesaConfigOut(
        configured=True, shortcode=cfg.shortcode, environment=cfg.environment,
        consumer_key_set=bool(cfg.consumer_key_enc),
        consumer_secret_set=bool(cfg.consumer_secret_enc),
        confirmation_url=confirmation, validation_url=validation,
        registered_at=cfg.registered_at)


@router.get("", response_model=MpesaConfigOut)
def get_mpesa(ctx: CanSettingsMpesa) -> MpesaConfigOut:
    return _out(_config(ctx))


@router.put("", response_model=MpesaConfigOut)
def put_mpesa(body: MpesaConfigIn, ctx: CanSettingsMpesa) -> MpesaConfigOut:
    """Save the settings. A new shortcode or environment clears `registered_at` (the URLs
    must be registered again). 422 mpesa_credentials_required on a first save without both
    the consumer key and secret."""
    cfg = _config(ctx, lock=True)  # serialise concurrent saves (shortcode/registered_at)
    if cfg is None:
        if not (body.consumer_key and body.consumer_secret):
            raise DomainError(422, "mpesa_credentials_required")
        cfg = DarajaConfig(company_id=ctx.company_id, callback_token=new_token(),
                           consumer_key_enc="", consumer_secret_enc="")
        ctx.db.add(cfg)
    if (cfg.shortcode, cfg.environment) != (body.shortcode, body.environment):
        cfg.registered_at = None
    cfg.shortcode, cfg.environment = body.shortcode, body.environment
    if body.consumer_key:
        cfg.consumer_key_enc = crypto.encrypt(body.consumer_key)
    if body.consumer_secret:
        cfg.consumer_secret_enc = crypto.encrypt(body.consumer_secret)
    ctx.db.flush()
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="mpesa.settings.updated", entity_type="daraja_config", entity_id=cfg.id,
                data={"shortcode": cfg.shortcode, "environment": cfg.environment,
                      "consumer_key_changed": bool(body.consumer_key),
                      "consumer_secret_changed": bool(body.consumer_secret)})
    return _out(cfg)


@router.post("/register", response_model=RegisterOut)
def register_mpesa(ctx: CanSettingsMpesa) -> RegisterOut:
    """Register the confirmation/validation URLs for the shortcode with Daraja.
    409 mpesa_not_configured; 502 mpesa_unreachable / mpesa_auth_failed /
    mpesa_register_failed (with Daraja's `message`); 409 mpesa_public_url_invalid
    (PUBLIC_BASE_URL not public https, outside dev/test), mpesa_credentials_unreadable (stored
    with another TENMS_SECRET_KEY: save the key and secret again), mpesa_config_changed (the
    settings changed while Daraja was being called).

    No DB transaction is held across the Daraja calls: the settings are read, the transaction
    ends, Daraja is called, then `registered_at` is set in a new transaction if the settings
    are still the ones registered."""
    if not crypto.public_url_ok(get_settings()):
        raise DomainError(409, "mpesa_public_url_invalid")
    cfg = _config(ctx)
    if cfg is None:
        raise DomainError(409, "mpesa_not_configured")
    try:
        key, secret = crypto.decrypt(cfg.consumer_key_enc), crypto.decrypt(cfg.consumer_secret_enc)
    except crypto.InvalidToken as e:
        raise DomainError(409, "mpesa_credentials_unreadable") from e
    snapshot = _snapshot(cfg)
    confirmation, validation = callback_urls(cfg.callback_token)
    ctx.db.commit()  # read-only so far; ends the transaction (and its RLS context)

    message = daraja.register_urls(
        environment=snapshot[2], consumer_key=key, consumer_secret=secret,
        shortcode=snapshot[1], confirmation_url=confirmation, validation_url=validation)

    set_context(ctx.db, company_id=ctx.company_id, user_id=ctx.user.id)
    cfg = ctx.db.scalar(select(DarajaConfig).with_for_update()
                        .execution_options(populate_existing=True))
    if cfg is None or _snapshot(cfg) != snapshot:
        raise DomainError(409, "mpesa_config_changed")
    cfg.registered_at = func.now()
    ctx.db.flush()
    ctx.db.refresh(cfg)
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="mpesa.urls.registered", entity_type="daraja_config", entity_id=cfg.id,
                data={"shortcode": cfg.shortcode, "environment": cfg.environment})
    return RegisterOut(**_out(cfg).model_dump(), message=message)


@router.post("/rotate-token", response_model=MpesaConfigOut)
def rotate_token(ctx: CanSettingsMpesa) -> MpesaConfigOut:
    """Issue a new callback token: the old URLs stop working at once (404) and
    `registered_at` is cleared, so the new URLs must be registered. 409 mpesa_not_configured.
    The audit row never holds a token."""
    cfg = ctx.db.scalar(select(DarajaConfig).with_for_update())
    if cfg is None:
        raise DomainError(409, "mpesa_not_configured")
    cfg.callback_token, cfg.registered_at = new_token(), None
    ctx.db.flush()
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id,
                action="mpesa.token.rotated", entity_type="daraja_config", entity_id=cfg.id,
                data={"shortcode": cfg.shortcode, "environment": cfg.environment})
    return _out(cfg)


@router.get("/callbacks", response_model=list[CallbackRow])
def list_callbacks(ctx: CanSettingsMpesa) -> list[CallbackRow]:
    """The 50 most recent callbacks, newest first."""
    rows = ctx.db.execute(
        select(DarajaCallback, Payment.status)
        .outerjoin(Payment, Payment.id == DarajaCallback.payment_id)
        .order_by(DarajaCallback.received_at.desc(), DarajaCallback.id.desc()).limit(50))
    out = []
    for cb, payment_status in rows:
        raw = cb.raw if isinstance(cb.raw, dict) else {}
        status = ("recorded" if cb.payment_id else
                  "duplicate" if cb.error == "duplicate_reference" else
                  "failed" if cb.error else "pending")

        def field(k: str, raw: dict = raw) -> str | None:
            v = raw.get(k)
            return None if v is None else str(v)[:100]

        out.append(CallbackRow(
            id=cb.id, received_at=cb.received_at, processed_at=cb.processed_at,
            trans_id=field("TransID"), amount=field("TransAmount"),
            account=field("BillRefNumber"), payer_phone=field("MSISDN"), status=status,
            error=cb.error, payment_id=cb.payment_id, payment_status=payment_status))
    return out


# ---------------------------------------------------------------- public callbacks

def _resolve(token: str) -> int:
    with AppSession() as db:
        company_id = service.company_for_token(db, token)
    if company_id is None:
        raise DomainError(404, "not_found")
    return company_id


async def _payload(request: Request) -> dict[str, Any]:
    body = await request.body()
    if len(body) > MAX_CALLBACK_BYTES:
        raise DomainError(413, "payload_too_large")
    try:
        data = json.loads(body or b"{}")
    except ValueError:
        data = None
    # keep whatever arrived, even when it is not a JSON object
    return data if isinstance(data, dict) else {"_unparsed": body.decode("utf-8", "replace")}


@public_router.post("/{token}/validation")
async def validation(token: str) -> dict[str, Any]:
    """Accept every payment (TenMS matches or holds it in suspense on confirmation)."""
    await run_in_threadpool(_resolve, token)
    return ACCEPTED


@public_router.post("/{token}/confirmation")
async def confirmation(token: str, request: Request, sender: Sender) -> dict[str, Any]:
    """Log the raw confirmation, then record its payment. Acknowledged even when processing
    fails (the error stays on the logged callback). 404 not_found for an unknown token."""
    company_id = await run_in_threadpool(_resolve, token)
    raw = await _payload(request)
    await run_in_threadpool(service.handle_confirmation, company_id, raw, sender)
    return ACCEPTED
