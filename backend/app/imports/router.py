from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response
from sqlalchemy import select

from app import clock
from app.audit import write_audit
from app.auth.deps import CompanyContext, require_perm, require_role
from app.errors import DomainError
from app.imports import service
from app.imports.schemas import ImportListItem, ImportOut
from app.models import PortfolioImport, User
from app.payments import statements

router = APIRouter(prefix="/api", tags=["imports"])

AdminOnly = Annotated[CompanyContext, Depends(require_role("company_admin"))]
CanSettingsImport = Annotated[CompanyContext, Depends(require_perm("settings.import"))]


def _audit(ctx: CompanyContext, action: str, eid: int, data: dict) -> None:
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id, action=action,
                entity_type="import", entity_id=eid, data=data)


def _get(ctx: CompanyContext, import_id: int) -> PortfolioImport:
    imp = ctx.db.get(PortfolioImport, import_id)  # RLS hides other companies' imports
    if imp is None:
        raise DomainError(404, "not_found")
    return imp


def _uploader(ctx: CompanyContext, imp: PortfolioImport) -> str | None:
    if imp.uploaded_by is None:
        return None
    return ctx.db.scalar(select(User.full_name).where(User.id == imp.uploaded_by))


def _blocked(ctx: CompanyContext, imp: PortfolioImport) -> str | None:
    if imp.status == "committed" and service.has_activity(ctx.db, imp):
        return "import_has_activity"
    return None


def _out(ctx: CompanyContext, imp: PortfolioImport, rows: list[dict] | None = None) -> ImportOut:
    rows = imp.rows if rows is None else rows
    return ImportOut.build(imp, rows, uploaded_by_name=_uploader(ctx, imp),
                           summary=service.summary(rows), rollback_blocked=_blocked(ctx, imp))


@router.get("/imports/template.csv")
def template(ctx: CanSettingsImport) -> Response:
    """The import template (header row; one row per tenancy)."""
    return Response(service.template_csv(), media_type="text/csv",
                    headers={"Content-Disposition":
                             'attachment; filename="tenms-import-template.csv"'})


@router.get("/imports", response_model=list[ImportListItem])
def list_imports(ctx: CanSettingsImport) -> list[ImportListItem]:
    imps = ctx.db.scalars(select(PortfolioImport)
                          .order_by(PortfolioImport.created_at.desc(), PortfolioImport.id.desc()))
    return [ImportListItem.model_validate(_out(ctx, i).model_dump(exclude={"rows"}))
            for i in imps]


@router.post("/imports", response_model=ImportOut, status_code=201)
def upload_import(ctx: CanSettingsImport, file: Annotated[UploadFile, File()]) -> ImportOut:
    """Portfolio spreadsheet (CSV or XLSX, ≤ 5 MB, ≤ 20,000 rows; the template's columns) →
    stored preview with per-row errors. Nothing else is written. A Content-Length over the
    limit is refused before the body is read (`UploadLimitMiddleware`). 413 file_too_large,
    415 unsupported_file, 422 import_empty / import_columns_missing."""
    content = file.file.read(statements.MAX_BYTES + 1)
    if len(content) > statements.MAX_BYTES:
        raise DomainError(413, "file_too_large")
    filename = file.filename or "import"
    rows = service.parse(statements.read_table(filename, content))
    imp = service.preview(ctx.db, company_id=ctx.company_id, user_id=ctx.user.id,
                          filename=filename, rows=rows)
    out = _out(ctx, imp)
    _audit(ctx, "import.uploaded", imp.id, {"filename": imp.filename,
                                            **out.summary.model_dump(mode="json")})
    return out


@router.get("/imports/{portfolio_import_id}", response_model=ImportOut)
def get_import(portfolio_import_id: int, ctx: CanSettingsImport) -> ImportOut:
    """A preview is re-validated against the current data (read only), so its errors are
    those a commit would meet now."""
    imp = _get(ctx, portfolio_import_id)
    if imp.status == "preview":
        raw = [{"line": r["line"], "data": r["data"]} for r in imp.rows]
        rows, _ = service.validate(ctx.db, raw, clock.today())
        return _out(ctx, imp, rows)
    return _out(ctx, imp)


@router.post("/imports/{portfolio_import_id}/commit", response_model=ImportOut)
def commit_import(portfolio_import_id: int, ctx: CanSettingsImport) -> ImportOut:
    """All or nothing: 422 import_invalid if any row fails validation now (nothing is
    written), 409 import_not_preview."""
    _get(ctx, portfolio_import_id)
    imp = service.commit(ctx.db, portfolio_import_id, actor_user_id=ctx.user.id)
    out = _out(ctx, imp)
    _audit(ctx, "import.committed", imp.id, {
        **out.summary.model_dump(mode="json"),
        "created": {k: len(v) for k, v in (imp.created_ids or {}).items()}})
    return out


@router.post("/imports/{portfolio_import_id}/rollback", response_model=ImportOut)
def rollback_import(portfolio_import_id: int, ctx: CanSettingsImport) -> ImportOut:
    """Delete what the import created. 409 import_not_committed / import_has_activity /
    import_in_use."""
    _get(ctx, portfolio_import_id)
    imp = service.rollback(ctx.db, portfolio_import_id)
    _audit(ctx, "import.rolled_back", imp.id, {"created_ids": imp.created_ids})
    return _out(ctx, imp)
