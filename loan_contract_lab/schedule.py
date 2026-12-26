"""Reference schedule for a deliberately small, explicit contract vocabulary."""
from calendar import monthrange
from datetime import date
from fractions import Fraction
import re

MAX_MONEY = 10**15
KEYS = {"version", "currency", "minor_scale", "principal_minor", "annual_rate_bps",
        "origination_date", "periods", "date_policy", "day_count", "rounding",
        "payment_policy", "installment_minor"}


class ContractError(ValueError):
    """Contract outside the supported vocabulary or impossible schedule."""


def _integer(x, lo, hi, name):
    if type(x) is not int or not lo <= x <= hi:
        raise ContractError(f"{name}: expected integer in [{lo}, {hi}]")
    return x


def _date(x):
    if not isinstance(x, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", x):
        raise ContractError("origination_date: expected YYYY-MM-DD")
    try:
        return date.fromisoformat(x)
    except ValueError as exc:
        raise ContractError("origination_date: invalid date") from exc


def _due(start, n, policy):
    month_index = start.year * 12 + start.month - 1 + n
    year, month_i = divmod(month_index, 12)
    if year > 9999:
        raise ContractError("schedule date exceeds supported calendar")
    month = month_i + 1
    last = monthrange(year, month)[1]
    day = last if policy == "end_of_month" else min(start.day, last)
    return date(year, month, day)


def _round(value, mode):
    q, r = divmod(value.numerator, value.denominator)
    twice = r * 2
    add = twice > value.denominator or (
        twice == value.denominator and (mode == "half_up" or q % 2 == 1))
    return q + int(add)


def _choice(value, choices, name):
    if value not in choices:
        raise ContractError(f"{name}: unsupported policy")
    return value


def schedule(contract):
    """Return integer-minor traces; reject rather than infer unsupported terms."""
    if not isinstance(contract, dict) or set(contract) != KEYS:
        raise ContractError("contract must contain exactly version 1 fields")
    _integer(contract["version"], 1, 1, "version")
    currency = contract["currency"]
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
        raise ContractError("currency: expected three uppercase letters")
    scale = _integer(contract["minor_scale"], 0, 6, "minor_scale")
    principal = _integer(contract["principal_minor"], 1, MAX_MONEY, "principal_minor")
    rate = _integer(contract["annual_rate_bps"], 0, 100_000, "annual_rate_bps")
    n = _integer(contract["periods"], 1, 360, "periods")
    start = _date(contract["origination_date"])
    dates = _choice(contract["date_policy"], ("anchor_day", "end_of_month"), "date_policy")
    if dates == "end_of_month" and start.day != monthrange(start.year, start.month)[1]:
        raise ContractError("end_of_month requires month-end origination")
    basis = _choice(contract["day_count"], ("actual_365_fixed", "actual_360", "monthly_12"), "day_count")
    rounding = _choice(contract["rounding"], ("half_even", "half_up"), "rounding")
    payment_policy = _choice(contract["payment_policy"], ("equal_principal", "fixed_installment_final_trueup"), "payment_policy")
    installment = contract["installment_minor"]
    if payment_policy == "equal_principal":
        if installment is not None:
            raise ContractError("equal_principal requires installment_minor=null")
        if principal < n:
            raise ContractError("principal must allow at least one minor unit per period")
    else:
        installment = _integer(installment, 1, MAX_MONEY, "installment_minor")
    prev, balance = start, principal
    rows = []
    for k in range(1, n + 1):
        due = _due(start, k, dates)
        days = (due - prev).days
        factor = Fraction(1, 12) if basis == "monthly_12" else Fraction(days, 365 if basis == "actual_365_fixed" else 360)
        raw = balance * Fraction(rate, 10_000) * factor
        interest = _round(raw, rounding)
        if k == n:
            paid_principal = balance
        elif payment_policy == "equal_principal":
            paid_principal = principal // n
        else:
            paid_principal = installment - interest
            if paid_principal <= 0:
                raise ContractError(f"period {k}: installment does not reduce principal")
            if paid_principal >= balance:
                raise ContractError(f"period {k}: installment retires principal before maturity")
        if paid_principal <= 0 or paid_principal > balance:
            raise ContractError(f"period {k}: invalid principal reduction")
        closing = balance - paid_principal
        rows.append({"period": k, "accrual_start": prev.isoformat(), "due_date": due.isoformat(),
                     "days_elapsed": days, "year_fraction_numerator": factor.numerator,
                     "year_fraction_denominator": factor.denominator,
                     "opening_minor": balance, "raw_interest_numerator": raw.numerator,
                     "raw_interest_denominator": raw.denominator, "interest_minor": interest,
                     "principal_paid_minor": paid_principal, "payment_minor": interest + paid_principal,
                     "closing_minor": closing, "final_trueup": k == n})
        prev, balance = due, closing
    total_interest = sum(row["interest_minor"] for row in rows)
    return {"version": 1, "currency": currency, "minor_scale": scale,
            "contract": dict(contract), "rows": rows, "total_principal_paid_minor": principal,
            "total_interest_minor": total_interest, "total_payment_minor": principal + total_interest,
            "closing_minor": balance}
