"""NSSF and Housing Levy return files, the returns overview (HR stage 2, task 2)."""

import csv
import itertools
from datetime import date
from decimal import Decimal as D
from io import BytesIO, StringIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

from app.payroll.returns import nssf
from app.payroll.returns.service import due_date, filename
from tests.factories import add_membership, login, make_company, make_user
from tests.hr_helpers import as_user, hr_world
from tests.test_payroll_runs import _audit, _emp, _run


@pytest.fixture
def world(owner_engine):
    return hr_world(owner_engine)


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


def _approve(admin, year=2026, month=11):
    run = _run(admin, year=year, month=month).json()
    r = admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert r.status_code == 200, r.text


def _nssf(admin):
    return admin.get("/api/payroll/returns/nssf/file", params={"year": 2026, "month": 11})


def _levy(admin):
    return admin.get("/api/payroll/returns/housing_levy/file", params={"year": 2026, "month": 11})


def _sheet(resp):
    ws = load_workbook(BytesIO(resp.content)).active
    return [[c.value for c in r] for r in ws.iter_rows()]


def _levy_rows(resp):
    return list(csv.reader(StringIO(resp.content.decode("utf-8"), newline="")))


_seq = itertools.count(1)


def _full(admin, name="Jane Wanjiru", **kw):
    n = next(_seq)  # identifiers are unique per company
    kw = {"id_number": f"1234{n:04d}", "kra_pin": f"A12345{n:04d}B", "nssf_number": f"12345{n:04d}",
          "sha_number": f"SHA{n:04d}",
          **kw}
    return _emp(admin, full_name=name, **kw)


def test_nssf_header_is_the_official_template(admin):
    _full(admin)
    _approve(admin)
    resp = _nssf(admin)
    assert resp.status_code == 200
    assert resp.headers["content-disposition"].startswith("attachment")
    assert resp.headers["content-disposition"].endswith('.xlsx"')
    rows = _sheet(resp)
    assert tuple(c.value for c in load_workbook(BytesIO(resp.content)).active[1]) == nssf.COLUMNS
    assert len(rows) == 2


def test_nssf_cells_a_to_f_are_text_and_gross_is_number(admin):
    _full(admin, id_number="12345678")
    _approve(admin)
    ws = load_workbook(BytesIO(_nssf(admin).content)).active
    assert len(ws.parent.sheetnames) == 1
    cells = ws[2]
    for c in cells[:6]:
        assert c.number_format == "@" and c.data_type == "s", c.coordinate
    assert cells[3].value == "12345678"  # an ID number stays text
    for c in cells[6:]:
        assert c.number_format == "General" and c.data_type == "n", c.coordinate
    assert cells[6].value == 30000 and cells[7].value == 0
    assert ws.max_row == 2
    assert all(c.value is None or not str(c.value).startswith("=") for c in cells)


def test_nssf_name_split_and_special_characters(admin):
    _full(admin, name="Mary-Anne O'Kello")
    _approve(admin)
    row = _sheet(_nssf(admin))[1]
    assert (row[1], row[2]) == ("OKello", "MaryAnne")


def test_nssf_accented_letters_are_transliterated(admin):
    _full(admin, name="Zo\u00eb Mwangi")
    _approve(admin)
    row = _sheet(_nssf(admin))[1]
    assert (row[1], row[2]) == ("Mwangi", "Zoe")


def test_nssf_surname_skips_a_last_word_of_only_special_characters(admin):
    _full(admin, name="Anne Kamau ***")
    _approve(admin)
    row = _sheet(_nssf(admin))[1]
    assert (row[1], row[2]) == ("Kamau", "Anne")


def test_nssf_blank_id_and_pin_kept_with_warnings(admin):
    _full(admin, name="No Id", id_number=None)
    _full(admin, name="No Pin", kra_pin=None)
    _approve(admin)
    assert len(_sheet(_nssf(admin))) == 3  # both stay in the file
    ov = admin.get("/api/payroll/returns", params={"year": 2026, "month": 11}).json()
    got = {(w["name"], w["code"]): w for w in ov["warnings"] if w["return"] == "nssf"}
    assert set(got) == {("No Id", "id_number_blank"), ("No Pin", "kra_pin_blank")}
    assert all(w["amount"] is None for w in got.values())
    ret = next(r for r in ov["returns"] if r["key"] == "nssf")
    assert (ret["employees"], ret["rows_in_file"]) == (2, 2)


def test_housing_levy_blank_id_number_is_not_a_warning(admin):
    _full(admin, name="No Id", id_number=None)  # KRA: the Member Number column is optional
    _approve(admin)
    assert len(_levy_rows(_levy(admin))) == 1
    ov = admin.get("/api/payroll/returns", params={"year": 2026, "month": 11}).json()
    assert [w for w in ov["warnings"] if w["return"] == "housing_levy"] == []


def test_csv_text_has_no_commas(admin):
    _full(admin, name="Wanjiru, Jane")
    _approve(admin)
    raw = _levy(admin).content.decode("utf-8")
    assert raw.count(",") == 4 and '"' not in raw  # KRA's macro splits on every comma
    assert _levy_rows(_levy(admin))[0][1] == "Wanjiru  Jane"


def test_nssf_one_word_name_fills_both(admin):
    _full(admin, name="Madonna")
    _approve(admin)
    row = _sheet(_nssf(admin))[1]
    assert (row[1], row[2]) == ("Madonna", "Madonna")


def test_nssf_missing_number_left_out_but_counted(admin):
    _full(admin, name="Has Number")
    _full(admin, name="No Number", nssf_number=None)
    _approve(admin)
    assert len(_sheet(_nssf(admin))) == 2
    ov = admin.get("/api/payroll/returns", params={"year": 2026, "month": 11}).json()
    ret = next(r for r in ov["returns"] if r["key"] == "nssf")
    assert (ret["employees"], ret["rows_in_file"]) == (2, 1)
    w = next(w for w in ov["warnings"] if w["return"] == "nssf" and w["code"] == "nssf_number_missing")
    assert w["name"] == "No Number" and D(w["amount"]) > 0
    # the amount due still includes the left-out employee
    per = D(ret["amount_due"]) / 2
    assert D(w["amount"]) == per


def test_nssf_number_length_is_kept_with_warning(admin):
    _full(admin, name="Short Number", nssf_number="123")
    _approve(admin)
    assert len(_sheet(_nssf(admin))) == 2
    ov = admin.get("/api/payroll/returns", params={"year": 2026, "month": 11}).json()
    assert any(w["code"] == "nssf_number_length" and w["return"] == "nssf" for w in ov["warnings"])


def test_housing_levy_csv_has_no_header_and_five_columns(admin):
    _full(admin)
    _approve(admin)
    resp = _levy(admin)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert resp.headers["content-disposition"].endswith('.csv"')
    assert not resp.content.startswith(b"\xef\xbb\xbf")
    assert resp.content.endswith(b"\r\n")
    rows = _levy_rows(resp)
    assert len(rows) == 1 and len(rows[0]) == 5
    assert rows[0][1] == "Jane Wanjiru" and rows[0][3:] == ["30000.00", "30000.00"]


def test_housing_levy_no_pin_left_out_with_amount(admin):
    _full(admin, name="Has Pin")
    _full(admin, name="No Pin", kra_pin=None)
    _approve(admin)
    assert len(_levy_rows(_levy(admin))) == 1
    ov = admin.get("/api/payroll/returns", params={"year": 2026, "month": 11}).json()
    ret = next(r for r in ov["returns"] if r["key"] == "housing_levy")
    assert (ret["employees"], ret["rows_in_file"]) == (2, 1)
    w = next(w for w in ov["warnings"] if w["return"] == "housing_levy")
    assert w["code"] == "kra_pin_missing" and w["name"] == "No Pin"
    assert D(w["amount"]) * 2 == D(ret["amount_due"])


def test_formula_looking_name_is_neutralised(admin):
    _full(admin, name="=SUM(A1)")
    _approve(admin)
    row = _sheet(_nssf(admin))[1]
    assert row[1] == "SUMA1" and row[2] == "SUMA1"  # special characters are stripped
    assert _levy_rows(_levy(admin))[0][1] == "'=SUM(A1)"


def test_overview_shape_and_due_date(admin):
    _full(admin)
    _approve(admin)
    r = admin.get("/api/payroll/returns", params={"year": 2026, "month": 11})
    assert r.status_code == 200
    ov = r.json()
    assert ov["due_date"] == "2026-12-09"
    assert (ov["year"], ov["month"], ov["has_draft"]) == (2026, 11, False)
    assert ov["last_approved_at"]
    keys = [x["key"] for x in ov["returns"]]
    assert keys.index("housing_levy") < keys.index("nssf")
    nssf_ret = next(x for x in ov["returns"] if x["key"] == "nssf")
    assert nssf_ret == {"key": "nssf", "label": nssf_ret["label"], "confirmed": True,
                        "employees": 1, "amount_due": nssf_ret["amount_due"],
                        "file_ext": "xlsx", "rows_in_file": 1}
    assert ov["warnings"] == []
    assert ov["company_numbers_missing"] == ["kra_pin", "nssf_employer_number", "sha_employer_code"]


def test_company_numbers_missing_shrinks_when_set(admin, world, owner_engine):
    _full(admin)
    _approve(admin)
    with owner_engine.begin() as c:
        c.execute(text("update companies set kra_pin = 'P1', nssf_employer_number = '9' where id = :c"),
                  {"c": world["company"]})
    ov = admin.get("/api/payroll/returns", params={"year": 2026, "month": 11}).json()
    assert ov["company_numbers_missing"] == ["sha_employer_code"]


def test_due_date_and_filename():
    assert due_date(2026, 12) == date(2027, 1, 9)
    assert due_date(2026, 11) == date(2026, 12, 9)
    name = filename("Acme / Ltd.", "nssf", 2026, 11, "xlsx")
    assert name.endswith(".xlsx") and "/" not in name and " " not in name and "2026" in name


def test_no_approved_payroll_404(admin):
    _full(admin)
    _run(admin)  # draft only
    r = admin.get("/api/payroll/returns", params={"year": 2026, "month": 11})
    assert r.status_code == 404 and r.json()["detail"] == "no_approved_payroll"
    assert _nssf(admin).status_code == 404


def test_unknown_return_404(admin):
    _full(admin)
    _approve(admin)
    r = admin.get("/api/payroll/returns/nope/file", params={"year": 2026, "month": 11})
    assert r.status_code == 404 and r.json()["detail"] == "unknown_return"


def test_nothing_to_file_404(admin):
    _full(admin, kra_pin=None)
    _approve(admin)
    r = _levy(admin)
    assert r.status_code == 404 and r.json()["detail"] == "nothing_to_file"


def test_download_is_audited(admin, owner_engine):
    _full(admin)
    _approve(admin)
    assert _audit(owner_engine, "payroll.return.downloaded") == 0
    _nssf(admin)
    assert _audit(owner_engine, "payroll.return.downloaded") == 1
    with owner_engine.connect() as c:
        data = c.execute(text("select data from audit_log where action = 'payroll.return.downloaded'")
                         ).scalar()
    assert data == {"year": 2026, "month": 11, "key": "nssf"}


def test_needs_payroll_view(admin):
    _full(admin)
    _approve(admin)
    staff = as_user(admin, "staff@acme.co.ke")
    assert staff.get("/api/payroll/returns", params={"year": 2026, "month": 11}).status_code == 403
    assert _nssf(staff).status_code == 403


def test_other_company_sees_nothing(admin, owner_engine):
    _full(admin)
    _approve(admin)
    with owner_engine.begin() as c:
        co = make_company(c, "Other")
        c.execute(text("update companies set hr_enabled = true where id = :c"), {"c": co})
        u = make_user(c, "admin@other.co.ke")
        add_membership(c, co, u, "company_admin")
    other = as_user(admin, "admin@other.co.ke")
    r = other.get("/api/payroll/returns", params={"year": 2026, "month": 11})
    assert r.status_code == 404 and r.json()["detail"] == "no_approved_payroll"
    assert _nssf(other).status_code == 404


def _zero_base_figures():
    from datetime import datetime

    from app.payroll.returns.figures import EmployeeMonth, MonthFigures
    z = D("0.00")

    def emp(i, base):
        return EmployeeMonth(
            employee_id=i, number=f"E{i}", full_name=f"Person {i}", kra_pin=f"A00000000{i}B",
            id_number=f"1000000{i}", nssf_number=f"12345678{i}", sha_number=None,
            disability_exempt=False, secondary_employment=False, basic=base, base=base, gross=base,
            taxable=base, paye=z, nssf=z, shif=z, levy=z, employer_nssf=z, employer_levy=z,
            pension=z, personal_relief=z, insurance_relief=z)
    return MonthFigures(2026, 11, (emp(1, D("30000.00")), emp(2, z)), datetime(2026, 12, 1), False, 1)


def test_zero_base_employee_is_left_out_of_both_returns():
    from app.payroll.returns import housing_levy
    fig = _zero_base_figures()
    for mod in (nssf, housing_levy):
        built = mod.build(fig)
        assert len(built.rows) == 1 and built.employees == 1 and built.warnings == [], mod.KEY


def test_two_companies_with_payroll_in_one_month_do_not_mix(admin, owner_engine):
    _full(admin, name="Acme Person")
    _approve(admin)
    before = admin.get("/api/payroll/returns", params={"year": 2026, "month": 11}).json()
    with owner_engine.begin() as c:
        co = make_company(c, "Beta")
        c.execute(text("update companies set hr_enabled = true where id = :c"), {"c": co})
        add_membership(c, co, make_user(c, "admin@beta.co.ke"), "company_admin")
    beta = as_user(admin, "admin@beta.co.ke")
    _full(beta, name="Beta Person", amount="90000")
    _full(beta, name="Beta Second", amount="70000")
    _approve(beta)
    assert _nssf(beta).status_code == 200
    names = [r[1] + " " + r[2] for r in _sheet(_nssf(admin))[1:]]
    assert names == ["Person Acme"] and "Beta" not in str(_sheet(_nssf(admin)))
    assert "Beta" not in _levy(admin).content.decode("utf-8")
    after = admin.get("/api/payroll/returns", params={"year": 2026, "month": 11}).json()
    assert after["returns"] == before["returns"]
