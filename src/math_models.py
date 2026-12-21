"""
math_models.py - every number a Reel speaks or draws is calculated here.

Rules this file keeps:
  * Pure, deterministic Python. No randomness, no network, no LLM.
  * Inputs come from data/topics.json; outputs are `Fact`s with a fixed display string.
  * Scripts never contain literal numbers: they contain {{fact_key}} placeholders that
    src/script_engine.py fills from the facts below, then verifies (number guard).

Each model returns a `ModelResult`:
  facts        key -> Fact(value, display, label)
  scenes       chart / spreadsheet specs the renderer draws (values referenced by fact key)
  story/hooks  the built-in script and five hook candidates, attached from src/stories.py
               (copy lives there; this file is only math)
  assumptions  plain-English inputs, printed in the caption and on the final frame
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

# --------------------------------------------------------------------------- formatting


def _round(v: float, places: int = 0) -> Decimal:
    q = Decimal(1).scaleb(-places)
    return Decimal(repr(v)).quantize(q, rounding=ROUND_HALF_UP)


def money(v: float, cents: bool = False) -> str:
    d = _round(abs(v), 2 if cents else 0)
    s = f"${d:,.2f}" if cents else f"${d:,.0f}"
    return ("-" + s) if v < 0 and d != 0 else s


def pct(frac: float, places: int = 2) -> str:
    """0.065 -> '6.5%'; trailing zeros dropped."""
    d = _round(frac * 100, places).normalize()
    s = format(d, "f")
    return f"{s}%"


def integer(v: float) -> str:
    return f"{_round(v, 0):,.0f}"


def mult(v: float) -> str:
    return f"{_round(v, 1).normalize():f}x"


@dataclass
class Fact:
    key: str
    value: float
    display: str
    label: str
    formula: str = ""          # spreadsheet formula shown in the formula bar

    def as_dict(self):
        return {"key": self.key, "value": self.value, "display": self.display,
                "label": self.label, "formula": self.formula}


@dataclass
class ModelResult:
    model: str
    facts: dict
    scenes: dict
    story: list
    hooks: list
    assumptions: list
    headline_keys: list = field(default_factory=list)

    def fact(self, key):
        return self.facts[key]

    def as_dict(self):
        return {
            "model": self.model,
            "facts": {k: f.as_dict() for k, f in self.facts.items()},
            "scenes": self.scenes,
            "story": self.story,
            "hooks": self.hooks,
            "assumptions": self.assumptions,
            "headline_keys": self.headline_keys,
        }


class Facts(dict):
    """dict of Fact with small helpers for building them."""

    def add(self, key, value, kind, label, formula=""):
        disp = {
            "money": lambda v: money(v),
            "cents": lambda v: money(v, cents=True),
            "pct": lambda v: pct(v),
            "int": lambda v: integer(v),
            "mult": lambda v: mult(v),
        }[kind](value)
        self[key] = Fact(key, float(value), disp, label, formula)
        return self[key]


# --------------------------------------------------------------------------- core math


def pmt(principal: float, annual_rate: float, n_months: int) -> float:
    """Level monthly payment (same as spreadsheet =PMT(rate/12, n, -principal))."""
    r = annual_rate / 12
    if r == 0:
        return principal / n_months
    return principal * r / (1 - (1 + r) ** -n_months)


def amortize(principal, annual_rate, n_months, payment=None, extra=None, max_months=1200):
    """Month-by-month schedule. `extra(month)` returns extra principal for that month.

    Returns a list of dicts: month, payment, interest, principal, extra, balance.
    """
    r = annual_rate / 12
    pay = payment if payment is not None else pmt(principal, annual_rate, n_months)
    bal = principal
    rows = []
    m = 0
    while bal > 1e-9 and m < max_months:
        m += 1
        interest = bal * r
        princ = min(pay - interest, bal)
        bal -= princ
        ex = min(extra(m) if extra else 0.0, bal)
        bal -= ex
        rows.append({"month": m, "payment": princ + interest, "interest": interest,
                     "principal": princ, "extra": ex, "balance": max(bal, 0.0)})
    return rows


def total_interest(rows):
    return sum(r["interest"] for r in rows)


def fv_monthly(monthly: float, annual_rate: float, months: int, start: float = 0.0) -> float:
    """Future value of `start` plus `monthly` deposits at month end, compounded monthly."""
    r = annual_rate / 12
    if r == 0:
        return start + monthly * months
    g = (1 + r) ** months
    return start * g + monthly * (g - 1) / r


def yearly_balances(monthly, annual_rate, years, start=0.0, from_year=0):
    pts = [[from_year, start]]
    for y in range(1, years + 1):
        pts.append([from_year + y, fv_monthly(monthly, annual_rate, 12 * y, start)])
    return pts


def card_payoff(balance, apr, payment_fn, max_months=1200):
    """Simulate a revolving balance. payment_fn(balance, interest) -> payment."""
    r = apr / 12
    bal, months, interest_total = balance, 0, 0.0
    path = [[0, balance]]
    while bal > 0.005 and months < max_months:
        months += 1
        interest = bal * r
        pay = min(payment_fn(bal, interest), bal + interest)
        bal = bal + interest - pay
        interest_total += interest
        path.append([months, max(bal, 0.0)])
    return months, interest_total, path


def se_tax(net_profit: float) -> float:
    """Self-employment tax: 15.3% on 92.35% of net profit (below the Social Security
    wage base; the topics keep incomes under it)."""
    return net_profit * 0.9235 * 0.153


def thin(points, keep=40):
    """Downsample a long path for the chart (exact values kept at both ends)."""
    if len(points) <= keep:
        return points
    step = (len(points) - 1) / (keep - 1)
    out = [points[round(i * step)] for i in range(keep)]
    out[-1] = points[-1]
    return out


# --------------------------------------------------------------------------- models
# Each model takes the topic's `params` dict and returns a ModelResult.


def rent_vs_buy(p):
    f = Facts()
    price, down_pct, rate, years = p["price"], p["down_pct"], p["rate"], p["years"]
    loan = price * (1 - down_pct)
    n = years * 12
    pi = pmt(loan, rate, n)
    sched = amortize(loan, rate, n)
    tax_m = price * p["property_tax_rate"] / 12
    ins_m = p["insurance_annual"] / 12
    pmi_m = loan * p["pmi_rate"] / 12 if down_pct < 0.2 else 0.0
    maint_m = price * p["maintenance_rate"] / 12
    hoa_m = p.get("hoa_monthly", 0.0)
    total = pi + tax_m + ins_m + pmi_m + maint_m + hoa_m
    m1_interest = sched[0]["interest"]
    m1_principal = sched[0]["principal"]
    unrecoverable = total - m1_principal
    rent = p["rent"]
    f.add("price", price, "money", "Home price")
    f.add("down_pct", down_pct, "pct", "Down payment")
    f.add("down", price * down_pct, "money", "Down payment ($)", "={price}*{down_pct}")
    f.add("loan", loan, "money", "Loan amount", "={price}-{down}")
    f.add("rate", rate, "pct", "Example rate")
    f.add("years", years, "int", "Term (years)")
    f.add("pi", pi, "money", "Principal + interest", "=PMT({rate}/12,{years}*12,-{loan})")
    f.add("tax_m", tax_m, "money", "Property tax / mo", f"={{price}}*{p['property_tax_rate']}/12")
    f.add("ins_m", ins_m, "money", "Insurance / mo", f"={p['insurance_annual']}/12")
    f.add("pmi_m", pmi_m, "money", "PMI / mo", f"={{loan}}*{p['pmi_rate']}/12")
    f.add("maint_m", maint_m, "money", "Maintenance / mo", f"={{price}}*{p['maintenance_rate']}/12")
    if hoa_m:
        f.add("hoa_m", hoa_m, "money", "HOA / mo")
    f.add("total", total, "money", "All-in monthly cost", "=SUM({pi}:{maint_m})")
    f.add("m1_interest", m1_interest, "money", "Month-1 interest", "={loan}*{rate}/12")
    f.add("m1_principal", m1_principal, "money", "Month-1 equity built", "={pi}-{m1_interest}")
    f.add("unrecoverable", unrecoverable, "money", "Cost you don't get back", "={total}-{m1_principal}")
    f.add("rent", rent, "money", "Example rent")
    f.add("gap", unrecoverable - rent, "money", "Owner cost above rent", "={unrecoverable}-{rent}")
    f.add("gap_year", (unrecoverable - rent) * 12, "money", "Gap per year", "={gap}*12")
    rows = ["price", "down", "loan", "rate", "pi", "tax_m", "ins_m"]
    rows += ["pmi_m"] if pmi_m else []
    rows += ["hoa_m"] if hoa_m else []
    rows += ["maint_m", "total"]
    scenes = {
        "sheet": {"type": "sheet", "title": "Monthly cost of owning", "rows": rows},
        "split": {"type": "bars", "title": "Month 1: where the money goes",
                  "items": ["m1_principal", "unrecoverable", "rent"]},
        "gap": {"type": "big", "title": "Owning costs more than renting by", "key": "gap",
                "sub_key": "gap_year", "sub": "per year"},
    }
    assumptions = [f"Home price {money(price)}, {pct(down_pct)} down, {pct(rate)} {years}-year fixed (example rate)",
                   f"Property tax {pct(p['property_tax_rate'])}/yr, insurance {money(p['insurance_annual'])}/yr, "
                   f"maintenance {pct(p['maintenance_rate'])}/yr of price"
                   + (f", PMI {pct(p['pmi_rate'])}/yr of loan" if pmi_m else "")
                   + (f", HOA {money(hoa_m)}/mo" if hoa_m else ""),
                   f"Comparison rent {money(rent)}/mo; ignores tax deductions, appreciation and investment returns"]
    return ModelResult("rent_vs_buy", f, scenes, [], [], assumptions, ["total", "pi"])


def extra_principal_timing(p):
    f = Facts()
    loan, rate, years, extra = p["loan"], p["rate"], p["years"], p["extra"]
    ya, yb = p["year_a"], p["year_b"]
    n = years * 12
    base = amortize(loan, rate, n)
    base_int = total_interest(base)

    def in_year(y):
        return lambda m: extra if (y - 1) * 12 < m <= y * 12 else 0.0

    a = amortize(loan, rate, n, extra=in_year(ya))
    b = amortize(loan, rate, n, extra=in_year(yb))
    save_a = base_int - total_interest(a)
    save_b = base_int - total_interest(b)
    f.add("loan", loan, "money", "Loan")
    f.add("rate", rate, "pct", "Example rate")
    f.add("years", years, "int", "Term (years)")
    f.add("pi", pmt(loan, rate, n), "money", "Monthly P&I", "=PMT({rate}/12,{years}*12,-{loan})")
    f.add("extra", extra, "money", "Extra per month")
    f.add("extra_total", extra * 12, "money", "Extra paid (12 months)", "={extra}*12")
    f.add("year_a", ya, "int", "Early year")
    f.add("year_b", yb, "int", "Later year")
    f.add("save_a", save_a, "money", f"Interest saved (Year {ya})")
    f.add("save_b", save_b, "money", f"Interest saved (Year {yb})")
    f.add("ratio", save_a / save_b, "mult", "Early vs later")
    f.add("diff", save_a - save_b, "money", "Difference", "={save_a}-{save_b}")
    f.add("months_a", len(base) - len(a), "int", f"Months cut (Year {ya})")
    f.add("months_b", len(base) - len(b), "int", f"Months cut (Year {yb})")
    f.add("m1_interest", base[0]["interest"], "money", "Month-1 interest")
    f.add("m1_principal", base[0]["principal"], "money", "Month-1 principal")
    f.add("base_int", base_int, "money", "Total interest, no extra")
    bal = [[r["month"] / 12, r["interest"]] for r in base]
    princ = [[r["month"] / 12, r["principal"]] for r in base]
    scenes = {
        "sheet": {"type": "sheet", "title": "Same extra, different year",
                  "rows": ["loan", "rate", "pi", "extra_total", "save_a", "save_b", "ratio"]},
        "split": {"type": "line", "title": "Each payment: interest vs principal", "x_label": "Year",
                  "y_fmt": "money",
                  "series": [{"name": "Interest", "points": thin(bal, 60)},
                             {"name": "Principal", "points": thin(princ, 60)}]},
        "bars": {"type": "bars", "title": "Interest saved by the same extra",
                 "items": ["save_a", "save_b"]},
        "big": {"type": "big", "title": "Same money, early", "key": "ratio", "sub": "the savings"},
    }
    assumptions = [f"{money(loan)} loan, {pct(rate)} {years}-year fixed (example rate)",
                   f"{money(extra)}/mo extra principal for 12 months, in year {ya} vs year {yb}",
                   "Interest saved compared with no extra payments; ignores taxes and opportunity cost"]
    return ModelResult("extra_principal_timing", f, scenes, [], [], assumptions, ["save_a", "save_b"])


def freelance_tax_buckets(p):
    f = Facts()
    gross_m = p["monthly_revenue"]
    expense_rate = p["expense_rate"]
    fed, state = p["federal_effective_rate"], p["state_rate"]
    profit_m = gross_m * (1 - expense_rate)
    se_m = se_tax(profit_m * 12) / 12
    # simplified: income tax on profit minus half SE tax (the deduction)
    income_m = (profit_m - se_m / 2) * (fed + state)
    tax_m = se_m + income_m
    set_aside = tax_m / gross_m
    deposit = p["example_deposit"]
    f.add("gross_m", gross_m, "money", "Monthly revenue")
    f.add("expense_rate", expense_rate, "pct", "Business expenses")
    f.add("expenses_m", gross_m * expense_rate, "money", "Operating bucket / mo", "={gross_m}*{expense_rate}")
    f.add("profit_m", profit_m, "money", "Net profit / mo", "={gross_m}-{expenses_m}")
    f.add("se_m", se_m, "money", "Self-employment tax / mo", "={profit_m}*92.35%*15.3%")
    f.add("fed", fed, "pct", "Example federal effective rate")
    f.add("state", state, "pct", "Example state rate")
    f.add("income_m", income_m, "money", "Income tax / mo", "=({profit_m}-{se_m}/2)*({fed}+{state})")
    f.add("tax_m", tax_m, "money", "Tax bucket / mo", "={se_m}+{income_m}")
    f.add("set_aside", set_aside, "pct", "Set aside per deposit", "={tax_m}/{gross_m}")
    f.add("pay_m", gross_m - gross_m * expense_rate - tax_m, "money", "Pay-yourself bucket / mo",
          "={gross_m}-{expenses_m}-{tax_m}")
    f.add("quarterly", tax_m * 3, "money", "Quarterly estimate", "={tax_m}*3")
    f.add("deposit", deposit, "money", "Example client payment")
    f.add("dep_ops", deposit * expense_rate, "money", "To operating")
    f.add("dep_tax", deposit * set_aside, "money", "To tax")
    f.add("dep_pay", deposit - deposit * expense_rate - deposit * set_aside, "money", "To pay")
    f.add("se_rate", 0.153, "pct", "SE tax rate")
    scenes = {
        "sheet": {"type": "sheet", "title": "Monthly tax math",
                  "rows": ["gross_m", "expenses_m", "profit_m", "se_m", "income_m", "tax_m",
                           "set_aside", "quarterly"]},
        "waterfall": {"type": "waterfall", "title": "One client payment, three accounts",
                      "start_key": "deposit", "steps": ["dep_ops", "dep_tax"], "end_key": "dep_pay"},
        "big": {"type": "big", "title": "Move this % of every deposit to tax", "key": "set_aside",
                "sub_key": "quarterly", "sub": "per quarter"},
    }
    assumptions = [f"{money(gross_m)}/mo revenue, {pct(expense_rate)} business expenses",
                   f"SE tax 15.3% on 92.35% of profit; example {pct(fed)} federal effective + {pct(state)} state",
                   "Simplified estimate: ignores QBI deduction, credits and the Social Security wage cap"]
    return ModelResult("freelance_tax_buckets", f, scenes, [], [], assumptions, ["set_aside", "tax_m"])


def match_vs_debt(p):
    f = Facts()
    budget, salary = p["monthly_budget"], p["salary"]
    match_rate, match_cap = p["match_rate"], p["match_cap"]
    apr, balance, minimum = p["card_apr"], p["card_balance"], p["card_min"]
    months = 12
    match_contrib = min(budget - minimum, salary * match_cap / 12)
    match_m = match_contrib * match_rate
    # Plan A: capture the match, rest to card. Plan B: everything to the card.
    def run(card_pay):
        bal, interest = balance, 0.0
        for _ in range(months):
            i = bal * apr / 12
            interest += i
            bal = max(bal + i - card_pay, 0.0)
        return bal, interest
    a_bal, a_int = run(budget - match_contrib)
    b_bal, b_int = run(budget)
    a_k = match_contrib * months + match_m * months
    a_net = a_k - a_bal
    b_net = -b_bal
    f.add("budget", budget, "money", "Monthly money to place")
    f.add("salary", salary, "money", "Salary")
    f.add("match_rate", match_rate, "pct", "Employer match")
    f.add("match_cap", match_cap, "pct", "Match up to (of salary)")
    f.add("contrib", match_contrib, "money", "401(k) to get full match / mo", f"=MIN({{budget}}-{minimum},{{salary}}*{{match_cap}}/12)")
    f.add("match_m", match_m, "money", "Free match / mo", "={contrib}*{match_rate}")
    f.add("match_y", match_m * months, "money", "Match in 12 months", "={match_m}*12")
    f.add("apr", apr, "pct", "Card APR")
    f.add("balance", balance, "money", "Card balance")
    f.add("a_int", a_int, "money", "Card interest (plan A)")
    f.add("b_int", b_int, "money", "Card interest (plan B)")
    f.add("extra_int", a_int - b_int, "money", "Extra interest from taking match", "={a_int}-{b_int}")
    f.add("a_net", a_net, "money", "Net worth after 12 mo (match first)")
    f.add("b_net", b_net, "money", "Net worth after 12 mo (card only)")
    f.add("net_gap", a_net - b_net, "money", "Ahead by", "={a_net}-{b_net}")
    f.add("months", months, "int", "Months")
    scenes = {
        "sheet": {"type": "sheet", "title": "Same money, two plans",
                  "rows": ["budget", "contrib", "match_m", "match_y", "apr", "a_int", "b_int", "extra_int"]},
        "bars": {"type": "bars", "title": "Net position after 12 months",
                 "items": ["b_net", "a_net"]},
        "big": {"type": "big", "title": "Match first puts you ahead by", "key": "net_gap"},
    }
    assumptions = [f"{money(budget)}/mo to place; {money(balance)} card at {pct(apr)} APR, {money(minimum)} minimum",
                   f"Employer matches {pct(match_rate)} up to {pct(match_cap)} of a {money(salary)} salary",
                   "12-month view, 401(k) shown at contribution value (no market return), before tax effects and vesting"]
    return ModelResult("match_vs_debt", f, scenes, [], [], assumptions, ["net_gap"])


def compound_start_age(p):
    f = Facts()
    ma, mb = p["monthly_a"], p["monthly_b"]
    aa, ab, end, r = p["age_a"], p["age_b"], p["end_age"], p["rate"]
    fa = fv_monthly(ma, r, (end - aa) * 12)
    fb = fv_monthly(mb, r, (end - ab) * 12)
    ca, cb = ma * 12 * (end - aa), mb * 12 * (end - ab)
    f.add("monthly_a", ma, "money", f"Monthly from {aa}")
    f.add("monthly_b", mb, "money", f"Monthly from {ab}")
    f.add("age_a", aa, "int", "Early start age")
    f.add("age_b", ab, "int", "Late start age")
    f.add("end_age", end, "int", "Ends at age")
    f.add("rate", r, "pct", "Example annual return")
    f.add("contrib_a", ca, "money", f"Put in (from {aa})", "={monthly_a}*12*({end_age}-{age_a})")
    f.add("contrib_b", cb, "money", f"Put in (from {ab})", "={monthly_b}*12*({end_age}-{age_b})")
    f.add("fv_a", fa, "money", f"Balance at {end} (from {aa})", "=FV({rate}/12,({end_age}-{age_a})*12,-{monthly_a})")
    f.add("fv_b", fb, "money", f"Balance at {end} (from {ab})", "=FV({rate}/12,({end_age}-{age_b})*12,-{monthly_b})")
    f.add("gap", fa - fb, "money", "Difference", "={fv_a}-{fv_b}")
    f.add("growth_a", fa - ca, "money", f"Growth (from {aa})", "={fv_a}-{contrib_a}")
    f.add("wait", ab - aa, "int", "Years waited")
    scenes = {
        "sheet": {"type": "sheet", "title": "Two start ages",
                  "rows": ["rate", "monthly_a", "contrib_a", "fv_a", "monthly_b", "contrib_b", "fv_b", "gap"]},
        "line": {"type": "line", "title": f"Balance by age (example {pct(r)} return)", "x_label": "Age",
                 "y_fmt": "money",
                 "series": [{"name": f"Start at {aa}", "points": yearly_balances(ma, r, end - aa, 0, aa)},
                            {"name": f"Start at {ab}", "points": yearly_balances(mb, r, end - ab, 0, ab)}]},
        "big": {"type": "big", "title": f"Gap at {end}", "key": "gap"},
    }
    same = ma == mb
    assumptions = [f"Example {pct(r)} annual return, compounded monthly; not a prediction",
                   f"{money(ma)}/mo from age {aa} vs {money(mb)}/mo from age {ab}, both to age {end}",
                   "Before taxes, fees and inflation"]
    return ModelResult("compound_start_age", f, scenes, [], [], assumptions, ["gap"])


def mortgage_term_compare(p):
    f = Facts()
    loan, r15, r30 = p["loan"], p["rate_15"], p["rate_30"]
    p15, p30 = pmt(loan, r15, 180), pmt(loan, r30, 360)
    i15, i30 = p15 * 180 - loan, p30 * 360 - loan
    f.add("loan", loan, "money", "Loan")
    f.add("rate_15", r15, "pct", "Example 15-year rate")
    f.add("rate_30", r30, "pct", "Example 30-year rate")
    f.add("pay_15", p15, "money", "15-year payment", "=PMT({rate_15}/12,180,-{loan})")
    f.add("pay_30", p30, "money", "30-year payment", "=PMT({rate_30}/12,360,-{loan})")
    f.add("pay_gap", p15 - p30, "money", "Extra per month", "={pay_15}-{pay_30}")
    f.add("int_15", i15, "money", "Total interest, 15-year", "={pay_15}*180-{loan}")
    f.add("int_30", i30, "money", "Total interest, 30-year", "={pay_30}*360-{loan}")
    f.add("int_gap", i30 - i15, "money", "Interest saved", "={int_30}-{int_15}")
    f.add("t15", 15, "int", "Years")
    f.add("t30", 30, "int", "Years")
    f.add("ratio", i30 / i15, "mult", "Interest multiple")
    s15 = amortize(loan, r15, 180)
    s30 = amortize(loan, r30, 360)
    scenes = {
        "sheet": {"type": "sheet", "title": "Same loan, two terms",
                  "rows": ["loan", "rate_15", "pay_15", "int_15", "rate_30", "pay_30", "int_30", "int_gap"]},
        "line": {"type": "line", "title": "Balance over time", "x_label": "Year", "y_fmt": "money",
                 "series": [{"name": "30-year", "points": thin([[0, loan]] + [[r["month"] / 12, r["balance"]] for r in s30], 61)},
                            {"name": "15-year", "points": thin([[0, loan]] + [[r["month"] / 12, r["balance"]] for r in s15], 46)}]},
        "bars": {"type": "bars", "title": "Total interest paid", "items": ["int_30", "int_15"]},
        "big": {"type": "big", "title": "Interest the 30-year adds", "key": "int_gap"},
    }
    assumptions = [f"{money(loan)} loan; example rates {pct(r15)} (15-yr) and {pct(r30)} (30-yr)",
                   "Fixed rate, no extra payments; ignores taxes, inflation and investing the difference"]
    return ModelResult("mortgage_term_compare", f, scenes, [], [], assumptions, ["int_gap"])


def pmi_down_payment(p):
    f = Facts()
    price, rate, da, db, pmi_rate = p["price"], p["rate"], p["down_low"], p["down_high"], p["pmi_rate"]
    la, lb = price * (1 - da), price * (1 - db)
    pa, pb = pmt(la, rate, 360), pmt(lb, rate, 360)
    pmi_m = la * pmi_rate / 12
    sched = amortize(la, rate, 360)
    # PMI drops automatically at 78% of original value
    months_pmi = next(r["month"] for r in sched if r["balance"] <= price * 0.78)
    pmi_total = pmi_m * months_pmi
    f.add("price", price, "money", "Price")
    f.add("rate", rate, "pct", "Example rate")
    f.add("down_low", da, "pct", "Low down payment")
    f.add("down_high", db, "pct", "Standard down payment")
    f.add("cash_low", price * da, "money", "Cash down (low)")
    f.add("cash_high", price * db, "money", "Cash down (20%)")
    f.add("cash_gap", price * (db - da), "money", "Extra cash needed", "={cash_high}-{cash_low}")
    f.add("pay_low", pa + pmi_m, "money", "Monthly incl. PMI (low down)")
    f.add("pay_high", pb, "money", "Monthly (20% down)")
    f.add("pmi_m", pmi_m, "money", "PMI / mo", f"=({{price}}-{{cash_low}})*{pmi_rate}/12")
    f.add("pmi_years", months_pmi / 12, "int", "Years until PMI drops")
    f.add("pmi_total", pmi_total, "money", "Total PMI paid")
    f.add("int_gap", total_interest(sched) - (pb * 360 - lb), "money", "Extra interest (lower down)")
    f.add("all_extra", pmi_total + total_interest(sched) - (pb * 360 - lb), "money", "PMI + extra interest")
    f.add("month_gap", pa + pmi_m - pb, "money", "Monthly difference")
    scenes = {
        "sheet": {"type": "sheet", "title": "Down payment comparison",
                  "rows": ["price", "cash_low", "pay_low", "pmi_m", "cash_high", "pay_high", "pmi_years", "pmi_total"]},
        "bars": {"type": "bars", "title": "Extra cost of the smaller down payment",
                 "items": ["pmi_total", "int_gap", "all_extra"]},
        "big": {"type": "big", "title": "Paid for the smaller down payment", "key": "all_extra",
                "sub_key": "cash_gap", "sub": "less cash at closing"},
    }
    assumptions = [f"{money(price)} home, {pct(rate)} 30-year fixed (example rate)",
                   f"PMI {pct(pmi_rate)}/yr of loan, removed at 78% of original value; no extra payments",
                   "Ignores investing the cash difference and home price changes"]
    return ModelResult("pmi_down_payment", f, scenes, [], [], assumptions, ["all_extra"])


def points_breakeven(p):
    f = Facts()
    loan, rate, pts, cut = p["loan"], p["rate"], p["points"], p["rate_cut_per_point"]
    new_rate = rate - pts * cut
    cost = loan * 0.01 * pts
    p0, p1 = pmt(loan, rate, 360), pmt(loan, new_rate, 360)
    save = p0 - p1
    be = math.ceil(cost / save)
    f.add("loan", loan, "money", "Loan")
    f.add("points", pts, "int", "Points bought")
    f.add("cost", cost, "money", "Upfront cost", "={loan}*1%*{points}")
    f.add("rate", rate, "pct", "Example rate, no points")
    f.add("new_rate", new_rate, "pct", "Rate with points")
    f.add("pay0", p0, "money", "Payment, no points", "=PMT({rate}/12,360,-{loan})")
    f.add("pay1", p1, "money", "Payment with points", "=PMT({new_rate}/12,360,-{loan})")
    f.add("save", save, "money", "Monthly savings", "={pay0}-{pay1}")
    f.add("be_months", be, "int", "Break-even month", "=ROUNDUP({cost}/{save},0)")
    f.add("be_years", be / 12, "int", "Break-even years")
    f.add("save_30", save * 360 - cost, "money", "Net if you keep it 30 years")
    f.add("stay", p["typical_stay_years"], "int", "Example years before selling/refi")
    f.add("stay_net", save * p["typical_stay_years"] * 12 - cost, "money", "Net at that point")
    f.add("stay_gap", abs(save * p["typical_stay_years"] * 12 - cost), "money", "Distance from break-even")
    cum = [[m / 12, save * m - cost] for m in range(0, 361, 6)]
    scenes = {
        "sheet": {"type": "sheet", "title": "Buying points",
                  "rows": ["loan", "cost", "rate", "new_rate", "pay0", "pay1", "save", "be_months"]},
        "line": {"type": "line", "title": "Cumulative result of buying points", "x_label": "Year",
                 "y_fmt": "money", "zero_line": True,
                 "series": [{"name": "Net savings", "points": cum}]},
        "big": {"type": "big", "title": "Break-even month", "key": "be_months"},
    }
    assumptions = [f"{money(loan)} loan, example {pct(rate)} 30-year; {pts} point = {pct(cut*pts)} rate cut",
                   "Point priced at 1% of loan; ignores taxes and investing the upfront cash"]
    return ModelResult("points_breakeven", f, scenes, [], [], assumptions, ["be_months"])


def cc_min_payment(p):
    f = Facts()
    bal, apr, min_pct, floor, fixed = p["balance"], p["apr"], p["min_pct"], p["min_floor"], p["fixed_payment"]
    # common minimum: interest + 1% of balance, with a floor
    m_months, m_int, m_path = card_payoff(bal, apr, lambda b, i: max(i + b * min_pct, floor))
    x_months, x_int, x_path = card_payoff(bal, apr, lambda b, i: fixed)
    first_min = max(bal * apr / 12 + bal * min_pct, floor)
    f.add("balance", bal, "money", "Balance")
    f.add("apr", apr, "pct", "APR")
    f.add("first_min", first_min, "money", "First minimum payment", f"=MAX({{first_int}}+{{balance}}*{min_pct},{floor})")
    f.add("min_months", m_months, "int", "Months on minimums")
    f.add("min_years", m_months / 12, "int", "Years on minimums")
    f.add("min_int", m_int, "money", "Interest on minimums")
    f.add("fixed", fixed, "money", "Fixed payment")
    f.add("fixed_months", x_months, "int", "Months at fixed payment")
    f.add("fixed_int", x_int, "money", "Interest at fixed payment")
    f.add("int_saved", m_int - x_int, "money", "Interest saved", "={min_int}-{fixed_int}")
    f.add("first_int", bal * apr / 12, "money", "First month interest", "={balance}*{apr}/12")
    scenes = {
        "sheet": {"type": "sheet", "title": "Minimum vs fixed payment",
                  "rows": ["balance", "apr", "first_int", "first_min", "min_months", "min_int",
                           "fixed", "fixed_months", "fixed_int"]},
        "line": {"type": "line", "title": "Balance over time", "x_label": "Month", "y_fmt": "money",
                 "series": [{"name": "Minimums", "points": thin(m_path, 60)},
                            {"name": f"{money(fixed)} fixed", "points": thin(x_path, 40)}]},
        "big": {"type": "big", "title": "Interest saved by a fixed payment", "key": "int_saved"},
    }
    assumptions = [f"{money(bal)} balance at {pct(apr)} APR, no new charges",
                   f"Minimum = interest + {pct(min_pct)} of balance (floor {money(floor)}); issuers vary"]
    return ModelResult("cc_min_payment", f, scenes, [], [], assumptions, ["min_months", "min_int"])


def _payoff_plan(debts, budget, order_key):
    debts = [dict(d) for d in debts]
    month, interest, first_done = 0, 0.0, None
    while any(d["balance"] > 0.005 for d in debts) and month < 1200:
        month += 1
        for d in debts:
            if d["balance"] > 0:
                i = d["balance"] * d["apr"] / 12
                d["balance"] += i
                interest += i
        avail = budget
        active = [d for d in debts if d["balance"] > 0.005]
        for d in active:
            pay = min(d["min"], d["balance"])
            d["balance"] -= pay
            avail -= pay
        for d in sorted([d for d in debts if d["balance"] > 0.005], key=order_key):
            pay = min(avail, d["balance"])
            d["balance"] -= pay
            avail -= pay
            if avail <= 0:
                break
        if first_done is None and any(d["balance"] <= 0.005 for d in debts):
            first_done = month
    return month, interest, first_done


def avalanche_vs_snowball(p):
    f = Facts()
    debts, budget = p["debts"], p["monthly_budget"]
    av_m, av_i, av_first = _payoff_plan(debts, budget, lambda d: -d["apr"])
    sn_m, sn_i, sn_first = _payoff_plan(debts, budget, lambda d: d["balance"])
    total = sum(d["balance"] for d in debts)
    f.add("total", total, "money", "Total debt")
    f.add("count", len(debts), "int", "Debts")
    f.add("budget", budget, "money", "Monthly budget")
    for i, d in enumerate(debts, 1):
        f.add(f"d{i}_bal", d["balance"], "money", f"{d['name']} balance")
        f.add(f"d{i}_apr", d["apr"], "pct", f"{d['name']} APR")
    f.add("av_months", av_m, "int", "Avalanche months")
    f.add("av_int", av_i, "money", "Avalanche interest")
    f.add("sn_months", sn_m, "int", "Snowball months")
    f.add("sn_int", sn_i, "money", "Snowball interest")
    f.add("int_gap", sn_i - av_i, "money", "Avalanche saves", "={sn_int}-{av_int}")
    f.add("sn_first", sn_first, "int", "Snowball first win (month)")
    f.add("av_first", av_first, "int", "Avalanche first win (month)")
    rows = ["total", "budget"] + [k for i in range(1, len(debts) + 1) for k in (f"d{i}_bal", f"d{i}_apr")]
    scenes = {
        "sheet": {"type": "sheet", "title": "The debts", "rows": rows},
        "bars": {"type": "bars", "title": "Total interest paid", "items": ["sn_int", "av_int"]},
        "big": {"type": "big", "title": "Avalanche saves", "key": "int_gap"},
    }
    assumptions = [", ".join(f"{d['name']} {money(d['balance'])} at {pct(d['apr'])}" for d in debts),
                   f"{money(budget)}/mo total, minimums first, no new charges"]
    return ModelResult("avalanche_vs_snowball", f, scenes, [], [], assumptions, ["int_gap"])


def freelance_rate(p):
    f = Facts()
    salary, benefits = p["salary"], p["benefits_value"]
    hours, overhead = p["billable_hours"], p["overhead_annual"]
    extra_fica = se_tax(salary) - salary * 0.0765   # the employer half you now pay yourself
    needed = salary + benefits + overhead + extra_fica
    naive = salary / 2080
    rate = needed / hours
    f.add("salary", salary, "money", "Salary to match")
    f.add("naive", naive, "cents", "Salary / 2,080 hours", "={salary}/2080")
    f.add("benefits", benefits, "money", "Benefits to replace")
    f.add("extra_fica", extra_fica, "money", "Employer half of payroll tax")
    f.add("overhead", overhead, "money", "Software, gear, insurance")
    f.add("needed", needed, "money", "Revenue needed", "={salary}+{benefits}+{extra_fica}+{overhead}")
    f.add("hours", hours, "int", "Billable hours / year")
    f.add("rate", rate, "cents", "Hourly rate needed", "={needed}/{hours}")
    f.add("std_hours", 2080, "int", "Full-time hours")
    f.add("ratio", rate / naive, "mult", "vs naive rate")
    scenes = {
        "sheet": {"type": "sheet", "title": "Salary to hourly rate",
                  "rows": ["salary", "naive", "benefits", "extra_fica", "overhead", "needed", "hours", "rate"]},
        "waterfall": {"type": "waterfall", "title": "Revenue needed", "start_key": "salary",
                      "steps": ["benefits", "extra_fica", "overhead"], "end_key": "needed", "direction": 1},
        "big": {"type": "big", "title": "Hourly rate that matches the salary", "key": "rate",
                "sub_key": "naive", "sub": "not"},
    }
    assumptions = [f"Matching a {money(salary)} W-2 salary; {money(benefits)} benefits, {money(overhead)} overhead (examples)",
                   f"{hours} billable hours/yr; extra payroll tax = SE tax minus the employee's 7.65%",
                   "Before income tax; ignores paid time off differences"]
    return ModelResult("freelance_rate", f, scenes, [], [], assumptions, ["rate"])


def budget_waterfall(p):
    f = Facts()
    take = p["take_home"]
    needs, wants, save = p["needs"], p["wants"], p["save"]
    f.add("take", take, "money", "Monthly take-home")
    f.add("needs_pct", needs, "pct", "Needs share")
    f.add("wants_pct", wants, "pct", "Wants share")
    f.add("save_pct", save, "pct", "Saving share")
    f.add("needs", take * needs, "money", "Needs", "={take}*{needs_pct}")
    f.add("wants", take * wants, "money", "Wants", "={take}*{wants_pct}")
    f.add("save", take * save, "money", "Savings + debt", "={take}*{save_pct}")
    items = p["needs_items"]
    for i, it in enumerate(items, 1):
        f.add(f"n{i}", it["amount"], "money", it["name"])
    used = sum(it["amount"] for it in items)
    f.add("needs_used", used, "money", "Listed needs")
    f.add("needs_left", take * needs - used, "money", "Left in needs", "={needs}-{needs_used}")
    f.add("save_year", take * save * 12, "money", "Saved per year", "={save}*12")
    f.add("rent_pct", items[0]["amount"] / take, "pct", "Rent share of take-home")
    scenes = {
        "waterfall": {"type": "waterfall", "title": "One month of take-home", "start_key": "take",
                      "steps": ["needs", "wants"], "end_key": "save"},
        "sheet": {"type": "sheet", "title": "Needs, itemised",
                  "rows": ["needs"] + [f"n{i}" for i in range(1, len(items) + 1)] + ["needs_left"]},
        "big": {"type": "big", "title": "Saved per year at this split", "key": "save_year"},
    }
    assumptions = [f"{money(take)}/mo take-home; {pct(needs)}/{pct(wants)}/{pct(save)} split (a guideline, not a rule)",
                   "Itemised needs are example amounts"]
    return ModelResult("budget_waterfall", f, scenes, [], [], assumptions, ["save_year"])


def hysa_vs_checking(p):
    f = Facts()
    bal, add, ra, rb, years = p["balance"], p["monthly_add"], p["rate_low"], p["rate_high"], p["years"]
    fa = fv_monthly(add, ra, years * 12, bal)
    fb = fv_monthly(add, rb, years * 12, bal)
    f.add("balance", bal, "money", "Starting balance")
    f.add("add", add, "money", "Added monthly")
    f.add("rate_low", ra, "pct", "Example big-bank savings rate")
    f.add("rate_high", rb, "pct", "Example high-yield rate")
    f.add("years", years, "int", "Years")
    f.add("fv_low", fa, "money", "Balance at low rate", "=FV({rate_low}/12,{years}*12,-{add},-{balance})")
    f.add("fv_high", fb, "money", "Balance at high rate", "=FV({rate_high}/12,{years}*12,-{add},-{balance})")
    f.add("gap", fb - fa, "money", "Difference", "={fv_high}-{fv_low}")
    f.add("y1_low", bal * ra, "cents", "Year-1 interest, low rate")
    f.add("y1_high", bal * rb, "money", "Year-1 interest, high rate")
    f.add("deposits", add * 12 * years, "money", "Total added")
    scenes = {
        "sheet": {"type": "sheet", "title": "Same savings, two rates",
                  "rows": ["balance", "add", "rate_low", "fv_low", "rate_high", "fv_high", "gap"]},
        "line": {"type": "line", "title": "Balance over time", "x_label": "Year", "y_fmt": "money",
                 "series": [{"name": f"{pct(rb)}", "points": yearly_balances(add, rb, years, bal)},
                            {"name": f"{pct(ra)}", "points": yearly_balances(add, ra, years, bal)}]},
        "big": {"type": "big", "title": "Interest you'd skip at the low rate", "key": "gap"},
    }
    assumptions = [f"{money(bal)} start, {money(add)}/mo added for {years} years",
                   f"Example rates {pct(ra)} and {pct(rb)} APY held constant; real rates change",
                   "Before tax on interest; FDIC/NCUA-insured accounts assumed in both cases"]
    return ModelResult("hysa_vs_checking", f, scenes, [], [], assumptions, ["gap"])


def fee_drag(p):
    f = Facts()
    start, add, r, fa, fb, years = p["start"], p["monthly"], p["gross_return"], p["fee_high"], p["fee_low"], p["years"]
    hi = fv_monthly(add, r - fa, years * 12, start)
    lo = fv_monthly(add, r - fb, years * 12, start)
    f.add("start", start, "money", "Starting balance")
    f.add("add", add, "money", "Monthly contribution")
    f.add("rate", r, "pct", "Example return before fees")
    f.add("fee_high", fa, "pct", "High fee")
    f.add("fee_low", fb, "pct", "Low fee")
    f.add("years", years, "int", "Years")
    f.add("fv_hi", hi, "money", "Balance, high fee", "=FV(({rate}-{fee_high})/12,{years}*12,-{add},-{start})")
    f.add("fv_lo", lo, "money", "Balance, low fee", "=FV(({rate}-{fee_low})/12,{years}*12,-{add},-{start})")
    f.add("gap", lo - hi, "money", "Lost to the fee gap", "={fv_lo}-{fv_hi}")
    f.add("gap_pct", (lo - hi) / lo, "pct", "Share of the low-fee balance")
    f.add("fee_y1", start * fa, "money", "Year-1 high fee")
    scenes = {
        "sheet": {"type": "sheet", "title": "Fee comparison",
                  "rows": ["start", "add", "rate", "fee_high", "fv_hi", "fee_low", "fv_lo", "gap"]},
        "line": {"type": "line", "title": "Balance by year", "x_label": "Year", "y_fmt": "money",
                 "series": [{"name": f"{pct(fb)} fee", "points": yearly_balances(add, r - fb, years, start)},
                            {"name": f"{pct(fa)} fee", "points": yearly_balances(add, r - fa, years, start)}]},
        "big": {"type": "big", "title": "What the fee gap costs", "key": "gap"},
    }
    assumptions = [f"{money(start)} start + {money(add)}/mo for {years} years at an example {pct(r)} return before fees",
                   f"Annual fees {pct(fa)} vs {pct(fb)}, deducted from return; not a prediction"]
    return ModelResult("fee_drag", f, scenes, [], [], assumptions, ["gap"])


def biweekly(p):
    f = Facts()
    loan, rate, years = p["loan"], p["rate"], p["years"]
    n = years * 12
    pay = pmt(loan, rate, n)
    base = amortize(loan, rate, n)
    # biweekly half-payments = 13 full payments/yr; modelled as pay/12 extra each month
    bw = amortize(loan, rate, n, extra=lambda m: pay / 12)
    f.add("loan", loan, "money", "Loan")
    f.add("rate", rate, "pct", "Example rate")
    f.add("years", years, "int", "Term")
    f.add("pay", pay, "money", "Monthly payment", "=PMT({rate}/12,{years}*12,-{loan})")
    f.add("half", pay / 2, "money", "Every-two-weeks payment", "={pay}/2")
    f.add("payments", 26, "int", "Half-payments per year")
    f.add("halves", 24, "int", "Half-payments if paid twice a month")
    f.add("full", 13, "int", "Full payments per year")
    f.add("extra_y", pay, "money", "Extra paid per year")
    f.add("months_saved", len(base) - len(bw), "int", "Months cut")
    f.add("years_bw", len(bw) / 12, "int", "Paid off in (years)")
    f.add("int_saved", total_interest(base) - total_interest(bw), "money", "Interest saved")
    scenes = {
        "sheet": {"type": "sheet", "title": "Biweekly payments",
                  "rows": ["loan", "rate", "pay", "half", "extra_y", "months_saved", "int_saved"]},
        "line": {"type": "line", "title": "Balance over time", "x_label": "Year", "y_fmt": "money",
                 "series": [{"name": "Monthly", "points": thin([[0, loan]] + [[r["month"] / 12, r["balance"]] for r in base], 61)},
                            {"name": "Biweekly", "points": thin([[0, loan]] + [[r["month"] / 12, r["balance"]] for r in bw], 61)}]},
        "big": {"type": "big", "title": "Interest saved", "key": "int_saved"},
    }
    assumptions = [f"{money(loan)} loan, example {pct(rate)} {years}-year fixed",
                   "Biweekly = 26 half-payments, applied to principal; lender fees and timing ignored"]
    return ModelResult("biweekly", f, scenes, [], [], assumptions, ["int_saved"])


def car_loan_term(p):
    f = Facts()
    amt, ra, rb, ta, tb = p["amount"], p["rate_short"], p["rate_long"], p["term_short"], p["term_long"]
    pa, pb = pmt(amt, ra, ta), pmt(amt, rb, tb)
    ia, ib = pa * ta - amt, pb * tb - amt
    dep = p["depreciation_yr1"]
    sb = amortize(amt, rb, tb)
    sa = amortize(amt, ra, ta)
    car_val = amt * (1 - dep)
    f.add("amount", amt, "money", "Amount financed")
    f.add("term_short", ta, "int", "Short term (months)")
    f.add("term_long", tb, "int", "Long term (months)")
    f.add("rate_short", ra, "pct", "Example rate, short")
    f.add("rate_long", rb, "pct", "Example rate, long")
    f.add("pay_short", pa, "money", "Payment, short", "=PMT({rate_short}/12,{term_short},-{amount})")
    f.add("pay_long", pb, "money", "Payment, long", "=PMT({rate_long}/12,{term_long},-{amount})")
    f.add("pay_gap", pa - pb, "money", "Lower payment")
    f.add("int_short", ia, "money", "Interest, short")
    f.add("int_long", ib, "money", "Interest, long")
    f.add("int_gap", ib - ia, "money", "Extra interest")
    f.add("dep", dep, "pct", "Example year-1 depreciation")
    f.add("car_val", car_val, "money", "Car value after year 1")
    f.add("owe_long", sb[11]["balance"], "money", "Owed after year 1 (long)")
    f.add("owe_short", sa[11]["balance"], "money", "Owed after year 1 (short)")
    f.add("underwater", sb[11]["balance"] - car_val, "money", "Underwater by (long)")
    scenes = {
        "sheet": {"type": "sheet", "title": "Same car, two terms",
                  "rows": ["amount", "rate_short", "pay_short", "int_short", "rate_long", "pay_long", "int_long", "int_gap"]},
        "bars": {"type": "bars", "title": "After year 1", "items": ["car_val", "owe_short", "owe_long"]},
        "big": {"type": "big", "title": "Extra interest on the long loan", "key": "int_gap"},
    }
    assumptions = [f"{money(amt)} financed; example rates {pct(ra)} ({ta} mo) and {pct(rb)} ({tb} mo)",
                   f"Example {pct(dep)} first-year depreciation; taxes and fees ignored"]
    return ModelResult("car_loan_term", f, scenes, [], [], assumptions, ["int_gap"])


def emergency_fund(p):
    f = Facts()
    exp, months_t, save, start, rate = p["monthly_expenses"], p["months"], p["monthly_save"], p["start"], p["rate"]
    target = exp * months_t
    bal, m = start, 0
    path = [[0, bal]]
    while bal < target and m < 600:
        m += 1
        bal = bal * (1 + rate / 12) + save
        path.append([m, min(bal, target * 1.2)])
    f.add("exp", exp, "money", "Monthly essentials")
    f.add("months_t", months_t, "int", "Months covered")
    f.add("target", target, "money", "Target", "={exp}*{months_t}")
    f.add("start", start, "money", "Already saved")
    f.add("gap", target - start, "money", "Still needed", "={target}-{start}")
    f.add("save", save, "money", "Saved monthly")
    f.add("rate", rate, "pct", "Example savings rate")
    f.add("months", m, "int", "Months to target")
    f.add("one_month", exp, "money", "One month")
    f.add("half", target / 2, "money", "Halfway")
    f.add("m_half", next(i for i, b in path if b >= target / 2), "int", "Months to halfway")
    scenes = {
        "sheet": {"type": "sheet", "title": "Emergency fund target",
                  "rows": ["exp", "months_t", "target", "start", "gap", "save", "rate", "months"]},
        "line": {"type": "line", "title": "Fund balance by month", "x_label": "Month", "y_fmt": "money",
                 "target_key": "target", "series": [{"name": "Balance", "points": path}]},
        "big": {"type": "big", "title": "Months to a full fund", "key": "months"},
    }
    assumptions = [f"{money(exp)}/mo essential expenses, {months_t}-month target, {money(start)} already saved",
                   f"{money(save)}/mo saved at an example {pct(rate)} APY"]
    return ModelResult("emergency_fund", f, scenes, [], [], assumptions, ["target", "months"])


def sinking_fund(p):
    f = Facts()
    items = p["items"]
    total = sum(i["annual"] for i in items)
    f.add("count", len(items), "int", "Irregular expenses")
    for k, i in enumerate(items, 1):
        f.add(f"i{k}", i["annual"], "money", i["name"])
        f.add(f"i{k}_m", i["annual"] / 12, "money", f"{i['name']} / mo")
    f.add("total", total, "money", "Total per year", "=SUM(ITEMS)")
    f.add("monthly", total / 12, "money", "Set aside monthly", "={total}/12")
    f.add("weekly", total / 52, "money", "Per week")
    big = max(items, key=lambda i: i["annual"])
    f.add("big", big["annual"], "money", f"Largest: {big['name']}")
    rows = [f"i{k}" for k in range(1, len(items) + 1)] + ["total", "monthly"]
    scenes = {
        "sheet": {"type": "sheet", "title": "Expenses that aren't monthly", "rows": rows},
        "bars": {"type": "bars", "title": "Per month, per category",
                 "items": [f"i{k}_m" for k in range(1, len(items) + 1)]},
        "big": {"type": "big", "title": "Set aside every month", "key": "monthly"},
    }
    assumptions = ["Example annual amounts: " + ", ".join(f"{i['name']} {money(i['annual'])}" for i in items)]
    return ModelResult("sinking_fund", f, scenes, [], [], assumptions, ["monthly"])


def inflation_cash(p):
    f = Facts()
    amt, infl, years, rate = p["amount"], p["inflation"], p["years"], p["cash_rate"]
    real = amt / (1 + infl) ** years
    grown = amt * (1 + rate) ** years
    grown_real = grown / (1 + infl) ** years
    f.add("amount", amt, "money", "Cash today")
    f.add("infl", infl, "pct", "Example inflation")
    f.add("years", years, "int", "Years")
    f.add("real", real, "money", "Buying power at 0%", "={amount}/(1+{infl})^{years}")
    f.add("lost", amt - real, "money", "Buying power lost", "={amount}-{real}")
    f.add("lost_pct", (amt - real) / amt, "pct", "Share lost")
    f.add("rate", rate, "pct", "Example savings rate")
    f.add("grown", grown, "money", "Balance at savings rate", "={amount}*(1+{rate})^{years}")
    f.add("grown_real", grown_real, "money", "Buying power at savings rate", "={grown}/(1+{infl})^{years}")
    f.add("cost_today", p["example_cost"], "money", "Example cost today")
    f.add("cost_future", p["example_cost"] * (1 + infl) ** years, "money", "Same thing later")
    pts0 = [[y, amt / (1 + infl) ** y] for y in range(years + 1)]
    pts1 = [[y, amt * (1 + rate) ** y / (1 + infl) ** y] for y in range(years + 1)]
    scenes = {
        "sheet": {"type": "sheet", "title": "Cash vs inflation",
                  "rows": ["amount", "infl", "years", "real", "lost", "rate", "grown", "grown_real"]},
        "line": {"type": "line", "title": "Buying power, in today's dollars", "x_label": "Year",
                 "y_fmt": "money",
                 "series": [{"name": f"At {pct(rate)}", "points": pts1},
                            {"name": "At 0%", "points": pts0}]},
        "big": {"type": "big", "title": "Buying power lost", "key": "lost"},
    }
    assumptions = [f"Example {pct(infl)} annual inflation for {years} years; not a forecast",
                   f"Savings comparison at an example {pct(rate)} APY, before tax"]
    return ModelResult("inflation_cash", f, scenes, [], [], assumptions, ["lost"])


def closing_cash_needed(p):
    f = Facts()
    price, down, cc, reserves_m, rate = p["price"], p["down_pct"], p["closing_pct"], p["reserve_months"], p["rate"]
    loan = price * (1 - down)
    piti = pmt(loan, rate, 360) + price * p["property_tax_rate"] / 12 + p["insurance_annual"] / 12
    prepaid = p["insurance_annual"] + price * p["property_tax_rate"] / 12 * p["escrow_months"]
    total = price * down + loan * cc + prepaid + piti * reserves_m + p["moving"]
    f.add("price", price, "money", "Price")
    f.add("down_pct", down, "pct", "Down payment")
    f.add("down", price * down, "money", "Down payment ($)", "={price}*{down_pct}")
    f.add("cc_pct", cc, "pct", "Example closing costs (of loan)")
    f.add("cc", loan * cc, "money", "Closing costs", "=({price}-{down})*{cc_pct}")
    f.add("prepaid", prepaid, "money", "Prepaids + escrow")
    f.add("piti", piti, "money", "Monthly payment (PITI)")
    f.add("reserve_months", reserves_m, "int", "Reserve months")
    f.add("reserves", piti * reserves_m, "money", "Reserves", "={piti}*{reserve_months}")
    f.add("moving", p["moving"], "money", "Moving + setup")
    f.add("total", total, "money", "Cash you need", "={down}+{cc}+{prepaid}+{reserves}+{moving}")
    f.add("over", total - price * down, "money", "Beyond the down payment")
    scenes = {
        "waterfall": {"type": "waterfall", "title": "Cash to close and move in", "start_key": "down",
                      "steps": ["cc", "prepaid", "reserves", "moving"], "end_key": "total", "direction": 1},
        "sheet": {"type": "sheet", "title": "Cash needed",
                  "rows": ["price", "down", "cc", "prepaid", "reserves", "moving", "total"]},
        "big": {"type": "big", "title": "Cash needed beyond the down payment", "key": "over"},
    }
    assumptions = [f"{money(price)} price, {pct(down)} down, example closing costs {pct(cc)} of loan",
                   f"{reserves_m} months of PITI reserves at an example {pct(rate)} rate; prepaids and moving are examples"]
    return ModelResult("closing_cash_needed", f, scenes, [], [], assumptions, ["total"])


def affordability_28_36(p):
    f = Facts()
    income, debts, rate = p["income"], p["monthly_debts"], p["rate"]
    gross_m = income / 12
    front = gross_m * 0.28
    back = gross_m * 0.36 - debts
    housing = min(front, back)
    tax_ins_rate = p["tax_ins_monthly_per_100k"]
    # housing = PMT(loan) + tax_ins_rate*price/100k ; loan = price*(1-down)
    down = p["down_pct"]
    pay_per_dollar = pmt(1, rate, 360)
    price = housing / ((1 - down) * pay_per_dollar + tax_ins_rate / 100000)
    f.add("income", income, "money", "Gross salary")
    f.add("gross_m", gross_m, "money", "Gross monthly", "={income}/12")
    f.add("front", front, "money", "28% of gross", "={gross_m}*28%")
    f.add("debts", debts, "money", "Other monthly debts")
    f.add("back", back, "money", "36% minus other debts", "={gross_m}*36%-{debts}")
    f.add("housing", housing, "money", "Max housing payment", "=MIN({front},{back})")
    f.add("rate", rate, "pct", "Example rate")
    f.add("down_pct", down, "pct", "Down payment")
    f.add("price", price, "money", "Max home price")
    f.add("p28", 0.28, "pct", "Front-end ratio")
    f.add("p36", 0.36, "pct", "Back-end ratio")
    price_no_debt = min(front, gross_m * 0.36) / ((1 - down) * pay_per_dollar + tax_ins_rate / 100000)
    f.add("price_no_debt", price_no_debt, "money", "Max price with no other debt")
    f.add("debt_cost", price_no_debt - price, "money", "Price your debts cost")
    scenes = {
        "sheet": {"type": "sheet", "title": "The 28/36 rule",
                  "rows": ["income", "gross_m", "front", "debts", "back", "housing", "rate", "price"]},
        "bars": {"type": "bars", "title": "Max home price", "items": ["price", "price_no_debt"]},
        "big": {"type": "big", "title": "Max home price at this salary", "key": "price"},
    }
    assumptions = [f"{money(income)} gross income, {money(debts)}/mo other debts; 28%/36% guideline (lenders vary)",
                   f"Example {pct(rate)} 30-year, {pct(down)} down; taxes + insurance {money(tax_ins_rate)}/mo per $100,000 of price"]
    return ModelResult("affordability_28_36", f, scenes, [], [], assumptions, ["price"])


def raise_allocation(p):
    f = Facts()
    raise_amt, share, years, r, tax = p["raise_annual"], p["save_share"], p["years"], p["rate"], p["tax_rate"]
    after_tax_m = raise_amt * (1 - tax) / 12
    saved_m = after_tax_m * share
    fv = fv_monthly(saved_m, r, years * 12)
    f.add("raise", raise_amt, "money", "Raise (gross / yr)")
    f.add("tax", tax, "pct", "Example tax on the raise")
    f.add("after_m", after_tax_m, "money", "Raise, after tax / mo", "={raise}*(1-{tax})/12")
    f.add("share", share, "pct", "Share you bank")
    f.add("saved_m", saved_m, "money", "Banked / mo", "={after_m}*{share}")
    f.add("spent_m", after_tax_m - saved_m, "money", "Still spent / mo", "={after_m}-{saved_m}")
    f.add("rate", r, "pct", "Example return")
    f.add("years", years, "int", "Years")
    f.add("fv", fv, "money", "Balance", "=FV({rate}/12,{years}*12,-{saved_m})")
    f.add("put_in", saved_m * 12 * years, "money", "Contributed")
    scenes = {
        "sheet": {"type": "sheet", "title": "Bank half the raise",
                  "rows": ["raise", "tax", "after_m", "share", "saved_m", "spent_m", "fv"]},
        "line": {"type": "line", "title": "Banked half of the raise", "x_label": "Year", "y_fmt": "money",
                 "series": [{"name": "Balance", "points": yearly_balances(saved_m, r, years)}]},
        "big": {"type": "big", "title": f"Half the raise, after {years} years", "key": "fv"},
    }
    assumptions = [f"{money(raise_amt)} gross raise, example {pct(tax)} combined tax on it",
                   f"{pct(share)} banked monthly at an example {pct(r)} return for {years} years; not a prediction"]
    return ModelResult("raise_allocation", f, scenes, [], [], assumptions, ["fv"])


def student_loan_extra(p):
    f = Facts()
    bal, rate, years, extra = p["balance"], p["rate"], p["years"], p["extra"]
    n = years * 12
    base = amortize(bal, rate, n)
    ex = amortize(bal, rate, n, extra=lambda m: extra)
    f.add("balance", bal, "money", "Balance")
    f.add("rate", rate, "pct", "Rate")
    f.add("years", years, "int", "Term")
    f.add("pay", pmt(bal, rate, n), "money", "Standard payment", "=PMT({rate}/12,{years}*12,-{balance})")
    f.add("extra", extra, "money", "Extra / month")
    f.add("int_base", total_interest(base), "money", "Interest, standard")
    f.add("int_extra", total_interest(ex), "money", "Interest with extra")
    f.add("int_saved", total_interest(base) - total_interest(ex), "money", "Interest saved")
    f.add("months_saved", len(base) - len(ex), "int", "Months cut")
    f.add("years_ex", len(ex) / 12, "int", "Paid off in (years)")
    f.add("extra_total", extra * len(ex), "money", "Extra paid in total")
    scenes = {
        "sheet": {"type": "sheet", "title": "Student loan, plus extra",
                  "rows": ["balance", "rate", "pay", "int_base", "extra", "int_extra", "int_saved", "months_saved"]},
        "line": {"type": "line", "title": "Balance over time", "x_label": "Year", "y_fmt": "money",
                 "series": [{"name": "Standard", "points": thin([[0, bal]] + [[r["month"] / 12, r["balance"]] for r in base], 61)},
                            {"name": f"+{money(extra)}/mo", "points": thin([[0, bal]] + [[r["month"] / 12, r["balance"]] for r in ex], 61)}]},
        "big": {"type": "big", "title": "Interest saved", "key": "int_saved"},
    }
    assumptions = [f"{money(bal)} at {pct(rate)}, {years}-year standard plan",
                   f"{money(extra)}/mo extra applied to principal; ignores forgiveness programs and refinancing"]
    return ModelResult("student_loan_extra", f, scenes, [], [], assumptions, ["int_saved"])


def subscription_audit(p):
    f = Facts()
    subs, years, r = p["subs"], p["years"], p["rate"]
    total_m = sum(s["monthly"] for s in subs)
    cut_m = sum(s["monthly"] for s in subs if s.get("cut"))
    f.add("count", len(subs), "int", "Subscriptions")
    for i, s in enumerate(subs, 1):
        f.add(f"s{i}", s["monthly"], "cents", s["name"])
    f.add("total_m", total_m, "cents", "Per month", "=SUM(SUBS)")
    f.add("total_y", total_m * 12, "money", "Per year", "={total_m}*12")
    f.add("cut_m", cut_m, "cents", "Cut (unused) / mo")
    f.add("cut_y", cut_m * 12, "money", "Cut per year")
    f.add("cut_count", sum(1 for s in subs if s.get("cut")), "int", "Unused subscriptions")
    f.add("rate", r, "pct", "Example return")
    f.add("years", years, "int", "Years")
    f.add("fv", fv_monthly(cut_m, r, years * 12), "money", "Cut amount invested", "=FV({rate}/12,{years}*12,-{cut_m})")
    f.add("put_in", cut_m * 12 * years, "money", "Contributed")
    rows = [f"s{i}" for i in range(1, len(subs) + 1)] + ["total_m", "total_y"]
    scenes = {
        "sheet": {"type": "sheet", "title": "Subscription audit", "rows": rows},
        "line": {"type": "line", "title": "Unused subscriptions, redirected", "x_label": "Year",
                 "y_fmt": "money", "series": [{"name": "Balance", "points": yearly_balances(cut_m, r, years)}]},
        "big": {"type": "big", "title": "Per year in subscriptions", "key": "total_y"},
    }
    assumptions = ["Example subscriptions: " + ", ".join(f"{s['name']} {money(s['monthly'], True)}" for s in subs),
                   f"Unused ones redirected at an example {pct(r)} return for {years} years; not a prediction"]
    return ModelResult("subscription_audit", f, scenes, [], [], assumptions, ["total_y"])


def quarterly_tax(p):
    f = Facts()
    rev_m, exp_rate, fed, state = p["monthly_revenue"], p["expense_rate"], p["federal_effective_rate"], p["state_rate"]
    profit_y = rev_m * 12 * (1 - exp_rate)
    se = se_tax(profit_y)
    inc = (profit_y - se / 2) * (fed + state)
    tax_y = se + inc
    q = tax_y / 4
    pen_rate = p["penalty_rate"]
    f.add("rev_m", rev_m, "money", "Monthly revenue")
    f.add("profit_y", profit_y, "money", "Annual profit", f"={{rev_m}}*12*(1-{exp_rate})")
    f.add("se", se, "money", "SE tax / yr", "={profit_y}*92.35%*15.3%")
    f.add("inc", inc, "money", "Income tax / yr (example rates)")
    f.add("tax_y", tax_y, "money", "Total / yr", "={se}+{inc}")
    f.add("q", q, "money", "Each quarterly payment", "={tax_y}/4")
    f.add("weekly", tax_y / 52, "money", "Set aside / week", "={tax_y}/52")
    f.add("fed", fed, "pct", "Example federal effective rate")
    f.add("state", state, "pct", "Example state rate")
    f.add("pen_rate", pen_rate, "pct", "Example underpayment rate")
    f.add("pen_q", q * pen_rate / 4, "money", "Penalty for one quarter late (approx)")
    f.add("quarters", 4, "int", "Payments per year")
    cum = []
    for m in range(0, 13):
        cum.append([m, tax_y / 12 * m])
    scenes = {
        "sheet": {"type": "sheet", "title": "Quarterly estimated tax",
                  "rows": ["rev_m", "profit_y", "se", "inc", "tax_y", "q", "weekly"]},
        "bars": {"type": "bars", "title": "One year of tax", "items": ["se", "inc", "tax_y"]},
        "big": {"type": "big", "title": "Each quarterly payment", "key": "q", "sub_key": "weekly",
                "sub": "set aside per week"},
    }
    assumptions = [f"{money(rev_m)}/mo revenue, {pct(exp_rate)} expenses; SE tax 15.3% on 92.35% of profit",
                   f"Example {pct(fed)} federal effective + {pct(state)} state; penalty rate is an example, set by the IRS quarterly",
                   "Simplified: ignores safe-harbor rules, QBI deduction and credits"]
    return ModelResult("quarterly_tax", f, scenes, [], [], assumptions, ["q"])


def w2_vs_1099(p):
    f = Facts()
    pay = p["pay"]
    w2_fica = pay * 0.0765
    se = se_tax(pay)
    half_deduction_value = se / 2 * p["marginal_rate"]
    f.add("pay", pay, "money", "Pay")
    f.add("w2_rate", 0.0765, "pct", "Employee FICA")
    f.add("w2_fica", w2_fica, "money", "W-2 payroll tax", "={pay}*{w2_rate}")
    f.add("se_rate", 0.153, "pct", "SE tax rate")
    f.add("se_base", pay * 0.9235, "money", "Taxable SE base", "={pay}*92.35%")
    f.add("se", se, "money", "1099 SE tax", "={se_base}*{se_rate}")
    f.add("gap", se - w2_fica, "money", "Extra payroll tax as 1099", "={se}-{w2_fica}")
    f.add("marginal", p["marginal_rate"], "pct", "Example marginal rate")
    f.add("deduction", half_deduction_value, "money", "Income tax saved by the half-SE deduction")
    f.add("net_gap", se - w2_fica - half_deduction_value, "money", "Net extra cost")
    f.add("rate_bump", (se - w2_fica - half_deduction_value) / pay, "pct", "Raise needed just to break even")
    f.add("needed", pay * (1 + (se - w2_fica - half_deduction_value) / pay), "money", "Equivalent 1099 pay")
    scenes = {
        "sheet": {"type": "sheet", "title": "Same pay, two tax forms",
                  "rows": ["pay", "w2_rate", "w2_fica", "se_base", "se", "gap", "deduction", "net_gap"]},
        "bars": {"type": "bars", "title": "Payroll tax paid", "items": ["w2_fica", "se"]},
        "big": {"type": "big", "title": "Extra tax as a 1099", "key": "net_gap"},
    }
    assumptions = [f"{money(pay)} of pay as W-2 wages vs 1099 net profit, below the Social Security wage cap",
                   f"Half-SE deduction valued at an example {pct(p['marginal_rate'])} marginal rate; ignores benefits and QBI"]
    return ModelResult("w2_vs_1099", f, scenes, [], [], assumptions, ["net_gap"])


MODELS = {fn.__name__: fn for fn in [
    rent_vs_buy, extra_principal_timing, freelance_tax_buckets, match_vs_debt, compound_start_age,
    mortgage_term_compare, pmi_down_payment, points_breakeven, cc_min_payment, avalanche_vs_snowball,
    freelance_rate, budget_waterfall, hysa_vs_checking, fee_drag, biweekly, car_loan_term,
    emergency_fund, sinking_fund, inflation_cash, closing_cash_needed, affordability_28_36,
    raise_allocation, student_loan_extra, subscription_audit, quarterly_tax, w2_vs_1099,
]}


def run_topic(topic: dict) -> ModelResult:
    """Compute a topic from data/topics.json and attach its built-in script (src/stories.py)."""
    from src import stories
    result = MODELS[topic["model"]](topic["params"])
    result.hooks, result.story = stories.build(topic["model"], result.facts, topic["params"])
    return result


if __name__ == "__main__":
    import json
    import sys
    topics = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "data/topics.json"))["topics"]
    for t in topics:
        r = run_topic(t)
        print(f"{t['id']:<32} " + "  ".join(f"{k}={r.facts[k].display}" for k in r.headline_keys))
