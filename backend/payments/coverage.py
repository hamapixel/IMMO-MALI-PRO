"""Calendar periods and unused paid value, without using mutable catalog prices."""
from datetime import date, timedelta
from fractions import Fraction
from math import ceil
from dateutil.relativedelta import relativedelta


def period(start, end, amount):
    return {"start": start.isoformat(), "end": end.isoformat(), "amount": amount}


def remaining_value(periods, today):
    total = Fraction(0)
    for item in periods:
        start, end = date.fromisoformat(item["start"]), date.fromisoformat(item["end"])
        days = (end - start).days + 1
        remaining = max(0, (end - max(start, today)).days + 1)
        total += Fraction(item["amount"] * remaining, days)
    return total


def coverage(sub, plan_id, billing, amount, today):
    """Renewals keep dates; plan changes convert unused paid XOF to extra days.

    New term is billed at its full quoted price. Round converted days up in
    the customer's favor; do not treat gifted days as additional money.
    """
    active = bool(sub and sub.starts_on <= today <= sub.ends_on and sub.plan.pricing_kind == "paid")
    months = 1 if billing == "monthly" else 12
    old = [item for item in (sub.paid_periods or []) if date.fromisoformat(item["end"]) >= today] if active else []
    if active and sub.plan_id == plan_id:
        base = sub.ends_on + timedelta(days=1)
        end = base + relativedelta(months=months) - timedelta(days=1)
        return sub.starts_on, end, old + [period(base, end, amount)], 0, 0
    base_end = today + relativedelta(months=months) - timedelta(days=1)
    duration = (base_end - today).days + 1
    value = remaining_value(old, today)
    credit = ceil(value)
    extra = ceil(value * duration / amount)
    end = base_end + timedelta(days=extra)
    return today, end, [period(today, end, amount + credit)], credit, extra
