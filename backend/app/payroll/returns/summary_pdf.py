"""The month's returns summary as a PDF: what is due, and what needs attention first."""

from decimal import Decimal

from app.models import Company
from app.payroll.returns.common import Built
from app.payroll.returns.figures import MonthFigures
from app.reports import pdf

ZERO = Decimal("0.00")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December")
# row label -> (return keys, employee-share field, employer-share field or None)
_GROUPS = (("PAYE", ("paye", "paye_disabled"), "paye", None),
           ("Housing Levy", ("housing_levy",), "levy", "employer_levy"),
           ("NSSF", ("nssf",), "nssf", "employer_nssf"),
           ("SHIF", ("shif",), "shif", None))
WARNING_TEXT = {
    "kra_pin_missing": "No KRA PIN, left out of the file",
    "disability_cert_missing": "No exemption certificate number",
    "id_number_missing": "No ID number, left out of the file",
    "sha_number_missing": "No SHA number",
    "nssf_number_missing": "No NSSF number, left out of the file",
    "nssf_number_length": "NSSF number is not 9 or 10 characters",
    "id_number_blank": "ID number is blank in the file",
    "kra_pin_blank": "KRA PIN is blank in the file",
    "draft_run_not_included": "A draft payroll run exists; it is not included",
}


def summary_rows(fig: MonthFigures, built: dict[str, Built]) -> list[dict]:
    """One row per filing (PAYE's two sheets together) with the two shares and the amount due."""
    paying = [e for e in fig.rows if e.base > 0]
    rows = []
    for label, keys, mine, theirs in _GROUPS:
        rows.append({
            "label": label, "employees": sum(built[k].employees for k in keys),
            "employee_share": sum((getattr(e, mine) for e in paying), ZERO),
            "employer_share": sum((getattr(e, theirs) for e in paying), ZERO) if theirs else None,
            "amount_due": sum((built[k].amount_due for k in keys), ZERO)})
    return rows


def build_report(company: Company, fig: MonthFigures, built: dict[str, Built], labels: dict[str, str],
                 due) -> pdf.Report:
    rows = summary_rows(fig, built)
    numbers = (("KRA PIN", company.kra_pin), ("NSSF employer number", company.nssf_employer_number),
               ("SHA employer code", company.sha_employer_code))
    subtitle = [f"{MONTHS[fig.month - 1]} {fig.year}",
                "; ".join(f"{k}: {v or 'not set'}" for k, v in numbers),
                f"Payroll last approved on {pdf.fmt_day(fig.last_approved_at)}",
                f"Due by 9 {MONTHS[due.month - 1]} {due.year}. "
                + "If the 9th falls on a weekend or public holiday, pay earlier.",
                "Layouts not yet confirmed against an official template: KRA PAYE, SHIF."]
    cols = [pdf.Col("label", "Return", width=2), pdf.Col("employees", "Employees", "int"),
            pdf.Col("employee_share", "Employee share", "money"),
            pdf.Col("employer_share", "Employer share", "money"),
            pdf.Col("amount_due", "Amount due", "money")]
    blocks = [pdf.table_from(rows, cols, totals={"amount_due": sum((r["amount_due"] for r in rows), ZERO)})]
    issues = [[labels[w.return_key], f"{w.employee_number or ''} {w.name}".strip(),
               WARNING_TEXT.get(w.code, w.code), pdf.fmt_money(w.amount)]
              for b in built.values() for w in b.warnings]
    if fig.has_draft:
        issues.append(["All returns", "", WARNING_TEXT["draft_run_not_included"], ""])
    if issues:
        blocks.append(pdf.Table([pdf.Col("r", "Return"), pdf.Col("e", "Employee", width=2),
                                 pdf.Col("i", "Issue", width=3), pdf.Col("a", "Amount", "money")],
                                issues, title="Warnings"))
    return pdf.Report(company.name, f"Statutory returns, {MONTHS[fig.month - 1]} {fig.year}",
                      subtitle, blocks)
