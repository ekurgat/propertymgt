"""P9 tax deduction cards: figures, list, PDF, email and outbox (HR stage 2, task 4)."""

import re
from decimal import Decimal as D

import pytest
from sqlalchemy import text

from app.crypto import encrypt
from app.db import AppSession, set_context
from app.emailer import ConsoleEmailSender
from app.errors import DomainError
from app.jobs.email_outbox import drain_outbox
from app.payroll import p9
from app.payroll.calc import _r, band_tax
from app.payroll.returns.figures import month_figures
from app.payroll.rules import rules_by_id
from tests.factories import add_membership, login, make_company, make_user
from tests.hr_helpers import as_user, hr_world
from tests.test_billing import _pdf_text
from tests.test_email_outbox import use_sender  # noqa: F401  (fixture)
from tests.test_payroll_runs import _audit, _emp, _line, _run

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December")


@pytest.fixture
def world(owner_engine):
    return hr_world(owner_engine)


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


def _approve(admin, month=11, kind="regular", add=None, items=()):
    run = _run(admin, month=month, kind=kind).json()
    for emp in add or ():
        assert admin.post(f"/api/payroll/runs/{run['id']}/lines",
                          json={"employee_id": emp}).status_code == 201
    detail = admin.get(f"/api/payroll/runs/{run['id']}").json()
    for emp, body in items:
        r = admin.post(f"/api/payroll/lines/{_line(detail, emp)['id']}/items", json=body)
        assert r.status_code == 201, r.text
    r = admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert r.status_code == 200, r.text
    return run


def _card(world, emp, year=2026):
    with AppSession() as db:
        set_context(db, company_id=world["company"], user_id=None)
        return p9.p9_for(db, emp, year)


def _month(world, month):
    with AppSession() as db:
        set_context(db, company_id=world["company"], user_id=None)
        fig = month_figures(db, 2026, month)
        return fig.rows[0], rules_by_id(db, fig.rate_id)


def _opening(owner_engine, world, emp, **kw):
    v = {"gross": 100000, "taxable": 90000, "paye": 8000, "nssf": 1000, "shif": 2000,
         "levy": 1500, "pension": 500, "insurance_relief": 300} | kw
    with owner_engine.begin() as c:
        c.execute(text(
            "insert into employee_opening_ytd (company_id, employee_id, tax_year, gross, taxable, "
            "paye, nssf, shif, levy, pension, insurance_relief) values (:c, :e, 2026, :gross, "
            ":taxable, :paye, :nssf, :shif, :levy, :pension, :insurance_relief)"),
            {"c": world["company"], "e": emp, **v})


def _pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", pdf))


def test_twelve_month_rows_and_totals(admin, world):
    emp = _emp(admin)
    _approve(admin, month=11)
    _approve(admin, month=12)
    card = _card(world, emp)
    assert [r.label for r in card.rows] == list(MONTHS)
    jan, nov = card.rows[0], card.rows[10]
    assert (jan.gross, jan.paye, jan.tax_charged, jan.chargeable) == (D(0),) * 4
    fig, rules = _month(world, 11)
    assert (nov.basic, nov.gross, nov.chargeable) == (fig.basic, fig.base, fig.taxable)
    assert (nov.paye, nov.nssf, nov.shif, nov.levy) == (fig.paye, fig.nssf, fig.shif, fig.levy)
    assert nov.pension_limit == rules.pension_cap
    assert nov.deductions == min(fig.pension, rules.pension_cap) + fig.levy + fig.shif + fig.nssf  # all deductible
    assert nov.tax_charged == _r(band_tax(fig.taxable, rules))
    assert nov.personal_relief == fig.personal_relief
    t = card.totals
    assert t.label == "Total" and t.gross == nov.gross * 2 and t.paye == nov.paye * 2
    assert t.deductions == nov.deductions * 2 and t.tax_charged == nov.tax_charged * 2
    assert (card.employee_id, card.year, card.name) == (emp, 2026, "Jane Wanjiru")
    assert card.number and card.kra_pin is None


def test_columns_add_up_with_taxable_bonus_and_non_taxable_mileage(admin, world):
    emp = _emp(admin, amount="50000")
    _approve(admin, items=[
        (emp, {"kind": "earning", "name": "Bonus", "amount": "7000"}),
        (emp, {"kind": "earning", "name": "Mileage", "amount": "2500", "taxable": False})])
    nov = _card(world, emp).rows[10]
    fig, rules = _month(world, 11)
    assert fig.gross > fig.base  # the mileage is in the run's gross, not on the card
    assert nov.other_taxable == D("7000.00") and nov.gross == fig.base
    assert nov.basic + nov.other_taxable == nov.gross
    assert nov.gross - nov.deductions == nov.chargeable
    t = _card(world, emp).totals
    assert t.other_taxable == nov.other_taxable and t.gross == nov.gross
    assert next(r for r in admin.get("/api/payroll/p9", params={"year": 2026}).json())["gross"] \
        == f"{nov.gross:.2f}"


def test_deductions_follow_the_rates_flags(admin, world, owner_engine):
    emp = _emp(admin, amount="50000")
    with owner_engine.begin() as c:  # the seeded rates outlive the test: restore them below
        saved = c.execute(text("select id, nssf_deductible, levy_deductible from statutory_rates")).all()
        c.execute(text("update statutory_rates set nssf_deductible = false, levy_deductible = false"))
    try:
        _approve(admin)
        nov = _card(world, emp).rows[10]
        fig, rules = _month(world, 11)
    finally:
        with owner_engine.begin() as c:
            for rid, nssf, levy in saved:
                c.execute(text("update statutory_rates set nssf_deductible = :n, levy_deductible = :l "
                               "where id = :i"), {"n": nssf, "l": levy, "i": rid})
    assert not rules.nssf_deductible and not rules.levy_deductible
    assert nov.deductions == min(fig.pension, rules.pension_cap) + (
        fig.shif if rules.shif_deductible else 0)
    assert nov.gross - nov.deductions == nov.chargeable


def test_pin_falls_back_to_employee_record(admin, world, owner_engine):
    emp = _emp(admin)
    _approve(admin)
    assert _card(world, emp).kra_pin is None
    with owner_engine.begin() as c:
        c.execute(text("update employees set kra_pin = 'A000000009Z' where id = :i"), {"i": emp})
    assert _card(world, emp).kra_pin == "A000000009Z"


def test_tax_charged_is_band_tax_for_low_earner(admin, world):
    emp = _emp(admin, amount="20000")
    _approve(admin)
    nov = _card(world, emp).rows[10]
    fig, rules = _month(world, 11)
    assert nov.paye == D(0) and nov.personal_relief > 0
    assert nov.tax_charged == _r(band_tax(fig.taxable, rules)) > 0
    assert nov.tax_charged != nov.personal_relief


def test_disabled_chargeable_is_after_exemption(admin, world):
    emp = _emp(admin, amount="250000", disability_exempt=True,
               disability_cert_number="NCPWD/1", disability_cert_expiry="2030-01-01")
    _approve(admin)
    nov = _card(world, emp).rows[10]
    fig, rules = _month(world, 11)
    assert fig.disability_exempt
    assert nov.chargeable == fig.taxable - rules.disability_exemption > 0
    assert nov.tax_charged == _r(band_tax(nov.chargeable, rules))
    assert nov.paye == fig.paye


def test_secondary_employment_taxed_at_top_rate(admin, world):
    emp = _emp(admin, amount="80000", secondary_employment=True)
    _approve(admin)
    nov = _card(world, emp).rows[10]
    fig, rules = _month(world, 11)
    assert nov.tax_charged == _r(fig.taxable * rules.bands[-1].rate)
    assert nov.paye == nov.tax_charged


def test_supplementary_run_adds_into_its_month(admin, world):
    emp = _emp(admin)
    _approve(admin)
    _approve(admin, kind="supplementary", add=[emp],
             items=[(emp, {"kind": "earning", "name": "Bonus", "amount": "10000"})])
    nov = _card(world, emp).rows[10]
    fig, rules = _month(world, 11)
    assert nov.gross == fig.base and nov.paye == fig.paye and nov.gross > D(30000)
    assert nov.chargeable == fig.taxable
    assert nov.tax_charged == _r(band_tax(fig.taxable, rules))  # on the month's sum, not per run
    assert _card(world, emp).totals.gross == fig.base


def test_brought_forward_row_and_blank_cells(admin, world, owner_engine):
    emp = _emp(admin)
    _approve(admin)
    _opening(owner_engine, world, emp)
    card = _card(world, emp)
    bf = card.rows[0]
    assert card.rows[1].label == "January" and len(card.rows) == 13 and bf.label == "Brought forward"
    assert (bf.gross, bf.chargeable, bf.pension, bf.levy, bf.shif, bf.nssf, bf.insurance_relief,
            bf.paye) == tuple(D(x) for x in (100000, 90000, 500, 1500, 2000, 1000, 300, 8000))
    for blank in ("basic", "other_taxable", "pension_limit", "deductions", "tax_charged", "personal_relief"):
        assert getattr(bf, blank) is None, blank
    nov = card.rows[11]
    t = card.totals
    assert t.gross == bf.gross + nov.gross and t.paye == bf.paye + nov.paye
    assert t.basic == nov.basic and t.tax_charged == nov.tax_charged
    assert t.pension_limit is None  # a sum of monthly limits means nothing


def test_opening_row_alone_gives_a_p9(admin, world, owner_engine):
    emp = _emp(admin, full_name="Opening Only")
    _opening(owner_engine, world, emp)
    card = _card(world, emp)
    assert card.name == "Opening Only" and card.number
    assert card.totals.gross == D(100000)
    assert [x["employee_id"] for x in admin.get("/api/payroll/p9", params={"year": 2026}).json()] == [emp]


def test_leaver_still_has_p9(admin, world):
    emp = _emp(admin)
    _approve(admin)
    assert admin.post(f"/api/hr/employees/{emp}/exit",
                      json={"end_date": "2026-12-31"}).status_code == 200
    r = admin.get(f"/api/payroll/p9/{emp}", params={"year": 2026})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


def test_no_p9_404(admin, world):
    emp = _emp(admin)
    _run(admin)  # draft only: drafts never count
    for url in (f"/api/payroll/p9/{emp}", "/api/payroll/p9/all"):
        r = admin.get(url, params={"year": 2026})
        assert r.status_code == 404 and r.json()["detail"] == "no_p9", url
    with AppSession() as db:
        set_context(db, company_id=world["company"], user_id=None)
        with pytest.raises(DomainError) as e:
            p9.p9_for(db, emp, 2026)
    assert e.value.code == "no_p9"
    assert admin.get("/api/payroll/p9", params={"year": 2026}).json() == []


def test_list_sorted_by_number(admin, world):
    a = _emp(admin, full_name="Anne")
    b = _emp(admin, full_name="Bob", amount="50000")
    _approve(admin)
    rows = admin.get("/api/payroll/p9", params={"year": 2026}).json()
    assert [r["employee_id"] for r in rows] == [a, b]
    assert rows[0]["number"] < rows[1]["number"]
    fig, _ = _month(world, 11)
    assert set(rows[0]) == {"employee_id", "number", "name", "gross", "chargeable", "paye"}
    assert (rows[0]["name"], D(rows[0]["gross"])) == ("Anne", fig.base)
    assert D(rows[0]["chargeable"]) == fig.taxable and D(rows[0]["paye"]) == fig.paye


def test_all_route_not_swallowed_by_employee_route(admin):
    _emp(admin)
    _approve(admin)
    r = admin.get("/api/payroll/p9/all", params={"year": 2026})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert 'filename="P9-2026-all.pdf"' in r.headers["content-disposition"]


def test_pdf_single_and_all(admin, world, owner_engine):
    a = _emp(admin, full_name="Anne Cash", kra_pin="A001234567B")
    _emp(admin, full_name="Bob Two", amount="50000")
    _approve(admin)
    r = admin.get(f"/api/payroll/p9/{a}", params={"year": 2026})
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and _pages(r.content) == 1
    assert re.search(r'filename="P9-2026-[^"]+\.pdf"', r.headers["content-disposition"])
    t = _pdf_text(r.content)
    for s in ("Anne Cash", "A001234567B", "2026", "November",
              "Chargeable", "PAYE tax", "Employer's PIN: not set",
              "Keep it for your own tax return"):
        assert s in t, s
    allp = admin.get("/api/payroll/p9/all", params={"year": 2026})
    assert allp.content.startswith(b"%PDF") and _pages(allp.content) == 2
    with owner_engine.connect() as c:
        assert c.execute(text("select count(*) from audit_log where action = "
                              "'payroll.p9.downloaded'")).scalar() == 2


def test_company_kra_pin_printed(admin, world, owner_engine):
    emp = _emp(admin)
    _approve(admin)
    with owner_engine.begin() as c:
        c.execute(text("update companies set kra_pin = 'P051234567Z' where id = :c"),
                  {"c": world["company"]})
    t = _pdf_text(admin.get(f"/api/payroll/p9/{emp}", params={"year": 2026}).content)
    assert "Employer's PIN: P051234567Z" in t


def _p9_outbox(owner_engine):
    with owner_engine.connect() as c:
        return c.execute(text("select to_addr, subject, p9_employee_id, p9_year, status "
                              "from email_outbox order by id")).all()


def test_email_queues_once_and_resend(admin, world, owner_engine, use_sender):  # noqa: F811
    sender = use_sender(ConsoleEmailSender())
    a = _emp(admin, full_name="Anne", email="anne@example.com")
    _approve(admin)
    url = "/api/payroll/p9/email"
    r = admin.post(url, params={"year": 2026})
    assert r.status_code == 200, r.text
    assert r.json() == {"queued": 1, "skipped": 0, "skipped_no_email": 0, "sending_later": 0,
                        "no_email": []}
    (row,) = _p9_outbox(owner_engine)
    assert (row.to_addr, row.p9_employee_id, row.p9_year) == ("anne@example.com", a, 2026)
    assert "P9" in row.subject and "2026" in row.subject and "Acme" in row.subject
    (name, data), = sender.sent[0].attachments
    assert name.startswith("P9-2026-") and name.endswith(".pdf") and data.startswith(b"%PDF")
    assert admin.post(url, params={"year": 2026}).json()["skipped"] == 1
    assert len(_p9_outbox(owner_engine)) == 1
    assert admin.post(url, params={"year": 2026, "resend": "true"}).json()["queued"] == 1
    assert len(_p9_outbox(owner_engine)) == 2
    # a failed one is queued again without resend
    with owner_engine.begin() as c:
        c.execute(text("update email_outbox set status = 'failed'"))
    assert admin.post(url, params={"year": 2026}).json()["queued"] == 1
    assert _audit(owner_engine, "payroll.p9.emailed") == 4


def test_email_skips_missing_address(admin, world, owner_engine, use_sender):  # noqa: F811
    use_sender(ConsoleEmailSender())
    emp = _emp(admin, full_name="No Mail")
    _approve(admin)
    r = admin.post("/api/payroll/p9/email", params={"year": 2026})
    body = r.json()
    (who,) = body.pop("no_email")
    assert body == {"queued": 0, "skipped": 0, "skipped_no_email": 1, "sending_later": 0}
    assert who == {"employee_id": emp, "number": who["number"], "name": "No Mail"} and who["number"]
    assert _p9_outbox(owner_engine) == []


def _queue_p9(owner_engine, world, emp, year=2026, company=None):
    with owner_engine.begin() as c:
        c.execute(text("insert into email_outbox (company_id, to_addr, subject, body_enc, "
                       "p9_employee_id, p9_year) values (:c, 'a@example.com', 'S', :b, :e, :y)"),
                  {"c": company or world["company"], "b": encrypt("hi"), "e": emp, "y": year})


def test_outbox_attaches_p9(admin, world, owner_engine, monkeypatch):
    emp = _emp(admin, full_name="Anne Cash")
    _approve(admin)
    _queue_p9(owner_engine, world, emp)
    sender = ConsoleEmailSender()
    monkeypatch.setattr("app.jobs.email_outbox.get_email_sender", lambda: sender)
    drain_outbox(None)
    (name, data), = sender.sent[0].attachments
    assert name.startswith("P9-2026-") and "Anne Cash" in _pdf_text(data)
    assert [x.status for x in _p9_outbox(owner_engine)] == ["sent"]


def test_outbox_p9_unavailable_fails_row(admin, world, owner_engine, monkeypatch):
    emp = _emp(admin)
    _approve(admin)
    _queue_p9(owner_engine, world, emp, year=2025)  # nothing paid in 2025
    sender = ConsoleEmailSender()
    monkeypatch.setattr("app.jobs.email_outbox.get_email_sender", lambda: sender)
    drain_outbox(None)
    assert sender.sent == []
    with owner_engine.connect() as c:
        status, err, body = c.execute(text(
            "select status, last_error, body_enc from email_outbox")).one()
    assert (status, err, body) == ("failed", "p9_unavailable", None)


def test_email_needs_payroll_approve(admin, world):
    _emp(admin, email="anne@example.com")
    _approve(admin)
    staff = as_user(admin, "staff@acme.co.ke")
    assert staff.post("/api/payroll/p9/email", params={"year": 2026}).status_code == 403
    assert staff.get("/api/payroll/p9", params={"year": 2026}).status_code == 403


def _beta(owner_engine, admin):
    """A second company with its own approved payroll in the same month."""
    with owner_engine.begin() as c:
        co = make_company(c, "Beta")
        c.execute(text("update companies set hr_enabled = true where id = :c"), {"c": co})
        add_membership(c, co, make_user(c, "admin@beta.co.ke"), "company_admin")
    other = as_user(admin, "admin@beta.co.ke")
    emp = _emp(other, full_name="Beta Person", amount="90000")
    _approve(other)
    return co, emp


def test_p9_never_crosses_companies(admin, world, owner_engine, monkeypatch):
    mine = _emp(admin, full_name="Anne Cash")
    _approve(admin)
    beta, theirs = _beta(owner_engine, admin)
    sender = ConsoleEmailSender()
    monkeypatch.setattr("app.jobs.email_outbox.get_email_sender", lambda: sender)
    # Beta's row naming Acme's employee: never sent
    _queue_p9(owner_engine, world, mine, company=beta)
    drain_outbox(None)
    assert sender.sent == []
    with owner_engine.connect() as c:
        status, err = c.execute(text("select status, last_error from email_outbox")).one()
    assert (status, err) == ("failed", "p9_unavailable")
    # Acme's own row: only Acme's figures, though Beta paid more in the same month
    _queue_p9(owner_engine, world, mine)
    drain_outbox(None)
    (_name, data), = sender.sent[0].attachments
    text_ = _pdf_text(data)
    fig, _ = _month(world, 11)
    assert "Anne Cash" in text_ and "Beta" not in text_
    assert f"{fig.base:,.2f}" in text_ and "90,000.00" not in text_
    assert theirs


def test_single_card_equals_the_card_from_all_p9(admin, world):
    a = _emp(admin, full_name="Anne")
    b = _emp(admin, full_name="Bob", amount="50000")
    _approve(admin, items=[(a, {"kind": "earning", "name": "Bonus", "amount": "3000"})])
    _approve(admin, month=12)
    with AppSession() as db:
        set_context(db, company_id=world["company"], user_id=None)
        everyone = {c.employee_id: c for c in p9.all_p9(db, 2026)}
        assert p9.p9_for(db, b, 2026) == everyone[b]
        assert p9.p9_for(db, a, 2026) == everyone[a]
