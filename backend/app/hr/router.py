"""Salary scale, employee register, pay history and recurring items."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Response, UploadFile
from sqlalchemy import select

from app import clock
from app.auth.deps import CompanyContext
from app.errors import DomainError
from app.hr import imports as hr_imports
from app.hr import service
from app.hr.deps import can, require_hr
from app.hr.schemas import (
    EmployeeIn,
    EmployeeOut,
    EmployeePatch,
    ExitIn,
    GradeIn,
    GradeOut,
    GradePatch,
    ItemIn,
    ItemOut,
    ItemPatch,
    PayIn,
    PayOut,
)
from app.models import Employee, PayGrade
from app.payments import statements

router = APIRouter(prefix="/api/hr", tags=["hr"])

HrView = Annotated[CompanyContext, Depends(require_hr("hr.view"))]
HrManage = Annotated[CompanyContext, Depends(require_hr("hr.manage"))]
PayView = Annotated[CompanyContext, Depends(require_hr("payroll.view"))]
PayRun = Annotated[CompanyContext, Depends(require_hr("payroll.run"))]


# --- grades ---

def _grade(ctx: CompanyContext, g: PayGrade) -> GradeOut:
    out = GradeOut.model_validate(g)
    if not can(ctx, "payroll.view"):  # salary-scale figures need payroll.view
        out.min_basic = out.max_basic = out.steps = None
    return out


@router.get("/grades", response_model=list[GradeOut])
def list_grades(ctx: HrView):
    rows = ctx.db.scalars(select(PayGrade).order_by(PayGrade.sort_order, PayGrade.id)).all()
    return [_grade(ctx, g) for g in rows]


@router.post("/grades", response_model=GradeOut, status_code=201)
def create_grade(body: GradeIn, ctx: HrManage):
    return _grade(ctx, service.create_grade(ctx, body.model_dump()))


@router.patch("/grades/{grade_id}", response_model=GradeOut)
def update_grade(grade_id: int, body: GradePatch, ctx: HrManage):
    return _grade(ctx, service.update_grade(ctx, grade_id, body.model_dump(exclude_unset=True)))


@router.delete("/grades/{grade_id}", status_code=204)
def delete_grade(grade_id: int, ctx: HrManage):
    service.delete_grade(ctx, grade_id)
    return Response(status_code=204)


# --- employees ---

def _out(ctx: CompanyContext, e: Employee, pay) -> EmployeeOut:
    out = EmployeeOut.model_validate(e)
    out.mpesa_destination = service.mpesa_destination(e)
    if can(ctx, "payroll.view") and pay is not None:
        out.basic, out.pay_basis = f"{pay.amount:.2f}", pay.pay_basis
    return out


@router.get("/employees", response_model=list[EmployeeOut])
def list_employees(ctx: HrView, status: Literal["active", "exited"] | None = None,
                   property_id: int | None = None):
    q = select(Employee).order_by(Employee.id)
    if status is not None:
        q = q.where(Employee.status == status)
    if property_id is not None:
        q = q.where(Employee.property_id == property_id)
    rows = ctx.db.scalars(q).all()
    pays = service.latest_pay_by_employee(ctx.db, clock.today()) if can(ctx, "payroll.view") else {}
    return [_out(ctx, e, pays.get(e.id)) for e in rows]


def _one(ctx: CompanyContext, e: Employee) -> EmployeeOut:
    pay = None
    if can(ctx, "payroll.view"):
        today = clock.today()
        pay = service.current_pay(ctx.db, e.id, today.year, today.month)
    return _out(ctx, e, pay)


@router.post("/employees", response_model=EmployeeOut, status_code=201)
def create_employee(body: EmployeeIn, ctx: HrManage):
    data = body.model_dump()
    pay = data.pop("starting_pay")
    if pay is not None and not can(ctx, "payroll.run"):  # setting pay needs payroll.run
        raise DomainError(403, "forbidden")
    e = service.create_employee(ctx, data)
    if pay is not None:
        service.add_pay(ctx, e.id, {"effective_from": e.start_date.replace(day=1), **pay})
    return _one(ctx, e)


@router.get("/employees/{employee_id}", response_model=EmployeeOut)
def get_employee(employee_id: int, ctx: HrView):
    return _one(ctx, service.get_employee(ctx.db, employee_id))


@router.patch("/employees/{employee_id}", response_model=EmployeeOut)
def update_employee(employee_id: int, body: EmployeePatch, ctx: HrManage):
    return _one(ctx, service.update_employee(ctx, employee_id, body.model_dump(exclude_unset=True)))


@router.post("/employees/{employee_id}/exit", response_model=EmployeeOut)
def exit_employee(employee_id: int, body: ExitIn, ctx: HrManage):
    return _one(ctx, service.exit_employee(ctx, employee_id, body.end_date, body.reason))


# --- pay history ---

@router.get("/employees/{employee_id}/pay", response_model=list[PayOut])
def list_pay(employee_id: int, ctx: PayView):
    return service.pay_rows(ctx.db, employee_id)


@router.post("/employees/{employee_id}/pay", response_model=PayOut, status_code=201)
def add_pay(employee_id: int, body: PayIn, ctx: PayRun):
    return service.add_pay(ctx, employee_id, body.model_dump())


# --- recurring items ---

@router.get("/employees/{employee_id}/items", response_model=list[ItemOut])
def list_items(employee_id: int, ctx: PayView):
    return service.list_items(ctx.db, employee_id)


@router.post("/employees/{employee_id}/items", response_model=ItemOut, status_code=201)
def create_item(employee_id: int, body: ItemIn, ctx: PayRun):
    return service.create_item(ctx, employee_id, body.model_dump())


@router.patch("/items/{item_id}", response_model=ItemOut)
def update_item(item_id: int, body: ItemPatch, ctx: PayRun):
    return service.update_item(ctx, item_id, body.model_dump(exclude_unset=True))


@router.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: int, ctx: PayRun):
    service.delete_item(ctx, item_id)
    return Response(status_code=204)


# --- employee import (needs both hr.manage and payroll.run) ---

def _import_ctx(ctx: HrManage) -> CompanyContext:
    if not can(ctx, "payroll.run"):
        raise DomainError(403, "forbidden")
    return ctx


ImportCtx = Annotated[CompanyContext, Depends(_import_ctx)]


@router.get("/import/template")
def import_template(ctx: ImportCtx):
    return Response(hr_imports.template_csv(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="tenms-employee-import.csv"'})


@router.post("/import/preview", response_model=hr_imports.ImportOut, status_code=201)
def import_preview(ctx: ImportCtx, file: Annotated[UploadFile, File()]):
    """Employee spreadsheet (CSV or XLSX, the template's columns) -> stored preview with
    per-row errors. Nothing else is written."""
    content = file.file.read(statements.MAX_BYTES + 1)
    if len(content) > statements.MAX_BYTES:
        raise DomainError(413, "file_too_large")
    filename = file.filename or "import"
    return hr_imports.preview(ctx, filename, statements.read_table(filename, content))


@router.post("/import/{employee_import_id}/commit", response_model=hr_imports.ImportOut)
def import_commit(employee_import_id: int, ctx: ImportCtx,
                  body: hr_imports.ImportCommitIn | None = None):
    return hr_imports.commit(ctx, employee_import_id,
                             body.first_payroll_month if body else None)
