import re
import secrets
from contextlib import asynccontextmanager
from fnmatch import fnmatch

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

from app import clock
from app.auth.demo import router as demo_router
from app.auth.deps import CSRF_COOKIE
from app.auth.router import router as auth_router
from app.billing.penalties_router import router as penalties_router
from app.billing.router import router as billing_router
from app.company import router as company_router_mod
from app.company.router import router as company_router
from app.config import get_settings
from app.crypto import check_startup_settings
from app.errors import DomainError
from app.expenses import service as expenses_service
from app.expenses.router import router as expenses_router
from app.exports.router import router as exports_router
from app.imports.router import router as imports_router
from app.jobs import runner as jobs_runner
from app.hr.router import router as hr_router
from app.hr.loans import router as hr_loans_router
from app.hr.self_service import router as hr_self_router
from app.maintenance.router import router as maintenance_router
from app.mpesa.router import public_router as daraja_callbacks_router
from app.mpesa.router import router as mpesa_router
from app.payments import statements
from app.payments.router import router as payments_router
from app.payroll.rates_router import platform_router as statutory_rates_router
from app.payroll.rates_router import router as payroll_rates_router
from app.payroll.router import router as payroll_router
from app.platform.billing import inbox_router
from app.platform.billing import router as platform_billing_router
from app.platform.router import router as platform_router
from app.portal.router import router as portal_router
from app.properties.router import router as properties_router
from app.readings.router import router as readings_router
from app.reports.router import router as reports_router
from app.roles.router import router as roles_router
from app.search.router import router as search_router
from app.signup.router import router as signup_router
from app.staff.router import public_router as invitations_router
from app.staff.router import router as staff_router
from app.tenants import documents as tenancy_documents
from app.tenants.router import router as tenants_router
from app.upload_limit import UploadLimitMiddleware

# outside dev/test: refuse to start without a usable secret key and public https base URL
check_startup_settings(get_settings())

@asynccontextmanager
async def lifespan(_: FastAPI):
    jobs_runner.start()
    try:
        yield
    finally:
        await jobs_runner.stop()


app = FastAPI(title="TenMS", lifespan=lifespan)

CSRF_HEADER = "X-CSRF-Token"
UPLOAD_ENVELOPE = 64 * 1024  # multipart boundaries and part headers around an uploaded file
DEFAULT_BODY_LIMIT = 1024 * 1024  # every request without a bigger upload allowance
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
# CSV/XLSX uploads (statements.MAX_BYTES)
UPLOAD_PATHS = {"/api/statements", "/api/imports", "/api/hr/import/preview"}
CSRF_EXEMPT = (
    "/api/auth/login",
    "/api/signup",
    "/api/auth/password-reset/*",
    "/api/invitations/*",
    "/api/daraja/*",  # Safaricom callbacks: the URL token is the credential
)


@app.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"detail": exc.code, **exc.extra})


@app.middleware("http")
async def csrf_middleware(request: Request, call_next):
    if request.method in UNSAFE_METHODS and not any(
        fnmatch(request.url.path, pat) for pat in CSRF_EXEMPT
    ):
        cookie = request.cookies.get(CSRF_COOKIE)
        header = request.headers.get(CSRF_HEADER)
        if not cookie or not header or not secrets.compare_digest(cookie, header):
            return JSONResponse(status_code=403, content={"detail": "csrf_failed"})
    return await call_next(request)


# added last = outermost: the size limit applies before anything reads the body
app.add_middleware(
    UploadLimitMiddleware, paths=UPLOAD_PATHS,
    limit=lambda: statements.MAX_BYTES + UPLOAD_ENVELOPE,
    path_limits={
        "/api/company/logo": lambda: company_router_mod.MAX_LOGO_BYTES + UPLOAD_ENVELOPE,
        tenancy_documents.AGREEMENT_PATH:
            lambda: tenancy_documents.MAX_AGREEMENT_BYTES + UPLOAD_ENVELOPE,
        re.compile(expenses_service.RECEIPT_PATH_PATTERN):
            lambda: expenses_service.MAX_RECEIPT_BYTES + UPLOAD_ENVELOPE,
    },
    default_limit=DEFAULT_BODY_LIMIT)

app.include_router(auth_router)
app.include_router(demo_router)
app.include_router(signup_router)
app.include_router(platform_router)
app.include_router(statutory_rates_router)
app.include_router(payroll_rates_router)
app.include_router(payroll_router)
app.include_router(company_router)
app.include_router(properties_router)
app.include_router(staff_router)
app.include_router(roles_router)
app.include_router(exports_router)
app.include_router(platform_billing_router)
app.include_router(inbox_router)
app.include_router(invitations_router)
app.include_router(tenants_router)
app.include_router(tenancy_documents.router)
app.include_router(readings_router)
app.include_router(billing_router)
app.include_router(penalties_router)
app.include_router(payments_router)
app.include_router(reports_router)
app.include_router(maintenance_router)
app.include_router(expenses_router)
app.include_router(hr_router)
app.include_router(hr_loans_router)
app.include_router(hr_self_router)
app.include_router(search_router)
app.include_router(portal_router)
app.include_router(imports_router)
app.include_router(mpesa_router)
app.include_router(daraja_callbacks_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/cron/jobs")
def cron_jobs(authorization: str | None = Header(default=None)) -> dict[str, list[str]]:
    """Run every background job once, for hosts that cannot keep the jobs loop alive (their
    scheduler calls this instead; see Settings.cron_secret). 404 while CRON_SECRET is unset,
    401 without `Authorization: Bearer <CRON_SECRET>`. Returns the jobs that ran (one whose
    lock another process holds is left out)."""
    secret = get_settings().cron_secret
    if not secret:
        raise DomainError(404, "not_found")
    if not secrets.compare_digest((authorization or "").encode(), f"Bearer {secret}".encode()):
        raise DomainError(401, "unauthorized")
    today = clock.today()
    return {"ran": [job.name for job in jobs_runner.JOBS if jobs_runner.run_job(job, today)]}
