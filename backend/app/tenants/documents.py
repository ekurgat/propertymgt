"""The tenancy agreement: an optional PDF, PNG or JPEG attached to a tenancy (staff only).

Files are stored (app.storage) as documents/<company_id>/<random>.<ext>; `tenancy_documents`
holds one row per (tenancy, kind). The new file is written before its row and removed again if the
request's transaction rolls back; a replaced or removed file is deleted only after commit.
"""

import re
import uuid
from pathlib import PurePath
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response, UploadFile
from sqlalchemy import func, select

from app import storage
from app.audit import write_audit
from app.auth.deps import CompanyContext, require_perm, require_role
from app.db import on_commit, on_rollback
from app.errors import DomainError
from app.models import Tenancy, TenancyDocument
from app.tenants.schemas import AgreementOut

router = APIRouter(prefix="/api", tags=["tenants"])

Ctx = Annotated[CompanyContext, Depends(require_role("company_admin", "company_staff"))]
CanTenantsManage = Annotated[CompanyContext, Depends(require_perm("tenants.manage"))]
CanTenantsView = Annotated[CompanyContext, Depends(require_perm("tenants.view"))]

MAX_AGREEMENT_BYTES = 10 * 1024 * 1024
AGREEMENT = "agreement"
# upload route path, for the request body limit (app.main)
AGREEMENT_PATH = re.compile(r"/api/tenancies/\d+/agreement")

# ASCII controls plus the Unicode bidi marks, embeddings and isolates (they can disguise an
# extension)
_CONTROL = re.compile("[\x00-\x1f\x7f\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_EXT_LIKE = re.compile(r"\.(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{1,5}$")
_SAME_EXT = {"pdf": {".pdf"}, "png": {".png"}, "jpg": {".jpg", ".jpeg"}}


def sniff(data: bytes) -> tuple[str, str] | None:
    """(content type, extension) from the file's magic bytes, or None if not PDF/PNG/JPEG."""
    if data.startswith(b"%PDF-"):
        return "application/pdf", "pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    return None


def clean_name(name: str | None, ext: str, default: str = "agreement") -> str:
    """The original file name, without any directory part, control or bidi characters, and
    with the extension of the detected type (a different or missing one is replaced; a
    matching .jpeg is kept)."""
    base = _CONTROL.sub("", PurePath((name or "").replace("\\", "/")).name).strip()
    suffix = PurePath(base).suffix
    if suffix.lower() in _SAME_EXT[ext]:
        return f"{base[: -len(suffix)][: 255 - len(suffix)]}{suffix}"
    stem = _EXT_LIKE.sub("", base).rstrip(". ").lstrip(".")
    return f"{(stem or default)[: 255 - len(ext) - 1]}.{ext}"


def _remove(key: str) -> None:
    storage.delete(key)


def inline(filename: str) -> str:
    """Content-Disposition showing the file inline under its own name (RFC 5987 form when
    the name is not plain ASCII)."""
    quoted = quote(filename)
    if quoted == filename:
        return f'inline; filename="{filename}"'
    return f"inline; filename*=utf-8''{quoted}"


def agreement_out(doc: TenancyDocument | None) -> AgreementOut | None:
    if doc is None:
        return None
    return AgreementOut(filename=doc.filename, content_type=doc.content_type, size=doc.size,
                        uploaded_at=doc.created_at)


def find_agreement(ctx: CompanyContext, tenancy_id: int) -> TenancyDocument | None:
    return ctx.db.scalar(select(TenancyDocument).where(
        TenancyDocument.tenancy_id == tenancy_id, TenancyDocument.kind == AGREEMENT))


def _tenancy(ctx: CompanyContext, tenancy_id: int, *, lock: bool = False) -> Tenancy:
    t = ctx.db.get(Tenancy, tenancy_id, with_for_update=lock)  # RLS hides other companies'
    if t is None:
        raise DomainError(404, "not_found")
    return t


def _audit(ctx: CompanyContext, action: str, tenancy_id: int, doc: TenancyDocument) -> None:
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id, action=action,
                entity_type="tenancy", entity_id=tenancy_id,
                data={"filename": doc.filename, "content_type": doc.content_type,
                      "size": doc.size})


@router.put("/tenancies/{tenancy_id}/agreement", response_model=AgreementOut)
def upload_agreement(tenancy_id: int, file: UploadFile, ctx: CanTenantsManage) -> AgreementOut:
    """Attach or replace the agreement. 415 unsupported_file_type, 413 file_too_large."""
    t = _tenancy(ctx, tenancy_id, lock=True)  # one upload/remove per tenancy at a time
    data = file.file.read(MAX_AGREEMENT_BYTES + 1)
    if len(data) > MAX_AGREEMENT_BYTES:
        raise DomainError(413, "file_too_large")
    sniffed = sniff(data)
    if sniffed is None:
        raise DomainError(415, "unsupported_file_type")
    content_type, ext = sniffed

    key = f"documents/{ctx.company_id}/{uuid.uuid4().hex}.{ext}"
    on_rollback(ctx.db, lambda: _remove(key))
    storage.write(key, data)

    fields = {"filename": clean_name(file.filename, ext), "content_type": content_type,
              "size": len(data), "storage_key": key, "uploaded_by": ctx.user.id}
    doc = find_agreement(ctx, t.id)
    if doc is None:
        doc = TenancyDocument(company_id=ctx.company_id, tenancy_id=t.id, kind=AGREEMENT,
                              **fields)
        ctx.db.add(doc)
        action = "tenancy.agreement_uploaded"
    else:
        old = doc.storage_key
        on_commit(ctx.db, lambda: _remove(old))
        for k, v in fields.items():
            setattr(doc, k, v)
        doc.created_at = func.now()
        action = "tenancy.agreement_replaced"
    ctx.db.flush()
    ctx.db.refresh(doc)
    _audit(ctx, action, t.id, doc)
    return agreement_out(doc)


@router.get("/tenancies/{tenancy_id}/agreement")
def download_agreement(tenancy_id: int, ctx: CanTenantsView) -> Response:
    """The agreement file, shown inline, named as uploaded. 404 no_agreement."""
    t = _tenancy(ctx, tenancy_id)
    doc = find_agreement(ctx, t.id)
    if doc is None:
        raise DomainError(404, "no_agreement")
    data = storage.read(doc.storage_key)
    if data is None:
        raise DomainError(404, "file_missing")
    return Response(data, media_type=doc.content_type,
                    headers={"Content-Disposition": inline(doc.filename),
                             "Cache-Control": "private, no-store",
                             "X-Content-Type-Options": "nosniff"})


@router.delete("/tenancies/{tenancy_id}/agreement", status_code=204)
def remove_agreement(tenancy_id: int, ctx: CanTenantsManage) -> Response:
    """Remove the agreement (the file is deleted after commit). 404 no_agreement."""
    t = _tenancy(ctx, tenancy_id, lock=True)
    doc = find_agreement(ctx, t.id)
    if doc is None:
        raise DomainError(404, "no_agreement")
    key = doc.storage_key
    _audit(ctx, "tenancy.agreement_removed", t.id, doc)
    ctx.db.delete(doc)
    ctx.db.flush()
    on_commit(ctx.db, lambda: _remove(key))
    return Response(status_code=204)
