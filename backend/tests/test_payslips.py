"""Payslips: single PDF, print-all (1 or 2 per page), email queue and delivery."""

import re

import pytest
from sqlalchemy import text

from app.crypto import encrypt
from app.emailer import ConsoleEmailSender
from app.jobs.email_outbox import drain_outbox
from app.payroll.payslip_pdf import render_payslips_pdf
from tests.factories import login
from tests.hr_helpers import as_user, hr_world
from tests.test_billing import _pdf_text
from tests.test_email_outbox import use_sender  # noqa: F401  (fixture)
from tests.test_payroll_runs import _emp, _line, _run


@pytest.fixture
def world(owner_engine):
    return hr_world(owner_engine)


@pytest.fixture
def admin(client, world):
    login(client, "admin@acme.co.ke")
    return client


@pytest.fixture
def prop(owner_engine, world):
    with owner_engine.begin() as c:
        return c.execute(text("insert into properties (company_id, name) values (:c, 'Sunrise') "
                              "returning id"), {"c": world["company"]}).scalar_one()


@pytest.fixture
def three(admin, prop):
    """Cash 30k with email (at Sunrise), M-Pesa 40k without email, cash 50k with email."""
    a = _emp(admin, full_name="Anne Cash", email="anne@example.com", property_id=prop,
             job_title="Caretaker", kra_pin="A001234567B")
    b = _emp(admin, amount="40000", full_name="Bob Mpesa", pay_method="mpesa",
             mpesa_number="0712345678")
    c = _emp(admin, amount="50000", full_name="Cara Cash", email="cara@example.com")
    return {"a": a, "b": b, "c": c}


@pytest.fixture
def approved(admin, three):
    run = _run(admin).json()
    r = admin.post(f"/api/payroll/runs/{run['id']}/approve")
    assert r.status_code == 200, r.text
    return {"run": run["id"], **three,
            "detail": admin.get(f"/api/payroll/runs/{run['id']}").json()}


def _pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", pdf))


def test_single_payslip_pdf(admin, approved):
    line = _line(approved["detail"], approved["a"])
    r = admin.get(f"/api/payroll/lines/{line['id']}/payslip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert re.search(r'filename="Payslip-[^"]+-2026-11\.pdf"', r.headers["content-disposition"])
    t = _pdf_text(r.content)
    for s in ("Anne Cash", "26,194.00", "Rounding", "0.25", "PAYE", "NSSF", "SHIF", "Housing Levy", "PAYSLIP",
              "November 2026", "A001234567B", "Caretaker", "Sunrise", "30,000.00",
              "not deducted", "Personal relief", "NET PAY", "Cash"):
        assert s in t, s
    assert "KSh 26" not in t  # no currency prefix in cells


def test_mpesa_destination_is_masked(admin, approved):
    line = _line(approved["detail"], approved["b"])
    t = _pdf_text(admin.get(f"/api/payroll/lines/{line['id']}/payslip").content)
    assert "M-Pesa ****5678" in t and "0712345678" not in t


def test_loan_balance_after_this_run(admin, three):
    r = admin.post(f"/api/hr/employees/{three['a']}/loans",
                   json={"kind": "loan", "principal": "5000", "instalment": "2000",
                         "start_month": "2026-11-01"})
    assert r.status_code == 201, r.text
    run = _run(admin).json()
    assert admin.post(f"/api/payroll/runs/{run['id']}/approve").status_code == 200
    line = _line(admin.get(f"/api/payroll/runs/{run['id']}").json(), three["a"])
    t = _pdf_text(admin.get(f"/api/payroll/lines/{line['id']}/payslip").content)
    assert "Loan repayment" in t and "2,000.00" in t
    assert "Balance after this run: 3,000.00" in t


def test_print_all_two_per_page(admin, approved):
    base = f"/api/payroll/runs/{approved['run']}/payslips"
    r = admin.get(base, params={"per_page": 2})
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert _pages(r.content) == 2  # 3 slips, 2 to a page
    assert 'Payslips-2026-11.pdf' in r.headers["content-disposition"]
    t = _pdf_text(r.content)
    assert t.index("Anne Cash") < t.index("Bob Mpesa") < t.index("Cara Cash")  # by number
    assert _pages(admin.get(base, params={"per_page": 1}).content) == 3
    assert _pages(admin.get(base).content) == 3  # default one per page
    assert admin.get(base, params={"per_page": 3}).status_code == 422


def test_print_all_filters(admin, approved, prop):
    base = f"/api/payroll/runs/{approved['run']}/payslips"
    t = _pdf_text(admin.get(base, params={"pay_method": "cash"}).content)
    assert "Anne Cash" in t and "Cara Cash" in t and "Bob Mpesa" not in t
    t = _pdf_text(admin.get(base, params={"property_id": prop}).content)
    assert "Anne Cash" in t and "Cara Cash" not in t
    r = admin.get(base, params={"pay_method": "bank"})
    assert r.status_code == 404 and r.json()["detail"] == "no_payslips"


def test_skipped_lines_are_excluded(admin, three):
    run = _run(admin).json()
    d = admin.get(f"/api/payroll/runs/{run['id']}").json()
    admin.patch(f"/api/payroll/lines/{_line(d, three['b'])['id']}", json={"skipped": True})
    admin.post(f"/api/payroll/runs/{run['id']}/approve")
    t = _pdf_text(admin.get(f"/api/payroll/runs/{run['id']}/payslips").content)
    assert "Bob Mpesa" not in t and "Anne Cash" in t
    r = admin.get(f"/api/payroll/lines/{_line(d, three['b'])['id']}/payslip")
    assert r.status_code == 409 and r.json()["detail"] == "line_skipped"


def test_draft_run_has_no_payslips(admin, three, owner_engine):
    run = _run(admin).json()
    d = admin.get(f"/api/payroll/runs/{run['id']}").json()
    line = _line(d, three["a"])
    for method, url in (("get", f"/api/payroll/lines/{line['id']}/payslip"),
                        ("get", f"/api/payroll/runs/{run['id']}/payslips"),
                        ("post", f"/api/payroll/runs/{run['id']}/email-payslips")):
        r = getattr(admin, method)(url)
        assert r.status_code == 409 and r.json()["detail"] == "run_not_approved", url


def test_permissions(admin, approved, world):
    line = _line(approved["detail"], approved["a"])
    staff = as_user(admin, "staff@acme.co.ke")
    for method, url in (("get", f"/api/payroll/lines/{line['id']}/payslip"),
                        ("get", f"/api/payroll/runs/{approved['run']}/payslips"),
                        ("post", f"/api/payroll/runs/{approved['run']}/email-payslips")):
        assert getattr(staff, method)(url).status_code == 403, url


def test_supplementary_filenames_and_title(admin, approved):
    r = admin.post("/api/payroll/runs", json={"year": 2026, "month": 11, "kind": "supplementary"})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    admin.post(f"/api/payroll/runs/{sid}/lines", json={"employee_id": approved["a"]})
    assert admin.post(f"/api/payroll/runs/{sid}/approve").status_code == 200
    d = admin.get(f"/api/payroll/runs/{sid}").json()
    line = _line(d, approved["a"])
    r = admin.get(f"/api/payroll/lines/{line['id']}/payslip")
    assert "-2026-11-S2.pdf" in r.headers["content-disposition"]
    assert "Supplementary run 2" in _pdf_text(r.content)
    r = admin.get(f"/api/payroll/runs/{sid}/payslips")
    assert "Payslips-2026-11-S2.pdf" in r.headers["content-disposition"]


def test_many_items_still_fit_a_half_page(admin, three):
    run = _run(admin).json()
    d = admin.get(f"/api/payroll/runs/{run['id']}").json()
    lid = _line(d, three["a"])["id"]
    for i in range(14):
        r = admin.post(f"/api/payroll/lines/{lid}/items",
                       json={"kind": "deduction", "name": f"Deduction {i}", "amount": "10"})
        assert r.status_code == 201, r.text
    admin.post(f"/api/payroll/runs/{run['id']}/approve")
    r = admin.get(f"/api/payroll/runs/{run['id']}/payslips", params={"per_page": 2})
    assert r.status_code == 200 and "Deduction 13" in _pdf_text(r.content)


def test_render_with_no_logo_and_empty_list():
    assert render_payslips_pdf([], 2).startswith(b"%PDF")


# --- email -----------------------------------------------------------------------------------


def _outbox(owner_engine):
    with owner_engine.connect() as c:
        return c.execute(text("select to_addr, subject, payroll_line_id, status from email_outbox "
                              "order by id")).all()


def test_email_queues_one_row_per_line_with_an_address(admin, approved, owner_engine,
                                                       use_sender):  # noqa: F811
    sender = use_sender(ConsoleEmailSender())
    r = admin.post(f"/api/payroll/runs/{approved['run']}/email-payslips")
    assert r.status_code == 200, r.text
    assert r.json() == {"queued": 2, "skipped": 0, "skipped_no_email": 1, "sending_later": 0}
    rows = _outbox(owner_engine)
    assert sorted(x.to_addr for x in rows) == ["anne@example.com", "cara@example.com"]
    ids = {_line(approved["detail"], approved[k])["id"] for k in ("a", "c")}
    assert {x.payroll_line_id for x in rows} == ids
    assert all(x.subject.startswith("Payslip November 2026") and "Acme" in x.subject for x in rows)
    # delivered after commit, each with its PDF rendered at send time
    assert len(sender.sent) == 2
    for e in sender.sent:
        (name, data), = e.attachments
        assert name.startswith("Payslip-") and name.endswith("-2026-11.pdf")
        assert data.startswith(b"%PDF")
        assert "attached" in e.body.lower()
    with owner_engine.connect() as c:
        n = c.execute(text("select count(*) from audit_log where action = "
                           "'payroll.payslips.emailed'")).scalar()
    assert n == 1


def test_outbox_attaches_payslip_on_drain(admin, approved, owner_engine, monkeypatch):
    line = _line(approved["detail"], approved["a"])
    with owner_engine.begin() as c:
        c.execute(text("insert into email_outbox (company_id, to_addr, subject, body_enc, "
                       "payroll_line_id) values (:c, 'anne@example.com', 'S', :b, :l)"),
                  {"c": _company(owner_engine), "b": encrypt("hi"),
                   "l": line["id"]})
    sender = ConsoleEmailSender()
    monkeypatch.setattr("app.jobs.email_outbox.get_email_sender", lambda: sender)
    drain_outbox(None)
    (name, data), = sender.sent[0].attachments
    assert name.startswith("Payslip-") and "Anne Cash" in _pdf_text(data)


def _company(owner_engine) -> int:
    with owner_engine.connect() as c:
        return c.execute(text("select id from companies where name = 'Acme'")).scalar_one()


def test_attachment_only_for_the_lines_own_company(admin, approved, owner_engine, monkeypatch):
    line = _line(approved["detail"], approved["a"])
    with owner_engine.begin() as c:
        other = c.execute(text("insert into companies (name, status) values ('Beta', 'active') "
                               "returning id")).scalar_one()
        c.execute(text("insert into email_outbox (company_id, to_addr, subject, body_enc, "
                       "payroll_line_id) values (:c, 'b@beta.co.ke', 'S', :b, :l)"),
                  {"c": other, "b": encrypt("hi"), "l": line["id"]})
    sender = ConsoleEmailSender()
    monkeypatch.setattr("app.jobs.email_outbox.get_email_sender", lambda: sender)
    drain_outbox(None)
    assert sender.sent == []  # never "your payslip is attached" without it
    assert [x.status for x in _outbox(owner_engine)] == ["failed"]


# --- fix round 1: text fitting and email fallback -------------------------------------------


def test_fit_text_terminates_and_fits():
    import time

    from reportlab.pdfgen import canvas

    from app.payroll.payslip_pdf import fit_text
    c = canvas.Canvas(None)
    t0 = time.monotonic()
    for s in ("x" * 120, "Wide Wide Wide " * 20, "ab", ""):
        out = fit_text(c, s, 60, 8.5)
        assert c.stringWidth(out, "Helvetica", 8.5) <= 60
    assert fit_text(c, "short", 200, 8.5) == "short"
    assert fit_text(c, "x" * 50, 1, 8.5) == ""  # not even the ellipsis fits
    assert fit_text(c, "x" * 50, 40, 8.5).endswith("...")
    assert time.monotonic() - t0 < 2


def test_long_texts_render(admin, three, owner_engine, world):
    import time
    with owner_engine.begin() as c:
        c.execute(text("update companies set address = :a where id = :c"),
                  {"a": "Very Long Street " * 15, "c": world["company"]})
    run = _run(admin).json()
    d = admin.get(f"/api/payroll/runs/{run['id']}").json()
    lid = _line(d, three["a"])["id"]
    assert admin.post(f"/api/payroll/lines/{lid}/items",
                      json={"kind": "deduction", "name": "N" * 120, "amount": "10"}).status_code == 201
    admin.patch(f"/api/hr/employees/{three['c']}", json={"full_name": "Longname " * 12})
    admin.post(f"/api/payroll/runs/{run['id']}/refresh")
    admin.post(f"/api/payroll/runs/{run['id']}/approve")
    t0 = time.monotonic()
    for pp in (1, 2):
        r = admin.get(f"/api/payroll/runs/{run['id']}/payslips", params={"per_page": pp})
        assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert time.monotonic() - t0 < 20


def test_email_falls_back_to_current_employee_email(admin, approved, owner_engine, use_sender):  # noqa: F811
    use_sender(ConsoleEmailSender())
    r = admin.patch(f"/api/hr/employees/{approved['b']}", json={"email": "bob@example.com"})
    assert r.status_code == 200, r.text
    r = admin.post(f"/api/payroll/runs/{approved['run']}/email-payslips")
    assert r.json() == {"queued": 3, "skipped": 0, "skipped_no_email": 0, "sending_later": 0}
    assert "bob@example.com" in [x.to_addr for x in _outbox(owner_engine)]


def test_reliefs_block_is_drawn_below_the_last_deduction_row():
    """Regression: the reliefs line used to sit on the Housing Levy row's baseline."""
    from datetime import date
    from decimal import Decimal as D
    from io import BytesIO

    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    from app.payroll.payslip_pdf import _Slip

    class Recorder(canvas.Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.drawn: list[tuple[str, float]] = []

        def drawString(self, x, y, text, *a, **k):
            self.drawn.append((str(text), y))
            super().drawString(x, y, text, *a, **k)

        drawRightString = drawString  # noqa: N815

    data = {
        "company": {"name": "Acme", "email": "", "phone": "", "po_box": "", "address": "",
                    "logo_file": None},
        "period": date(2026, 11, 1), "run_kind": "regular", "sequence": 1,
        "employee": {"name": "Jane", "number": "E1", "job_title": None, "grade": None,
                     "kra_pin": None, "nssf_number": None, "sha_number": None,
                     "property": None, "pay_method": None},
        "days_worked": None, "days_in_month": 30,
        "earnings": [("Basic", D("1000"))],
        "statutory": [("PAYE", D("1")), ("NSSF", D("2")), ("SHIF", D("3")),
                      ("Housing Levy", D("270"))],
        "loans": [], "other": [], "reliefs": {"personal": D("2400"), "insurance": D("0")},
        "employer": [("NSSF", D("2"))], "gross": D("1000"), "total_deductions": D("276"),
        "net": D("724"),
    }
    for size, row in ((10, 17.0), (8.5, 13.0)):
        c = Recorder(BytesIO(), pagesize=A4)
        _Slip(c, data, size, row).draw()
        ys = {}
        for text, y in c.drawn:
            ys.setdefault(text, y)
        # y is negated (grows downward), so "below" means a smaller y
        last_row, reliefs = ys["Housing Levy"], ys["Reliefs (reduce PAYE)"]
        assert reliefs <= last_row - row, (size, last_row, reliefs)
        assert ys["Employer contributions (not deducted)"] <= reliefs - row


# --- final review fixes: I-4 email at scale and payslip size, M-1, M-2 --------------------------


def test_payslip_with_a_large_logo_stays_small(admin, approved):
    import os
    from io import BytesIO

    from PIL import Image
    big = BytesIO()
    Image.frombytes("RGB", (560, 500), os.urandom(560 * 500 * 3)).save(big, "PNG")
    assert len(big.getvalue()) > 700_000  # an incompressible ~0.8 MB upload
    r = admin.post("/api/company/logo", files={"file": ("logo.png", big.getvalue(), "image/png")})
    assert r.status_code == 200, r.text
    line = _line(approved["detail"], approved["a"])
    pdf = admin.get(f"/api/payroll/lines/{line['id']}/payslip").content
    assert pdf.startswith(b"%PDF") and b"/DCTDecode" in pdf  # the logo is drawn, as a JPEG
    assert len(pdf) < 150_000, len(pdf)
    many = admin.get(f"/api/payroll/runs/{approved['run']}/payslips").content
    assert len(many) < 150_000 * 3


def test_email_twice_skips_lines_already_emailed_unless_resend(admin, approved, owner_engine,
                                                              use_sender):  # noqa: F811
    sender = use_sender(ConsoleEmailSender())
    url = f"/api/payroll/runs/{approved['run']}/email-payslips"
    assert admin.post(url).json()["queued"] == 2
    r = admin.post(url)
    assert r.json() == {"queued": 0, "skipped": 2, "skipped_no_email": 1, "sending_later": 0}
    assert len(_outbox(owner_engine)) == 2 and len(sender.sent) == 2
    # a failed payslip email is queued again without resend
    with owner_engine.begin() as c:
        c.execute(text("update email_outbox set status = 'failed' where to_addr = 'anne@example.com'"))
    r = admin.post(url)
    assert (r.json()["queued"], r.json()["skipped"]) == (1, 1)
    r = admin.post(url, params={"resend": "true"})
    assert (r.json()["queued"], r.json()["skipped"]) == (2, 0)
    assert len(_outbox(owner_engine)) == 5


def test_only_the_first_payslip_emails_are_sent_at_once(admin, approved, owner_engine,
                                                        use_sender, monkeypatch):  # noqa: F811
    sender = use_sender(ConsoleEmailSender())
    monkeypatch.setattr("app.payroll.router.SEND_NOW", 1)
    r = admin.post(f"/api/payroll/runs/{approved['run']}/email-payslips")
    assert r.json()["queued"] == 2 and r.json()["sending_later"] == 1
    assert len(sender.sent) == 1
    assert sorted(x.status for x in _outbox(owner_engine)) == ["pending", "sent"]
    job = ConsoleEmailSender()
    monkeypatch.setattr("app.jobs.email_outbox.get_email_sender", lambda: job)
    drain_outbox(None)
    assert len(job.sent) == 1 and job.sent[0].attachments
    assert [x.status for x in _outbox(owner_engine)] == ["sent", "sent"]


def test_payslip_email_of_a_reopened_run_is_not_sent(admin, approved, owner_engine, monkeypatch):
    line = _line(approved["detail"], approved["a"])
    with owner_engine.begin() as c:
        c.execute(text("insert into email_outbox (company_id, to_addr, subject, body_enc, "
                       "payroll_line_id) values (:c, 'anne@example.com', 'S', :b, :l)"),
                  {"c": _company(owner_engine), "b": encrypt("attached"), "l": line["id"]})
    assert admin.post(f"/api/payroll/runs/{approved['run']}/reopen").status_code == 200
    sender = ConsoleEmailSender()
    monkeypatch.setattr("app.jobs.email_outbox.get_email_sender", lambda: sender)
    drain_outbox(None)
    assert sender.sent == []
    with owner_engine.connect() as c:
        status, err = c.execute(text("select status, last_error from email_outbox")).one()
    assert (status, err) == ("failed", "payslip_unavailable")


def test_refresh_after_reopen_drops_an_emailed_ex_employee(admin, approved, owner_engine,
                                                           use_sender):  # noqa: F811
    use_sender(ConsoleEmailSender())
    assert admin.post(f"/api/payroll/runs/{approved['run']}/email-payslips").json()["queued"] == 2
    assert admin.post(f"/api/payroll/runs/{approved['run']}/reopen").status_code == 200
    r = admin.post(f"/api/hr/employees/{approved['a']}/exit", json={"end_date": "2026-10-31"})
    assert r.status_code == 200, r.text
    r = admin.post(f"/api/payroll/runs/{approved['run']}/refresh")
    assert r.status_code == 200, r.text
    assert approved["a"] not in {l["employee_id"] for l in r.json()["lines"]}
    rows = _outbox(owner_engine)
    by_addr = {x.to_addr: x.payroll_line_id for x in rows}
    assert by_addr["anne@example.com"] is None and by_addr["cara@example.com"] is not None
