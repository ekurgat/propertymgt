"""The pure payslip calculator: Kenyan statutory deductions, PAYE and net pay (no DB)."""

from dataclasses import replace
from datetime import date
from decimal import Decimal as D

import pytest

from app.payroll.calc import Item, PayInput, Prior, compute, gross_up, prorate
from app.payroll.rules import Band, Rules


@pytest.fixture
def rules() -> Rules:
    return seed_rules()


def seed_rules() -> Rules:
    return Rules(
        id=1, effective_from=date(2025, 1, 1),
        bands=(
            Band(D("24000"), D("0.10")),
            Band(D("32333"), D("0.25")),
            Band(D("500000"), D("0.30")),
            Band(D("800000"), D("0.325")),
            Band(None, D("0.35")),
        ),
        personal_relief=D("2400"), disability_exemption=D("150000"),
        nssf_rate=D("0.06"), nssf_lel=D("9000"), nssf_uel=D("108000"),
        shif_rate=D("0.0275"), shif_min=D("300"), shif_cap=None,
        levy_employee_rate=D("0.015"), levy_employer_rate=D("0.015"),
        pension_cap=D("30000"), insurance_relief_rate=D("0.15"), insurance_relief_cap=D("5000"),
        nssf_deductible=True, shif_deductible=True, levy_deductible=True,
    )


def pay(basic, items=(), disabled=False, secondary=False, prior=None) -> PayInput:
    return PayInput(basic=D(basic), items=tuple(items), disabled=disabled,
                    secondary=secondary, prior=prior)


def earning(name, amount, taxable=True) -> Item:
    return Item(kind="earning", code=name.upper(), name=name, amount=D(amount), taxable=taxable)


def prior_from(inp: PayInput, rules: Rules) -> Prior:
    r = compute(inp, rules)
    return Prior(items=inp.items, basic=inp.basic, paye=r.paye, nssf=r.nssf, shif=r.shif,
                 levy=r.levy)


# --- The brief's cases -------------------------------------------------------------------

def test_30k(rules):
    r = compute(pay("30000"), rules)
    assert r.gross == D("30000.00")
    assert r.nssf == D("1800.00")
    assert r.shif == D("825.00")
    assert r.levy == D("450.00")
    assert r.taxable == D("26925.00")
    assert r.paye == D("731.25")
    assert r.personal_relief == D("2400.00")
    assert r.insurance_relief == D("0.00")
    assert r.total_deductions == D("3806.25")
    assert r.net == D("26193.75")
    assert r.employer_nssf == D("1800.00")
    assert r.employer_levy == D("450.00")


def test_150k_nssf_cap(rules):
    r = compute(pay("150000"), rules)
    assert r.nssf == D("6480.00")
    assert r.shif == D("4125.00")
    assert r.levy == D("2250.00")
    assert r.taxable == D("137145.00")
    assert r.paye == D("33526.85")
    assert r.net == D("103618.15")


def test_low_pay_shif_minimum_and_no_negative_paye(rules):
    r = compute(pay("8000"), rules)
    assert r.nssf == D("480.00")
    assert r.shif == D("300.00")
    assert r.levy == D("120.00")
    assert r.paye == D("0.00")
    assert r.net == D("7100.00")


def test_disabled_exemption(rules):
    r = compute(pay("200000", disabled=True), rules)
    assert r.taxable == D("185020.00")
    assert r.paye == D("2889.35")
    assert r.net == D("182130.65")


def test_secondary_employment(rules):
    r = compute(pay("30000", secondary=True), rules)
    assert r.paye == D("9423.75")
    assert r.personal_relief == D("0.00")
    assert r.net == D("17501.25")


def test_pension_and_insurance_relief(rules):
    items = (
        Item(kind="deduction", code="PENSION", name="Pension", amount=D("10000"),
             reduces_taxable=True),
        Item(kind="relief", code="INS", name="Insurance premium", amount=D("4000"),
             relief_type="insurance"),
    )
    r = compute(pay("100000", items), rules)
    assert r.nssf == D("6000.00")
    assert r.taxable == D("79750.00")
    assert r.insurance_relief == D("600.00")
    assert r.paye == D("15708.35")
    assert r.net == D("64041.65")


def test_non_taxable_earning(rules):
    # Ruling: statutory bases are basic + taxable earnings only; reimbursements add to gross/net.
    r = compute(pay("30000", [earning("Mileage", "2000", taxable=False)]), rules)
    assert r.gross == D("32000.00")
    assert r.nssf == D("1800.00")
    assert r.shif == D("825.00")
    assert r.levy == D("450.00")
    assert r.taxable == D("26925.00")
    assert r.paye == D("731.25")
    assert r.net == D("28193.75")


def test_gross_up(rules):
    assert gross_up(D("26193.75"), (), False, False, rules) == D("30000.00")


def test_supplementary_combined(rules):
    prior = prior_from(pay("30000"), rules)
    bonus = earning("Bonus", "10000")
    r = compute(pay("0", [bonus], prior=prior), rules)
    combined = compute(pay("40000"), rules)
    assert combined.paye == D("3153.35")
    assert r.paye == combined.paye - D("731.25") == D("2422.10")
    assert r.nssf == combined.nssf - D("1800.00") == D("600.00")
    assert r.shif == D("275.00")
    assert r.levy == D("150.00")
    assert r.personal_relief == D("0.00")  # already given in the regular run
    assert r.gross == D("10000.00")
    assert r.net == D("10000") - D("600") - D("275") - D("150") - D("2422.10")
    assert r.employer_nssf == D("600.00")
    assert r.employer_levy == D("150.00")


def test_prorate():
    assert prorate(D("31000"), 10, 31) == D("10000.00")


# --- Edges the rules need ----------------------------------------------------------------

def test_nssf_exactly_at_lel(rules):
    assert compute(pay("9000"), rules).nssf == D("540.00")


def test_nssf_exactly_at_uel(rules):
    assert compute(pay("108000"), rules).nssf == D("6480.00")
    assert compute(pay("108000.01"), rules).nssf == D("6480.00")


def test_nssf_rounds_once_half_up(rules):
    # 0.06 * 9000 + 0.06 * 0.25 = 540.015 -> 540.02 (half up, on the combined figure)
    assert compute(pay("9000.25"), rules).nssf == D("540.02")


def test_shif_cap_when_set(rules):
    capped = replace(rules, shif_cap=D("5000"))
    assert compute(pay("300000"), capped).shif == D("5000.00")
    assert compute(pay("100000"), capped).shif == D("2750.00")


def test_shif_minimum_with_tiny_pay(rules):
    assert compute(pay("1000"), rules).shif == D("300.00")


def test_pension_capped(rules):
    items = (Item(kind="deduction", code="PENSION", name="Pension", amount=D("40000"),
                  reduces_taxable=True),)
    r = compute(pay("200000", items), rules)
    # 200,000 - 6,480 - 5,500 - 3,000 - 30,000 (cap, not 40,000)
    assert r.taxable == D("155020.00")
    assert r.net == r.gross - r.total_deductions
    assert r.total_deductions == r.nssf + r.shif + r.levy + r.paye + D("40000")


def test_plain_deduction_reduces_net_not_taxable(rules):
    items = (Item(kind="deduction", code="LOAN", name="Loan", amount=D("5000")),)
    r = compute(pay("30000", items), rules)
    assert r.taxable == D("26925.00")
    assert r.paye == D("731.25")
    assert r.net == D("21193.75")


def test_insurance_relief_capped(rules):
    items = (Item(kind="relief", code="INS", name="Insurance", amount=D("50000"),
                  relief_type="insurance"),)
    r = compute(pay("150000", items), rules)
    assert r.insurance_relief == D("5000.00")
    assert r.paye == D("28526.85")
    assert r.net == D("108618.15")  # relief items never reduce net beyond PAYE


def test_reliefs_never_make_paye_negative(rules):
    items = (Item(kind="relief", code="INS", name="Insurance", amount=D("20000"),
                  relief_type="insurance"),)
    r = compute(pay("27000", items), rules)
    assert r.paye == D("0.00")


def test_secondary_ignores_insurance_relief(rules):
    items = (Item(kind="relief", code="INS", name="Insurance", amount=D("4000"),
                  relief_type="insurance"),)
    r = compute(pay("30000", items, secondary=True), rules)
    assert r.paye == D("9423.75")
    assert r.insurance_relief == D("0.00")


def test_taxable_earning_adds_to_all_bases(rules):
    r = compute(pay("25000", [earning("House allowance", "5000")]), rules)
    base = compute(pay("30000"), rules)
    assert (r.gross, r.nssf, r.shif, r.levy, r.paye, r.net) == (
        base.gross, base.nssf, base.shif, base.levy, base.paye, base.net)


def test_disabled_below_exemption_pays_no_paye(rules):
    assert compute(pay("100000", disabled=True), rules).paye == D("0.00")


def test_supplementary_floors_at_zero(rules):
    # Prior recorded more than the combined month now needs: this run never goes negative.
    prior = Prior(items=(), basic=D("30000"), paye=D("9999"), nssf=D("9999"), shif=D("9999"),
                  levy=D("9999"))
    r = compute(pay("0", [earning("Bonus", "100")], prior=prior), rules)
    assert (r.paye, r.nssf, r.shif, r.levy) == (D("0.00"),) * 4
    assert r.net == D("100.00")


def test_gross_up_cents_and_with_earnings(rules):
    target = D("50000.00")
    basic = gross_up(target, (), False, False, rules)
    assert basic == basic.quantize(D("0.01"))
    assert compute(pay(basic), rules).net >= target
    assert compute(pay(basic - D("0.01")), rules).net < target

    items = (earning("Mileage", "2000", taxable=False),)
    basic2 = gross_up(target, items, False, False, rules)
    assert compute(pay(basic2, items), rules).net >= target
    assert compute(pay(basic2 - D("0.01"), items), rules).net < target


def test_gross_up_with_prior(rules):
    prior = prior_from(pay("30000"), rules)
    basic = gross_up(D("6552.90"), (), False, False, rules, prior)
    assert basic == D("10000.00")


def test_prorate_rounds_half_up():
    assert prorate(D("100"), 1, 3) == D("33.33")
    assert prorate(D("0.05"), 1, 2) == D("0.03")
    assert prorate(D("30000"), 30, 30) == D("30000.00")
