"""PAYE (sheets B and C), SHIF and the returns summary PDF (HR stage 2, task 3)."""

import csv
import itertools
from datetime import datetime
from decimal import Decimal as D
from io import BytesIO, StringIO

import pytest
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.payroll.returns import paye, shif, summary_pdf
from app.payroll.returns.common import Built
from app.payroll.returns.figures import EmployeeMonth, MonthFigures
from tests.factories import login
from tests.hr_helpers import hr_world
from tests.test_payroll_runs import _audit, _emp, _run

PARAMS = {"year": 2026, "month": 11}
SHEET_B = (
    "PIN of Employee", "Name of Employee", "Residential Status", "Type of Employee",
    "Basic Salary", "Housing Allowance", "Transport Allowance", "Leave Pay", "Over Time Allowance",
    "Director's Fee", "Lump Sum Payment if any", "Other Allowance", "Total Cash Pay",
    "Value of Car Benefit", "Other Non Cash Benefits", "Total Non Cash Pay", "Global Income",
    "Type of Housing", "Rent of House/Market Value", "Computed Rent of House",
    "Rent Recovered from Employee", "Net Value of Housing", "Total Gross Pay", "30% of Cash Pay",
    "Actual Contribution", "Permissible Limit", "Mortgage Interest", "Affordable Housing Levy",
    "Social Health Insurance Fund", "Post Retirement Medical Fund",
    "Deposit on Home Ownership Saving Plan", "Amount of Benefit", "Taxable Pay", "Tax Payable",
    "Monthly Personal Relief", "Amount of Insurance Relief", "PAYE Tax", "Self Assessed PAYE Tax")
BLANK = {"Total Cash Pay", "Value of Car Benefit", "Total Non Cash Pay", "Global Income",
         "Rent of House/Market Value", "Computed Rent of House", "Rent Recovered from Employee",
         "Net Value of Housing", "Total Gross Pay", "30% of Cash Pay", "Permissible Limit",
         "Amount of Benefit", "Taxable Pay", "Tax Payable", "PAYE Tax"}
_seq = itertools.count(1)


@pytest.fixture
def world(owner_engine):
    return hr_world(owner_engine)


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


def _full(admin, name="Jane Wanjiru", amount="200000", **kw):
    n = next(_seq)
    kw = {"id_number": f"2234{n:04d}", "kra_pin": f"A22345{n:04d}B", "nssf_number": f"22345{n:04d}",
          "sha_number": f"SHA{n:04d}", **kw}
    return _emp(admin, amount=amount, full_name=name, **kw)


def _approve(admin):
    run = _run(admin).json()
    r = admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert r.status_code == 200, r.text


def _csv(admin, key):
    r = admin.get(f"/api/payroll/returns/{key}/file", params=PARAMS)
    return r, list(csv.reader(StringIO(r.content.decode("utf-8"), newline="")))


def _overview(admin):
    return admin.get("/api/payroll/returns", params=PARAMS).json()


def _row(admin, key="paye"):
    r, rows = _csv(admin, key)
    assert r.status_code == 200, r.text
    return rows


def test_paye_sheet_b_has_38_columns_in_order():
    assert paye.PAYE.COLUMNS == SHEET_B
    assert len(SHEET_B) == 38
    assert paye.PAYE_DISABLED.COLUMNS == SHEET_B[:4] + ("Exemption Certificate No",) + SHEET_B[4:]


def test_paye_first_six_values(admin):
    _full(admin, name="Jane Wanjiru", secondary_employment=False)
    _approve(admin)
    row = _row(admin)[0]
    assert len(row) == 38
    assert row[1:4] == ["Jane Wanjiru", "Resident", "Primary Employee"]
    assert row[0].startswith("A22345") and row[4] == "200000.00"
    assert row[5] == "0.00"


def test_paye_blank_columns_are_empty_fields(admin):
    _full(admin)
    _approve(admin)
    row = _row(admin)[0]
    for heading, value in zip(SHEET_B, row):
        if heading in BLANK:
            assert value == "", heading
    assert row[SHEET_B.index("Type of Housing")] == "Benefit not given"
    assert row[SHEET_B.index("Other Allowance")] == "0.00"
    assert D(row[SHEET_B.index("Self Assessed PAYE Tax")]) > 0
    assert D(row[SHEET_B.index("Monthly Personal Relief")]) > 0


def test_expired_certificate_goes_to_sheet_b(admin):
    _full(admin, name="Expired Cert", disability_exempt=True,
          disability_cert_number="NCPWD/1", disability_cert_expiry="2026-10-31")
    _approve(admin)
    assert len(_row(admin, "paye")) == 1
    r, _ = _csv(admin, "paye_disabled")
    assert r.status_code == 404


def test_disabled_employee_on_sheet_c_with_certificate_number(admin):
    _full(admin, name="Valid Cert", disability_exempt=True,
          disability_cert_number="NCPWD/2", disability_cert_expiry="2027-12-31")
    _full(admin, name="Plain Person")
    _approve(admin)
    c = _row(admin, "paye_disabled")
    assert len(c) == 1 and len(c[0]) == 39
    assert c[0][1] == "Valid Cert" and c[0][4] == "NCPWD/2"
    b = _row(admin, "paye")
    assert [r[1] for r in b] == ["Plain Person"]


def test_disabled_without_certificate_number_is_kept_with_warning(admin):
    _full(admin, name="No Cert", disability_exempt=True)
    _approve(admin)
    assert len(_row(admin, "paye_disabled")) == 1
    codes = [(w["return"], w["code"]) for w in _overview(admin)["warnings"]]
    assert ("paye_disabled", "disability_cert_missing") in codes


def test_zero_paye_employee_still_has_a_row(admin):
    _full(admin, name="Low Earner", amount="20000")
    _approve(admin)
    row = _row(admin)[0]
    assert row[SHEET_B.index("Self Assessed PAYE Tax")] == "0.00"
    assert _overview(admin)["warnings"] == []


def test_paye_no_pin_left_out_with_paye_amount(admin):
    _full(admin, name="No Pin", kra_pin=None)
    _full(admin, name="Has Pin")
    _approve(admin)
    ov = _overview(admin)
    assert [r[1] for r in _row(admin)] == ["Has Pin"]
    w = next(w for w in ov["warnings"] if w["code"] == "kra_pin_missing" and w["return"] == "paye")
    assert w["name"] == "No Pin" and D(w["amount"]) > 0
    paye_ret = next(x for x in ov["returns"] if x["key"] == "paye")
    assert paye_ret["employees"] == 2 and paye_ret["rows_in_file"] == 1
    assert D(paye_ret["amount_due"]) == 2 * D(w["amount"])


def test_secondary_employee_type(admin):
    _full(admin, secondary_employment=True)
    _approve(admin)
    assert _row(admin)[0][3] == "Secondary Employee"


def test_shif_header_and_missing_id_left_out(admin):
    _full(admin, name="Jane Wanjiru Kamau", phone="0712345678")
    _full(admin, name="No Id", id_number=None, sha_number=None)
    _full(admin, name="Nosha", sha_number=None)
    _approve(admin)
    r = admin.get("/api/payroll/returns/shif/file", params=PARAMS)
    assert r.status_code == 200 and r.headers["content-disposition"].endswith('.xlsx"')
    ws = load_workbook(BytesIO(r.content)).active
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    assert tuple(rows[0]) == shif.COLUMNS
    assert [x[1:3] for x in rows[1:]] == [["Jane", "Wanjiru Kamau"], ["Nosha", "Nosha"]]
    jane = rows[1]
    assert jane[3] == "National ID" and jane[8] == "254712345678"
    assert D(str(jane[7])) > 0 and isinstance(jane[7], (int, float))
    assert ws.cell(2, 5).number_format == "@" and ws.cell(2, 7).number_format == "@"
    ov = _overview(admin)
    codes = {(w["name"], w["code"]) for w in ov["warnings"] if w["return"] == "shif"}
    assert codes == {("No Id", "id_number_missing"), ("Nosha", "sha_number_missing")}
    missing = next(w for w in ov["warnings"] if w["code"] == "id_number_missing")
    assert D(missing["amount"]) > 0
    assert next(x for x in ov["returns"] if x["key"] == "shif")["employees"] == 3


def test_overview_marks_paye_and_shif_unconfirmed(admin):
    _full(admin)
    _approve(admin)
    returns = _overview(admin)["returns"]
    assert [x["key"] for x in returns] == ["paye", "paye_disabled", "housing_levy", "nssf", "shif"]
    assert {x["key"]: x["confirmed"] for x in returns} == {
        "paye": False, "paye_disabled": False, "housing_levy": True, "nssf": True, "shif": False}


def test_draft_supplementary_warns(admin):
    _full(admin)
    _approve(admin)
    assert _overview(admin)["warnings"] == []
    assert _run(admin, kind="supplementary").status_code == 201
    ov = _overview(admin)
    assert ov["has_draft"] is True
    assert ov["warnings"] == [{"return": "all", "employee_id": None, "employee_number": None,
                               "name": "", "code": "draft_run_not_included", "amount": None}]


def _figures(*bases):
    z = D("0.00")

    def emp(i, base):
        return EmployeeMonth(
            employee_id=i, number=f"E{i}", full_name=f"Person {i}", kra_pin=f"A00000000{i}B",
            id_number=f"1000000{i}", nssf_number=None, sha_number=f"SHA{i}", disability_exempt=False,
            secondary_employment=False, basic=base, base=base, gross=base, taxable=base,
            paye=z, nssf=z, shif=z, levy=z, employer_nssf=z, employer_levy=z, pension=z,
            personal_relief=z, insurance_relief=z)
    return MonthFigures(2026, 11, tuple(emp(i, b) for i, b in enumerate(bases, 1)),
                        datetime(2026, 12, 1), False, 1)


def test_zero_base_employee_is_left_out_of_paye_and_shif():
    fig = _figures(D("30000.00"), D("0.00"))
    for mod in (paye.PAYE, shif):
        built = mod.build(fig)
        assert built.employees == 1 and len(built.rows) == 1 and built.warnings == [], mod.KEY


def test_builds_without_employee_records_treat_cert_and_phone_as_missing():
    fig = _figures(D("30000.00"))
    assert shif.build(fig, None).rows[0][8] == ""
    assert shif.build(fig, {}).rows[0][8] == ""


def test_summary_pdf_downloads_and_totals_match_overview(admin, owner_engine):
    from app.payroll.returns import service
    _full(admin, name="Jane Wanjiru")
    _full(admin, name="Pat Otieno", kra_pin=None)
    _approve(admin)
    assert _audit(owner_engine, "payroll.return.downloaded") == 0
    r = admin.get("/api/payroll/returns/summary", params=PARAMS)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    assert r.headers["content-type"] == "application/pdf"
    assert _audit(owner_engine, "payroll.return.downloaded") == 1
    ov = _overview(admin)
    assert admin.get("/api/payroll/returns/summary", params={"year": 2026, "month": 3}).status_code == 404

    with Session(owner_engine) as db:  # one company has runs, so RLS is not needed here
        fig = service._figures(db, 2026, 11)
        built = service._build_all(db, fig)
    rows = summary_pdf.summary_rows(fig, built)
    assert [r["label"] for r in rows] == ["PAYE", "Housing Levy", "NSSF", "SHIF"]
    assert sum(r["amount_due"] for r in rows) == sum(D(x["amount_due"]) for x in ov["returns"])
    assert rows[0]["employees"] == 2 and rows[3]["employer_share"] is None
    assert isinstance(built["paye"], Built)


def test_summary_has_a_sentence_for_every_warning_code():
    import re
    from pathlib import Path

    from app.payroll.returns import summary_pdf

    src = "".join(p.read_text(encoding="utf-8")
                  for p in Path(summary_pdf.__file__).parent.glob("*.py"))
    codes = set(re.findall(r'"([a-z_]+_(?:missing|blank|length|included))"', src))
    assert {"id_number_blank", "kra_pin_blank"} <= codes
    codes.discard("company_numbers_missing")  # an overview field, not a warning code
    assert codes <= set(summary_pdf.WARNING_TEXT)
