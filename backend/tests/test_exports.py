"""Table downloads as Excel and PDF (app.exports)."""

from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.exports.router import as_number
from tests.factories import add_membership, login, make_company, make_user

BODY = {
    "title": "Tenants",
    "columns": [{"label": "Tenant"}, {"label": "Unit"}, {"label": "Balance", "numeric": True}],
    "rows": [["Mary Wanjiru", "A1", "KSh 12,500.00"], ["=HYPERLINK(\"x\")", "B2", "-300"],
             ["Sam", "007", "—"]],
}


@pytest.fixture
def staff(client, owner_engine):
    with owner_engine.begin() as c:
        co = make_company(c, "Acme")
        user = make_user(c, "staff@acme.co.ke")
        add_membership(c, co, user, "company_staff")
    login(client, "staff@acme.co.ke")
    return client


def test_excel_has_numbers_and_never_a_formula(staff):
    r = staff.post("/api/exports/table", json={**BODY, "format": "xlsx"})
    assert r.status_code == 200, r.text
    assert "tenants-" in r.headers["content-disposition"]
    assert r.headers["content-disposition"].endswith('.xlsx"')
    ws = load_workbook(BytesIO(r.content)).active
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    assert rows == [["Tenant", "Unit", "Balance"], ["Mary Wanjiru", "A1", 12500.0],
                    ['=HYPERLINK("x")', "B2", -300], ["Sam", "007", "—"]]
    assert ws["A3"].data_type == "s"  # text, not a formula
    assert ws["B4"].data_type == "s"  # "007" keeps its zeros: not a numeric column


def test_pdf_is_served_inline(staff):
    r = staff.post("/api/exports/table", json={**BODY, "format": "pdf"})
    assert r.status_code == 200, r.text
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline")


def test_wide_and_empty_tables_render(staff):
    wide = {"title": "Wide / odd: name", "format": "pdf",
            "columns": [{"label": f"C{i}"} for i in range(12)], "rows": [["x"] * 12] * 3}
    assert staff.post("/api/exports/table", json=wide).content.startswith(b"%PDF")
    empty = {**BODY, "rows": [], "format": "xlsx"}
    assert staff.post("/api/exports/table", json=empty).status_code == 200


@pytest.mark.parametrize("change", [
    {"format": "docx"}, {"rows": [["only one cell"]]}, {"columns": []},
    {"rows": [["a", "b", "c"]] * 5001}, {"title": ""},
])
def test_bad_requests_are_rejected(staff, change):
    r = staff.post("/api/exports/table", json={**BODY, "format": "xlsx", **change})
    assert r.status_code == 422


def test_needs_a_signed_in_member(client):
    r = client.post("/api/exports/table", json={**BODY, "format": "xlsx"})
    assert r.status_code in (401, 403)


@pytest.mark.parametrize(("text", "number"), [
    ("KSh 12,500.00", 12500.0), ("1,200", 1200), ("-300", -300), ("(450.50)", -450.5),
    ("45%", 45), ("0.5", 0.5), ("—", None), ("", None), ("A1001", None), ("12 Dec 2026", None),
    ("0712 345 678", 712345678),
])
def test_as_number(text, number):
    assert as_number(text) == number
