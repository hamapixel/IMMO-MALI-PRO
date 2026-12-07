from datetime import date
from types import SimpleNamespace

import pytest
from .coverage import coverage, period, remaining_value


def active(plan_id=1, amount=15000):
    start, end = date(2026, 12, 1), date(2026, 12, 31)
    return SimpleNamespace(plan_id=plan_id, starts_on=start, ends_on=end,
                           plan=SimpleNamespace(pricing_kind="paid", monthly_xof=99999),
                           paid_periods=[period(start, end, amount)])


@pytest.mark.parametrize("new_price,expected_days", [(30000, 8), (7500, 32)])
def test_switch_values_actual_paid_amount_not_catalog(new_price, expected_days):
    # 16 of 31 days remain; 15,000 FCFA was really paid, not 99,999.
    from datetime import timedelta
    today = date(2026, 12, 16)
    start, end, periods, credit, extra = coverage(active(), 2, "monthly", new_price, today)
    assert start == today and credit == 7742 and extra == expected_days
    assert end == date(2027, 1, 15) + timedelta(days=expected_days)
    assert periods[0]["amount"] == new_price + credit


def test_same_plan_monthly_to_annual_retains_dates_and_paid_tranches():
    sub = active()
    start, end, periods, credit, extra = coverage(sub, 1, "annual", 150000, date(2026, 12, 16))
    assert start == sub.starts_on and end == date(2027, 12, 31)
    assert periods == sub.paid_periods + [period(date(2027, 1, 1), end, 150000)]
    assert credit == extra == 0
    assert remaining_value(periods, date(2027, 1, 1)) == 150000


def test_expired_or_manual_grant_creates_no_monetary_credit():
    sub = active()
    assert coverage(sub, 2, "monthly", 30000, date(2027, 1, 1))[3:] == (0, 0)
    sub.paid_periods = []
    assert coverage(sub, 2, "monthly", 30000, date(2026, 12, 16))[3:] == (0, 0)
    assert coverage(sub, 1, "monthly", 15000, date(2026, 12, 16))[1] == date(2027, 1, 31)


def test_annual_to_monthly_same_plan_keeps_all_paid_days():
    sub = active()
    sub.ends_on = date(2027, 11, 30)
    sub.paid_periods = [period(sub.starts_on, sub.ends_on, 150000)]
    start, end, periods, credit, extra = coverage(sub, 1, "monthly", 15000, date(2026, 12, 16))
    assert start == sub.starts_on and end == date(2027, 12, 31)
    assert periods[-1]["amount"] == 15000 and credit == extra == 0
