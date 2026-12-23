"""The returns overview and file building for one month."""

from datetime import date

from sqlalchemy.orm import Session

from app.errors import DomainError
from app.models import Company
from app.payroll.returns import housing_levy, nssf
from app.payroll.returns.figures import MonthFigures, month_figures
from app.reports.pdf import safe_name

# Filing order; Task 3 inserts paye, paye_disabled before housing_levy and shif after nssf.
RETURNS = {m.KEY: m for m in (housing_levy, nssf)}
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


def overview(db: Session, company: Company, year: int, month: int) -> dict:
    fig = _figures(db, year, month)
    returns, warnings = [], []
    for key, mod in RETURNS.items():
        built = mod.build(fig)
        returns.append({"key": key, "label": mod.LABEL, "confirmed": mod.CONFIRMED,
                        "employees": built.employees, "amount_due": str(built.amount_due),
                        "file_ext": mod.EXT, "rows_in_file": len(built.rows)})
        warnings += [{"return": w.return_key, "employee_id": w.employee_id,
                      "employee_number": w.employee_number, "name": w.name, "code": w.code,
                      "amount": None if w.amount is None else str(w.amount)} for w in built.warnings]
    return {"year": year, "month": month, "due_date": due_date(year, month).isoformat(),
            "last_approved_at": fig.last_approved_at, "has_draft": fig.has_draft,
            "returns": returns, "warnings": warnings,
            "company_numbers_missing": [f for f in COMPANY_NUMBERS if not getattr(company, f)]}


def build_file(db: Session, company: Company, key: str, year: int, month: int) -> tuple[bytes, str, str]:
    """(content, filename, media type) of one return; 404 when there is nothing to file."""
    mod = RETURNS.get(key)
    if mod is None:
        raise DomainError(404, "unknown_return")
    built = mod.build(_figures(db, year, month))
    if not built.rows:
        raise DomainError(404, "nothing_to_file")
    return mod.render(built), filename(company.name, key, year, month, mod.EXT), MEDIA[mod.EXT]
