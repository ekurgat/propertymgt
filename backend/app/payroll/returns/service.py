"""The returns overview and file building for one month."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.models import Company, Employee
from app.payroll.returns import housing_levy, nssf, paye, shif, summary_pdf
from app.payroll.returns.common import Built
from app.payroll.returns.figures import MonthFigures, month_figures
from app.reports import pdf
from app.reports.pdf import safe_name

RETURNS = {m.KEY: m for m in (paye.PAYE, paye.PAYE_DISABLED, housing_levy, nssf, shif)}  # filing order
MEDIA = {"csv": "text/csv; charset=utf-8",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
COMPANY_NUMBERS = ("kra_pin", "nssf_employer_number", "sha_employer_code")


def due_date(year: int, month: int) -> date:
    """Returns fall due on the 9th of the following month."""
    return date(year + (month == 12), month % 12 + 1, 9)


def filename(company_name: str, key: str, year: int, month: int, ext: str) -> str:
    return safe_name(f"{company_name}-{key}-{year}-{month:02d}") + f".{ext}"


def _figures(db: Session, year: int, month: int) -> MonthFigures:
    fig = month_figures(db, year, month)
    if fig is None:
        raise DomainError(404, "no_approved_payroll")
    return fig


def _build_all(db: Session, fig: MonthFigures) -> dict[str, Built]:
    """Every return of the month, built from one read of the employees' current records."""
    today = {e.id: e for e in db.scalars(
        select(Employee).where(Employee.id.in_([r.employee_id for r in fig.rows])))}
    return {key: mod.build(fig, today) for key, mod in RETURNS.items()}


def overview(db: Session, company: Company, year: int, month: int) -> dict:
    fig = _figures(db, year, month)
    returns, warnings = [], []
    for key, built in _build_all(db, fig).items():
        mod = RETURNS[key]
        returns.append({"key": key, "label": mod.LABEL, "confirmed": mod.CONFIRMED,
                        "employees": built.employees, "amount_due": str(built.amount_due),
                        "file_ext": mod.EXT, "rows_in_file": len(built.rows)})
        warnings += [{"return": w.return_key, "employee_id": w.employee_id,
                      "employee_number": w.employee_number, "name": w.name, "code": w.code,
                      "amount": None if w.amount is None else str(w.amount)} for w in built.warnings]
    if fig.has_draft:
        warnings.append({"return": "all", "employee_id": None, "employee_number": None, "name": "",
                         "code": "draft_run_not_included", "amount": None})
    return {"year": year, "month": month, "due_date": due_date(year, month).isoformat(),
            "last_approved_at": fig.last_approved_at, "has_draft": fig.has_draft,
            "returns": returns, "warnings": warnings,
            "company_numbers_missing": [f for f in COMPANY_NUMBERS if not getattr(company, f)]}


def build_file(db: Session, company: Company, key: str, year: int, month: int) -> tuple[bytes, str, str]:
    """(content, filename, media type) of one return; 404 when there is nothing to file."""
    mod = RETURNS.get(key)
    if mod is None:
        raise DomainError(404, "unknown_return")
    built = _build_all(db, _figures(db, year, month))[key]
    if not built.rows:
        raise DomainError(404, "nothing_to_file")
    return mod.render(built), filename(company.name, key, year, month, mod.EXT), MEDIA[mod.EXT]


def summary_pdf_bytes(db: Session, company: Company, year: int, month: int) -> bytes:
    fig = _figures(db, year, month)
    report = summary_pdf.build_report(company, fig, _build_all(db, fig),
                                      {k: m.LABEL for k, m in RETURNS.items()}, due_date(year, month))
    return pdf.render(report)
