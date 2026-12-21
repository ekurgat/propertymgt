"""The payslip calculator: Kenyan statutory deductions, PAYE and net pay.

Pure functions over Decimal values: no database, no web framework, never float. Every
statutory amount and PAYE is rounded half-up to the cent once, at the end of its own
formula; taxable pay is never rounded before PAYE is worked out on it.

Statutory bases (NSSF pensionable pay, SHIF, Housing Levy) are basic + taxable earnings.
Non-taxable earnings (reimbursements such as mileage) add to gross and net only.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:  # rules.py touches the DB layer; the calculator only needs the shape
    from app.payroll.rules import Rules

CENT = Decimal("0.01")
ZERO = Decimal("0")


def _r(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Item:
    kind: Literal["earning", "deduction", "relief"]
    code: str
    name: str
    amount: Decimal
    taxable: bool = True
    reduces_taxable: bool = False
    relief_type: Literal["insurance"] | None = None
    source: str = "manual"
    loan_id: int | None = None
    recurring_item_id: int | None = None


@dataclass(frozen=True)
class Prior:
    """What earlier approved runs of the same month already used."""
    items: tuple[Item, ...]
    basic: Decimal
    paye: Decimal
    nssf: Decimal
    shif: Decimal
    levy: Decimal


@dataclass(frozen=True)
class PayInput:
    basic: Decimal
    items: tuple[Item, ...]
    disabled: bool
    secondary: bool
    prior: Prior | None = None


@dataclass(frozen=True)
class PayResult:
    gross: Decimal
    taxable: Decimal
    nssf: Decimal
    shif: Decimal
    levy: Decimal
    paye: Decimal
    personal_relief: Decimal
    insurance_relief: Decimal
    employer_nssf: Decimal
    employer_levy: Decimal
    total_deductions: Decimal
    net: Decimal


def _band_tax(base: Decimal, rules: Rules) -> Decimal:
    """Unrounded tax on `base` across the graduated bands."""
    tax, lower = ZERO, ZERO
    for band in rules.bands:
        upper = base if band.upto is None else min(base, band.upto)
        if upper > lower:
            tax += (upper - lower) * band.rate
        if band.upto is None or base <= band.upto:
            break
        lower = band.upto
    return tax


def _nssf(pensionable: Decimal, rules: Rules) -> Decimal:
    tier1 = rules.nssf_rate * min(pensionable, rules.nssf_lel)
    tier2 = rules.nssf_rate * max(min(pensionable, rules.nssf_uel) - rules.nssf_lel, ZERO)
    return _r(tier1 + tier2)


def _single(basic: Decimal, items: tuple[Item, ...], disabled: bool, secondary: bool,
            rules: Rules) -> PayResult:
    """One month's payslip with no earlier run to account for."""
    taxable_earnings = sum((i.amount for i in items if i.kind == "earning" and i.taxable), ZERO)
    other_earnings = sum((i.amount for i in items if i.kind == "earning" and not i.taxable), ZERO)
    deductions = sum((i.amount for i in items if i.kind == "deduction"), ZERO)
    pension = sum((i.amount for i in items if i.kind == "deduction" and i.reduces_taxable), ZERO)
    premiums = sum((i.amount for i in items
                    if i.kind == "relief" and i.relief_type == "insurance"), ZERO)

    statutory_base = basic + taxable_earnings
    gross = statutory_base + other_earnings

    nssf = _nssf(statutory_base, rules)
    shif = max(_r(statutory_base * rules.shif_rate), rules.shif_min)
    if rules.shif_cap is not None:
        shif = min(shif, rules.shif_cap)
    shif = _r(shif)
    levy = _r(statutory_base * rules.levy_employee_rate)
    employer_levy = _r(statutory_base * rules.levy_employer_rate)

    taxable = statutory_base
    if rules.nssf_deductible:
        taxable -= nssf
    if rules.shif_deductible:
        taxable -= shif
    if rules.levy_deductible:
        taxable -= levy
    taxable -= min(pension, rules.pension_cap)

    base = max(taxable - rules.disability_exemption, ZERO) if disabled else taxable
    base = max(base, ZERO)

    if secondary:
        top_rate = rules.bands[-1].rate
        personal_relief = insurance_relief = ZERO
        paye = _r(base * top_rate)
    else:
        personal_relief = rules.personal_relief
        insurance_relief = min(_r(premiums * rules.insurance_relief_rate),
                               rules.insurance_relief_cap)
        paye = max(_r(_band_tax(base, rules) - personal_relief - insurance_relief), ZERO)

    total = nssf + shif + levy + paye + deductions
    return PayResult(
        gross=_r(gross), taxable=_r(taxable), nssf=nssf, shif=shif, levy=levy, paye=paye,
        personal_relief=_r(personal_relief), insurance_relief=_r(insurance_relief),
        employer_nssf=nssf, employer_levy=employer_levy, total_deductions=_r(total),
        net=_r(gross - total),
    )


def compute(inp: PayInput, rules: Rules) -> PayResult:
    if inp.prior is None:
        return _single(inp.basic, inp.items, inp.disabled, inp.secondary, rules)

    # Supplementary run: tax the whole month, then charge only what the earlier runs did not.
    p = inp.prior
    combined = _single(p.basic + inp.basic, p.items + inp.items, inp.disabled, inp.secondary,
                       rules)
    before = _single(p.basic, p.items, inp.disabled, inp.secondary, rules)

    def less(total: Decimal, used: Decimal) -> Decimal:
        return _r(max(total - used, ZERO))

    nssf = less(combined.nssf, p.nssf)
    shif = less(combined.shif, p.shif)
    levy = less(combined.levy, p.levy)
    paye = less(combined.paye, p.paye)
    own = _single(inp.basic, inp.items, inp.disabled, inp.secondary, rules)
    deductions = sum((i.amount for i in inp.items if i.kind == "deduction"), ZERO)
    total = _r(nssf + shif + levy + paye + deductions)
    return PayResult(
        gross=own.gross,
        taxable=less(combined.taxable, before.taxable),
        nssf=nssf, shif=shif, levy=levy, paye=paye,
        personal_relief=less(combined.personal_relief, before.personal_relief),
        insurance_relief=less(combined.insurance_relief, before.insurance_relief),
        employer_nssf=less(combined.employer_nssf, before.employer_nssf),
        employer_levy=less(combined.employer_levy, before.employer_levy),
        total_deductions=total,
        net=_r(own.gross - total),
    )


def gross_up(target_net: Decimal, items: tuple[Item, ...], disabled: bool, secondary: bool,
             rules: Rules, prior: Prior | None = None) -> Decimal:
    """The lowest basic (to the cent) whose net pay reaches `target_net`."""
    def net_at(cents: int) -> Decimal:
        return compute(PayInput(Decimal(cents) / 100, items, disabled, secondary, prior),
                       rules).net

    target = _r(target_net)
    # Search basic in whole cents over [0, 3 x target + 1,000,000]; net rises with basic.
    lo, hi = 0, int((3 * target + 1_000_000) * 100)
    if net_at(lo) >= target:
        return _r(ZERO)
    if net_at(hi) < target:
        raise ValueError("target net pay is out of reach")
    while hi - lo > 1:  # invariant: net(lo) < target <= net(hi); halves each pass
        mid = (lo + hi) // 2
        if net_at(mid) >= target:
            hi = mid
        else:
            lo = mid
    return _r(Decimal(hi) / 100)


def prorate(amount: Decimal, days_worked: int, days_in_month: int) -> Decimal:
    return _r(amount * days_worked / days_in_month)
