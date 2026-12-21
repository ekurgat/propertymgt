"""Employee import: bring existing staff in from a spreadsheet, with year-to-date figures and
existing loan balances, for a company that goes live part-way through a tax year.

upload -> `parse` + `validate` -> stored `preview` (`employee_imports`) -> `commit`
(all or nothing; no rollback in stage 1).

Rows are validated exactly like employees added by hand: the `EmployeeIn` schema, then
`service._normalise` (PIN / phone format, duplicates against existing employees, payment
details), then the pay checks of `service.add_pay`; each failure becomes a `{field, code}` error
on the row instead of failing the request. Commit re-validates against the current data (an
employee may have been added since the preview), then creates through `service.create_employee`
and `service.add_pay`.

Per valid row commit writes: the employee (numbered as usual); a pay row effective the first of
the later of the start month and the current month; the opening YTD row (when YTD columns are
given); a loan (principal, instalment, `opening_recovered`) and/or an advance (principal =
the outstanding amount, recovered in one instalment), both starting the first of the current
month.
"""

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.audit import write_audit
from app.errors import DomainError
from app.hr import service
from app.hr.schemas import EmployeeIn
from app.imports.service import MAX_MONEY, _cell, _date, _header, _name_key
from app.models import (
    EmployeeImport,
    EmployeeLoan,
    EmployeeOpeningYtd,
    PayGrade,
    Property,
    User,
)
from app.payments.statements import parse_amount
from app.tenants.schemas import MoneyOut

TEMPLATE_COLUMNS = (
    "Full name", "ID number", "KRA PIN", "NSSF number", "SHA number", "Phone", "Email",
    "Job title", "Department", "Property", "Employment type", "Start date", "Pay method",
    "M-Pesa number", "Bank", "Branch", "Account number", "Account name", "Pay basis", "Amount",
    "Grade", "Disabled", "Disability cert no", "Secondary employment", "YTD year", "YTD gross",
    "YTD taxable", "YTD PAYE", "YTD NSSF", "YTD SHIF", "YTD levy", "Loan principal",
    "Loan instalment", "Loan recovered", "Advance outstanding",
)  # fmt: skip
COLUMNS = tuple(_header(c) for c in TEMPLATE_COLUMNS)  # "Full name" -> "full_name"
REQUIRED_COLUMNS = ("full_name", "start_date", "pay_method", "pay_basis", "amount")
YTD_MONEY = ("ytd_gross", "ytd_taxable", "ytd_paye", "ytd_nssf", "ytd_shif", "ytd_levy")

# EmployeeIn field -> template column, for schema errors
_FIELD_COLUMN = {"bank_name": "bank", "bank_branch": "branch",
                 "bank_account_number": "account_number", "bank_account_name": "account_name",
                 "disability_exempt": "disabled", "disability_cert_number": "disability_cert_no",
                 "mpesa_number": "m_pesa_number"}
# DomainError code from service._normalise -> template column
_CODE_COLUMN = {"kra_pin_taken": "kra_pin", "id_number_taken": "id_number",
                "mpesa_number_required": "m_pesa_number", "bank_details_required": "bank",
                "invalid_kra_pin": "kra_pin", "property_not_found": "property"}
_TRUE, _FALSE = {"yes", "true", "1", "y"}, {"no", "false", "0", "n"}


def template_csv() -> str:
    buf = io.StringIO()
    csv.writer(buf).writerow(TEMPLATE_COLUMNS)
    return buf.getvalue()


# ---------------------------------------------------------------- parsing


def parse(table: list[list[Any]]) -> list[dict]:
    """Table -> rows `{"line", "data": {column: text | None}}` (every template column). The
    header is the first non-blank row; columns match by name (case, spaces, hyphens ignored);
    unknown columns are ignored; blank rows skipped. 422 import_empty / import_columns_missing."""
    header_at = next((i for i, row in enumerate(table) if any(_cell(c) for c in row)), None)
    if header_at is None:
        raise DomainError(422, "import_empty")
    cols: dict[str, int] = {}
    for j, h in enumerate(table[header_at]):
        key = _header(h)
        if key in COLUMNS and key not in cols:
            cols[key] = j
    missing = [c for c in REQUIRED_COLUMNS if c not in cols]
    if missing:
        raise DomainError(422, "import_columns_missing", columns=missing)
    rows = []
    for i, row in enumerate(table[header_at + 1:], start=header_at + 2):
        if not any(_cell(c) for c in row):
            continue
        rows.append({"line": i, "data": {
            c: (_cell(row[cols[c]]) if c in cols and cols[c] < len(row) else None)
            for c in COLUMNS}})
    if not rows:
        raise DomainError(422, "import_empty")
    return rows


# ---------------------------------------------------------------- validation


@dataclass
class Plan:
    """A valid row, normalised: what commit creates for it."""

    line: int
    employee: dict
    pay: dict
    ytd: dict | None = None
    loan: dict | None = None
    advance: dict | None = None
    errors: list = field(default_factory=list)


class _Row:
    def __init__(self, data: dict):
        self.data, self.errors = data, []

    def err(self, col: str, code: str) -> None:
        if not any(e["field"] == col for e in self.errors):  # first error per column
            self.errors.append({"field": col, "code": code})

    def text(self, col: str, *, required: bool = False) -> str | None:
        v = self.data.get(col)
        if v is None and required:
            self.err(col, "required")
        return v

    def money(self, col: str, *, required: bool = False, positive: bool = False) -> Decimal | None:
        s = self.text(col, required=required)
        if s is None:
            return None
        v = parse_amount(s)
        if v is None or v > MAX_MONEY:
            self.err(col, "invalid_amount")
            return None
        if v < 0 or (positive and v == 0):
            self.err(col, "negative_amount" if v < 0 else "amount_must_be_positive")
            return None
        return v

    def date(self, col: str, *, required: bool = False) -> date | None:
        s = self.text(col, required=required)
        if s is None:
            return None
        d = _date(s)
        if d is None:
            self.err(col, "invalid_date")
        return d

    def boolean(self, col: str) -> bool:
        s = self.text(col)
        if s is None:
            return False
        if s.casefold() in _TRUE:
            return True
        if s.casefold() not in _FALSE:
            self.err(col, "invalid_boolean")
        return False

    def choice(self, col: str, allowed: tuple[str, ...], *, default: str | None = None,
               required: bool = False) -> str | None:
        s = self.text(col, required=required)
        if s is None:
            return default
        if s.casefold() not in allowed:
            self.err(col, f"invalid_{col}")
            return None
        return s.casefold()


def _lookups(db: Session) -> dict:
    props = {_name_key(p.name): p for p in db.scalars(select(Property))}
    grades: dict[str, PayGrade] = {}
    for g in db.scalars(select(PayGrade)):
        grades.setdefault(_name_key(g.code), g)
    for g in db.scalars(select(PayGrade)):
        grades.setdefault(_name_key(g.name), g)
    return {"properties": props, "grades": grades}


def _month_first(d: date) -> date:
    return d.replace(day=1)


def _check(db: Session, raw: dict, look: dict, today: date, seen: dict) -> _Row | tuple[_Row, Plan]:
    r = _Row(raw["data"])
    full_name = r.text("full_name", required=True)
    start = r.date("start_date", required=True)
    method = r.choice("pay_method", ("mpesa", "bank", "cash"), required=True)
    basis = r.choice("pay_basis", ("gross", "net"), required=True)
    amount = r.money("amount", required=True, positive=True)
    emp_type = r.choice("employment_type", ("permanent", "contract", "casual", "intern"),
                        default="permanent")
    disabled, secondary = r.boolean("disabled"), r.boolean("secondary_employment")

    prop = None
    if (name := r.text("property")) is not None:
        prop = look["properties"].get(_name_key(name))
        if prop is None:
            r.err("property", "unknown_property")
    grade = None
    if (g := r.text("grade")) is not None:
        grade = look["grades"].get(_name_key(g))
        if grade is None:
            r.err("grade", "unknown_grade")
    if (grade is not None and basis == "gross" and amount is not None and grade.max_basic > 0
            and not grade.min_basic <= amount <= grade.max_basic):
        r.err("amount", "amount_outside_grade")

    # employee fields, validated like a hand-entered employee
    emp = {"full_name": full_name, "id_number": r.text("id_number"), "kra_pin": r.text("kra_pin"),
           "nssf_number": r.text("nssf_number"), "sha_number": r.text("sha_number"),
           "phone": r.text("phone"), "email": r.text("email"), "job_title": r.text("job_title"),
           "department": r.text("department"), "property_id": prop.id if prop else None,
           "employment_type": emp_type, "start_date": start, "disability_exempt": disabled,
           "disability_cert_number": r.text("disability_cert_no"),
           "secondary_employment": secondary, "pay_method": method,
           "mpesa_number": r.text("m_pesa_number"), "bank_name": r.text("bank"),
           "bank_branch": r.text("branch"), "bank_account_number": r.text("account_number"),
           "bank_account_name": r.text("account_name")}
    schema_in = {k: v for k, v in emp.items() if v is not None}
    for col in ("full_name", "start_date", "pay_method", "employment_type"):
        if any(e["field"] == _FIELD_COLUMN.get(col, col) for e in r.errors):
            schema_in.pop(col, None)
    for col in ("kra_pin", "phone", "mpesa_number"):  # format errors name their own column
        v = schema_in.get(col)
        try:
            if v and col == "kra_pin":
                schema_in[col] = service.normalise_pin(v)
            elif v:
                schema_in[col] = service.normalise_msisdn(v)
        except DomainError as e:
            r.err(_FIELD_COLUMN.get(col, col), e.code)
            schema_in.pop(col)
    clean = None
    if not any(e["field"] in ("full_name", "start_date", "pay_method") for e in r.errors):
        try:
            clean = EmployeeIn(**schema_in).model_dump()
        except ValidationError as e:
            for err in e.errors():
                col = str(err["loc"][0]) if err["loc"] else "full_name"
                r.err(_FIELD_COLUMN.get(col, col), "invalid")
    if clean is not None:
        for col in ("kra_pin", "id_number"):  # duplicates inside the file
            v = clean.get(col)
            if v and v in seen[col]:
                r.err(col, "duplicate_in_file")
        try:
            service._normalise(db, clean, None)
        except DomainError as e:
            r.err(_CODE_COLUMN.get(e.code, "full_name"), e.code)

    # opening year-to-date
    ytd = None
    ytd_year = None
    if (y := r.text("ytd_year")) is not None:
        try:
            ytd_year = int(y)
            if not 2000 <= ytd_year <= 2100:
                raise ValueError
        except ValueError:
            r.err("ytd_year", "invalid_year")
    ytd_vals = {c: r.money(c) for c in YTD_MONEY}
    if any(r.text(c) is not None for c in YTD_MONEY) and y is None:
        r.err("ytd_year", "required")
    if y is not None and ytd_year is not None:
        ytd = {"tax_year": ytd_year, **{c.removeprefix("ytd_"): v or Decimal("0.00")
                                         for c, v in ytd_vals.items()}}

    # loan and advance
    principal = r.money("loan_principal", positive=True)
    instalment = r.money("loan_instalment", positive=True)
    recovered = r.money("loan_recovered")
    loan = None
    if (r.text("loan_principal") is None) != (r.text("loan_instalment") is None):
        r.err("loan_instalment" if r.text("loan_principal") else "loan_principal", "required")
    elif principal is not None and instalment is not None:
        if instalment > principal:
            r.err("loan_instalment", "instalment_exceeds_principal")
        elif recovered is not None and recovered >= principal:
            r.err("loan_recovered", "opening_recovered_exceeds_principal")
        else:
            loan = {"principal": principal, "instalment": instalment,
                    "opening_recovered": recovered or Decimal("0.00")}
    elif r.text("loan_recovered") is not None and r.text("loan_principal") is None:
        r.err("loan_principal", "required")
    outstanding = r.money("advance_outstanding")
    advance = {"principal": outstanding, "instalment": outstanding} if outstanding else None

    if r.errors or clean is None:
        return r
    for col in ("kra_pin", "id_number"):
        if clean.get(col):
            seen[col].add(clean[col])
    effective = max(_month_first(start), _month_first(today))
    pay = {"effective_from": effective, "pay_basis": basis, "amount": amount,
           "grade_id": grade.id if grade else None, "step": None, "reason": "Opening import"}
    return r, Plan(line=raw["line"], employee=clean, pay=pay, ytd=ytd, loan=loan, advance=advance)


def validate(db: Session, raw_rows: list[dict], today: date) -> tuple[list[dict], list[Plan]]:
    """Rows `{line, data}` -> rows with `errors`, and the plans of the valid ones."""
    look = _lookups(db)
    seen: dict[str, set] = {"kra_pin": set(), "id_number": set()}
    out, plans = [], []
    for raw in raw_rows:
        res = _check(db, raw, look, today, seen)
        if isinstance(res, tuple):
            r, plan = res
            plans.append(plan)
        else:
            r = res
        out.append({"line": raw["line"], "data": raw["data"], "errors": r.errors})
    return out, plans


# ---------------------------------------------------------------- schemas


class RowError(BaseModel):
    field: str  # template column (snake_case)
    code: str


class ImportRow(BaseModel):
    line: int
    data: dict[str, str | None]
    errors: list[RowError]
    employee_id: int | None = None  # set by commit
    employee_number: str | None = None


class ImportSummary(BaseModel):
    rows: int
    valid: int
    invalid: int
    opening_ytd: int
    loans: int
    advances: int
    loan_balance: MoneyOut  # total outstanding over valid rows (loans and advances)


class ImportOut(BaseModel):
    id: int
    filename: str
    status: str  # preview | committed
    created_at: datetime
    committed_at: datetime | None
    uploaded_by_name: str | None
    summary: ImportSummary
    rows: list[ImportRow]


def _summary(rows: list[dict], plans: list[Plan] | None) -> ImportSummary:
    invalid = sum(1 for r in rows if r["errors"])
    plans = plans or []
    balance = Decimal("0.00")
    for p in plans:
        if p.loan:
            balance += p.loan["principal"] - p.loan["opening_recovered"]
        if p.advance:
            balance += p.advance["principal"]
    return ImportSummary(
        rows=len(rows), valid=len(rows) - invalid, invalid=invalid,
        opening_ytd=sum(1 for p in plans if p.ytd), loans=sum(1 for p in plans if p.loan),
        advances=sum(1 for p in plans if p.advance), loan_balance=balance)


def _out(db: Session, imp: EmployeeImport, rows: list[dict], plans: list[Plan] | None) -> ImportOut:
    name = db.scalar(select(User.full_name).where(User.id == imp.uploaded_by)) \
        if imp.uploaded_by else None
    return ImportOut(id=imp.id, filename=imp.filename, status=imp.status,
                     created_at=imp.created_at, committed_at=imp.committed_at,
                     uploaded_by_name=name, summary=_summary(rows, plans),
                     rows=[ImportRow.model_validate(r) for r in rows])


def _audit(ctx, action: str, imp_id: int, data: dict) -> None:
    write_audit(ctx.db, company_id=ctx.company_id, actor_user_id=ctx.user.id, action=action,
                entity_type="employee_import", entity_id=imp_id, data=data)


# ---------------------------------------------------------------- preview / commit


def preview(ctx, filename: str, table: list[list[Any]]) -> ImportOut:
    raw = parse(table)
    rows, plans = validate(ctx.db, raw, clock.today())
    imp = EmployeeImport(company_id=ctx.company_id, filename=filename, uploaded_by=ctx.user.id,
                         status="preview", rows=rows)
    ctx.db.add(imp)
    ctx.db.flush()
    ctx.db.refresh(imp)
    out = _out(ctx.db, imp, rows, plans)
    _audit(ctx, "hr.import.previewed", imp.id,
           {"filename": filename, **out.summary.model_dump(mode="json")})
    return out


def commit(ctx, import_id: int) -> ImportOut:
    """All or nothing. 404 not_found, 409 import_committed, 409 import_has_errors."""
    db = ctx.db
    imp = db.get(EmployeeImport, import_id, with_for_update=True)
    if imp is None:
        raise DomainError(404, "not_found")
    if imp.status == "committed":
        raise DomainError(409, "import_committed")
    today = clock.today()
    rows, plans = validate(db, [{"line": r["line"], "data": r["data"]} for r in imp.rows], today)
    if any(r["errors"] for r in rows):
        raise DomainError(409, "import_has_errors")
    created: dict[str, list[int]] = {"employees": [], "pay_history": [], "opening_ytd": [],
                                     "loans": []}
    by_line = {r["line"]: r for r in rows}
    start_month = _month_first(today)
    for p in plans:
        e = service.create_employee(ctx, dict(p.employee))
        pay = service.add_pay(ctx, e.id, dict(p.pay))
        created["employees"].append(e.id)
        created["pay_history"].append(pay.id)
        if p.ytd:
            y = EmployeeOpeningYtd(company_id=ctx.company_id, employee_id=e.id, **p.ytd)
            db.add(y)
            db.flush()
            created["opening_ytd"].append(y.id)
        for kind, spec in (("loan", p.loan), ("advance", p.advance)):
            if not spec:
                continue
            loan = EmployeeLoan(company_id=ctx.company_id, employee_id=e.id, kind=kind,
                                start_month=start_month, created_by=ctx.user.id,
                                notes="Opening balance (import)",
                                **{"opening_recovered": Decimal("0.00"), **spec})
            db.add(loan)
            db.flush()
            created["loans"].append(loan.id)
        by_line[p.line].update(employee_id=e.id, employee_number=e.number)
    imp.rows, imp.created_ids, imp.status = rows, created, "committed"
    imp.committed_at = func.now()
    db.flush()
    db.refresh(imp)
    out = _out(db, imp, rows, plans)
    _audit(ctx, "hr.import.committed", imp.id,
           {**out.summary.model_dump(mode="json"), "created": {k: len(v) for k, v in created.items()}})
    return out
