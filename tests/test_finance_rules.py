"""TASK-002: pure exact wealth, savings and date rules (no Django, no clocks)."""

from datetime import date, datetime, time, timedelta, timezone, tzinfo
from decimal import Decimal
import subprocess
import sys

import pytest

from finance_tracker.finance_rules import (
    MAX_MINOR, PROFILE_REVIEW_DAYS, Attribution, AttributionStatus, MovementKind, SavingStatus,
    GoalProgress, WealthTotal, attribute_change, currency_scale, distribution_shares, goal_progress, holding_value_minor,
    indicative_monthly_saving, is_profile_review_due, local_date, local_instant, monthly_due_instants, monthly_opportunities,
    net_external_contributions, parse_decimal, parse_money_minor, previous_month, total_wealth,
)

C, W, I = MovementKind.CONTRIBUTION, MovementKind.WITHDRAWAL, MovementKind.INTERNAL


# --- currencies and parsing -------------------------------------------------
@pytest.mark.parametrize("code,scale", [("TRY", 2), ("USD", 2), ("EUR", 2), ("GBP", 2), ("JPY", 0), ("KWD", 3)])
def test_currency_scales(code, scale):
    assert currency_scale(code) == scale


@pytest.mark.parametrize("code", ["XXX", "try", "", None, 840])
def test_unknown_currency_rejected(code):
    with pytest.raises(ValueError, match="Unknown currency"):
        currency_scale(code)


def test_money_scales_by_currency():
    assert parse_money_minor("12.34", "TRY") == 1234
    assert parse_money_minor("500", "JPY") == 500
    assert parse_money_minor("1.234", "KWD") == 1234
    assert parse_money_minor(Decimal("0.10"), "USD") == 10
    assert parse_money_minor(7, "EUR") == 700
    assert parse_money_minor("1.50", "EUR") == 150


def test_money_rejects_excess_fraction_digits_without_rounding():
    for value, code in [("1.234", "TRY"), ("0.5", "JPY"), ("1.2345", "KWD")]:
        with pytest.raises(ValueError, match="fractional digits"):
            parse_money_minor(value, code)
    assert parse_money_minor("0.00", "TRY") == 0
    for text, code in [("1.500", "TRY"), ("5.0", "JPY"), ("1.0000", "KWD")]:  # written digits count, even zeros
        with pytest.raises(ValueError, match="fractional digits"):
            parse_money_minor(text, code)
    with pytest.raises(ValueError, match="fractional digits"):
        parse_money_minor(Decimal("1.500"), "TRY")
    assert parse_money_minor(Decimal("1.50"), "TRY") == 150 and parse_money_minor(Decimal("1E+2"), "JPY") == 100


@pytest.mark.parametrize("value", [1.5, 0.1, True, False, None, [], b"1", "NaN", "Infinity", "-1", "1e3", "", " ", "1,5",
                                   Decimal("NaN"), Decimal("Infinity"), Decimal("-0.01"), Decimal("-Infinity")])
def test_inputs_reject_floats_bools_nonfinite_and_negatives(value):
    with pytest.raises(ValueError):
        parse_decimal(value)
    with pytest.raises(ValueError):
        parse_money_minor(value, "TRY")


def test_decimal_accepts_eight_digits_and_rejects_nine():
    assert parse_decimal("0.12345678") == Decimal("0.12345678")
    assert parse_decimal(Decimal("3")) == 3 and parse_decimal(3) == 3
    assert not parse_decimal(Decimal("-0")).is_signed()  # negative zero is plain zero
    with pytest.raises(ValueError, match="8 fractional"):
        parse_decimal("0.123456789")
    with pytest.raises(ValueError, match="8 fractional"):
        parse_decimal(Decimal("1.000000001"))
    with pytest.raises(ValueError, match="8 fractional"):
        parse_decimal("1.000000000")  # nine written digits, all zeros
    assert parse_decimal("1.00000000") == 1


def test_money_minor_signed_64_boundary():
    top = f"{MAX_MINOR // 100}.{MAX_MINOR % 100:02d}"
    assert parse_money_minor(top, "TRY") == MAX_MINOR
    with pytest.raises(ValueError, match="Amount"):
        parse_money_minor(f"{MAX_MINOR // 100}.{MAX_MINOR % 100 + 1:02d}", "TRY")
    with pytest.raises(ValueError, match="too large"):
        parse_decimal("1" + "0" * 40)


# --- holding value and totals ------------------------------------------------
def test_srs_cash_plus_priced_holding():
    cash = holding_value_minor("1000", "1", 2)
    holding = holding_value_minor("10", "20", 2)
    assert total_wealth([cash, holding]) == WealthTotal(120000, 0)


def test_decimal_sum_is_exact_not_binary_float():
    assert holding_value_minor("0.10", "1", 2) + holding_value_minor("0.20", "1", 2) == holding_value_minor("0.30", "1", 2) == 30


def test_half_even_per_holding():
    assert holding_value_minor("1", "0.005", 2) == 0   # 0.5 minor -> 0 (even)
    assert holding_value_minor("1", "0.015", 2) == 2   # 1.5 minor -> 2
    assert holding_value_minor("1", "0.025", 2) == 2   # 2.5 minor -> 2
    assert holding_value_minor("1", "0.035", 2) == 4   # 3.5 minor -> 4
    assert holding_value_minor("3", "0.1", 0) == 0     # JPY: 0.3 -> 0
    assert holding_value_minor("1", "0.0005", 3) == 0 and holding_value_minor("1", "0.0015", 3) == 2


def test_rounding_is_per_holding_before_the_sum():
    one = holding_value_minor("1", "0.005", 2)
    assert total_wealth([one, one]) == WealthTotal(0, 0)  # sum-then-round would give 1


def test_holding_value_validates_scale_and_inputs():
    for scale in (-1, 19, True, 2.0, None):
        with pytest.raises(ValueError, match="Scale"):
            holding_value_minor("1", "1", scale)
    for bad in (1.0, "-1", "x", True):
        with pytest.raises(ValueError):
            holding_value_minor(bad, "1", 2)
        with pytest.raises(ValueError):
            holding_value_minor("1", bad, 2)


def test_holding_value_overflow_is_rejected():
    assert holding_value_minor("92233720368547758", "0.01", 2) == 92233720368547758
    with pytest.raises(ValueError, match="Holding value"):
        holding_value_minor("92233720368547759", "1", 2)      # 9223372036854775900 > max
    with pytest.raises(ValueError, match="Holding value"):
        holding_value_minor("10000000000000", "1000000", 2)   # 1e21


def test_holding_value_at_signed_64_maximum_passes():
    assert holding_value_minor(Decimal(MAX_MINOR), "1", 0) == MAX_MINOR
    with pytest.raises(ValueError, match="Holding value"):
        holding_value_minor(Decimal(MAX_MINOR + 1), "1", 0)


def test_total_wealth_never_treats_missing_as_zero():
    result = total_wealth([100, None, 50, None])
    assert result == WealthTotal(150, 2) and not result.complete
    assert total_wealth([]) == WealthTotal(0, 0) and total_wealth([]).complete
    assert total_wealth([0]).complete
    assert total_wealth([None]).known_minor == 0 and not total_wealth([None]).complete


def test_total_wealth_rejects_bad_values_and_overflow():
    for bad in (-1, True, 1.5, "1", Decimal(1)):
        with pytest.raises(ValueError, match="Value"):
            total_wealth([bad])
    with pytest.raises(ValueError, match="Total"):
        total_wealth([MAX_MINOR, 1])


def test_wealth_total_is_frozen():
    with pytest.raises(AttributeError):
        total_wealth([1]).known_minor = 2


# --- contributions and attribution -------------------------------------------
def test_net_contributions_and_internal_movements():
    assert net_external_contributions([(C, 500), (W, 200), (I, 9_999)]) == 300
    assert net_external_contributions([(I, 1), (I, 2)]) == 0
    assert net_external_contributions([]) == 0
    assert net_external_contributions([(W, 5)]) == -5


def test_net_contributions_validation():
    for movement in [("contribution", 1), (C, 0), (C, -1), (C, True), (C, 1.0), (C, MAX_MINOR + 1)]:
        with pytest.raises(ValueError):
            net_external_contributions([movement])
    with pytest.raises(ValueError, match="overflow"):
        net_external_contributions([(C, MAX_MINOR), (C, 1)])
    with pytest.raises(ValueError, match="overflow"):
        net_external_contributions([(W, MAX_MINOR), (W, 1)])


def test_attribution_requires_both_flags():
    supported = attribute_change(1000, 1300, 200, interval_complete=True, comparable_coverage=True)
    assert supported == Attribution(AttributionStatus.SUPPORTED, 100)
    assert attribute_change(1000, 900, 0, interval_complete=True, comparable_coverage=True).residual_minor == -100
    for complete, coverage in [(False, True), (True, False), (False, False)]:
        unknown = attribute_change(1000, 1300, 200, interval_complete=complete, comparable_coverage=coverage)
        assert unknown == Attribution(AttributionStatus.UNKNOWN, None)


def test_attribution_validation():
    ok = dict(interval_complete=True, comparable_coverage=True)
    for args in [(-1, 0, 0), (0, -1, 0), (True, 0, 0), (0, 0, 1.0), (0, 0, MAX_MINOR + 1)]:
        with pytest.raises(ValueError):
            attribute_change(*args, **ok)
    with pytest.raises(ValueError, match="flags"):
        attribute_change(0, 0, 0, interval_complete=1, comparable_coverage=True)
    with pytest.raises(ValueError, match="flags"):
        attribute_change(0, 0, 0, interval_complete=True, comparable_coverage="yes")
    with pytest.raises(ValueError, match="Residual"):
        attribute_change(0, MAX_MINOR, -1, **ok)


# --- local date --------------------------------------------------------------
def test_local_date_across_midnight_istanbul():
    instant = datetime(2026, 12, 9, 21, 30, tzinfo=timezone.utc)
    assert local_date(instant, "Europe/Istanbul") == date(2026, 12, 10)
    assert local_date(instant, "UTC") == date(2026, 12, 9)


def test_local_date_in_dst_zone_berlin():
    assert local_date(datetime(2026, 7, 1, 22, 30, tzinfo=timezone.utc), "Europe/Berlin") == date(2026, 7, 2)   # UTC+2
    assert local_date(datetime(2026, 12, 1, 22, 30, tzinfo=timezone.utc), "Europe/Berlin") == date(2026, 12, 1)  # UTC+1
    assert local_date(datetime(2026, 3, 28, 23, 30, tzinfo=timezone.utc), "Europe/Berlin") == date(2026, 3, 29)


def test_local_date_rejections():
    with pytest.raises(ValueError, match="aware"):
        local_date(datetime(2026, 12, 9, 21, 30), "UTC")
    with pytest.raises(ValueError, match="aware"):
        local_date(date(2026, 12, 9), "UTC")
    for zone in ("Mars/Olympus", "../etc", "", None, 5):
        with pytest.raises(ValueError, match="Unknown timezone"):
            local_date(datetime(2026, 12, 9, tzinfo=timezone.utc), zone)


# --- indicative monthly saving ------------------------------------------------
TODAY = date(2026, 12, 9)


def test_opportunities_formula():
    assert monthly_opportunities(TODAY, TODAY) == 1
    assert monthly_opportunities(TODAY, date(2026, 12, 31)) == 1
    assert monthly_opportunities(TODAY, date(2027, 1, 1)) == 2
    assert monthly_opportunities(TODAY, date(2027, 12, 31)) == 13   # 12*1+0+1
    assert monthly_opportunities(TODAY, date(2027, 6, 30)) == 7     # 12*1-6+1
    assert monthly_opportunities(date(2026, 1, 31), date(2026, 3, 1)) == 3


def test_opportunities_reject_overdue_and_non_dates():
    with pytest.raises(ValueError, match="overdue"):
        monthly_opportunities(TODAY, date(2026, 12, 8))
    for bad in (datetime(2026, 12, 31), "2026-12-31", None):
        with pytest.raises(ValueError, match="plain date"):
            monthly_opportunities(TODAY, bad)
        with pytest.raises(ValueError, match="plain date"):
            monthly_opportunities(bad, TODAY)


def test_srs_gap_one_over_three_rounds_up_to_034():
    result = indicative_monthly_saving(100, 0, date(2026, 10, 15), date(2026, 12, 1), valuation_complete=True)
    assert (result.status, result.amount_minor, result.opportunities, result.qualified) == (SavingStatus.PLAN, 34, 3, False)


def test_ceiling_without_remainder_is_exact():
    result = indicative_monthly_saving(900, 0, date(2026, 10, 15), date(2026, 12, 1), valuation_complete=True)
    assert result.amount_minor == 300
    assert indicative_monthly_saving(1, 0, TODAY, date(2027, 12, 31), valuation_complete=True).amount_minor == 1


def test_remaining_uses_target_minus_progress():
    result = indicative_monthly_saving(80000000, 12180025, TODAY, date(2027, 6, 30), valuation_complete=True)
    assert (result.remaining_minor, result.opportunities, result.amount_minor) == (67819975, 7, 9688568)
    exact = indicative_monthly_saving(14865950, 0, TODAY, date(2027, 12, 31), valuation_complete=True)
    assert exact.amount_minor == 1143535  # ceil(14865950/13)


def test_deadline_today_is_one_opportunity():
    result = indicative_monthly_saving(500, 100, TODAY, TODAY, valuation_complete=True)
    assert (result.status, result.amount_minor, result.opportunities) == (SavingStatus.PLAN, 400, 1)


def test_funded_gives_zero_even_when_overdue_or_overfunded():
    for progress in (100, 150):
        result = indicative_monthly_saving(100, progress, TODAY, date(2026, 1, 1), valuation_complete=True)
        assert (result.status, result.amount_minor, result.remaining_minor) == (SavingStatus.FUNDED, 0, 0)
    assert indicative_monthly_saving(0, 0, TODAY, TODAY, valuation_complete=True).status is SavingStatus.FUNDED


def test_overdue_underfunded_has_no_amount():
    for deadline in (date(2026, 12, 8), date(2026, 11, 30), date(2025, 12, 31)):
        result = indicative_monthly_saving(100, 99, TODAY, deadline, valuation_complete=True)
        assert (result.status, result.amount_minor, result.opportunities, result.remaining_minor) == (SavingStatus.OVERDUE, None, None, 1)


def test_incomplete_valuation_is_qualified():
    assert indicative_monthly_saving(100, 0, TODAY, date(2027, 1, 5), valuation_complete=False).qualified is True
    assert indicative_monthly_saving(100, 100, TODAY, TODAY, valuation_complete=False).qualified is True
    assert indicative_monthly_saving(100, 0, TODAY, TODAY, valuation_complete=False).amount_minor == 100


def test_saving_validation():
    for args in [(-1, 0), (0, -1), (True, 0), (0, 1.0)]:
        with pytest.raises(ValueError):
            indicative_monthly_saving(*args, TODAY, TODAY, valuation_complete=True)
    with pytest.raises(ValueError, match="bool"):
        indicative_monthly_saving(1, 0, TODAY, TODAY, valuation_complete=1)
    with pytest.raises(ValueError, match="plain date"):
        indicative_monthly_saving(1, 0, TODAY, "2027-01-01", valuation_complete=True)


def test_results_are_frozen():
    result = indicative_monthly_saving(1, 0, TODAY, TODAY, valuation_complete=True)
    with pytest.raises(AttributeError):
        result.amount_minor = 0


# --- TC-041 isolation --------------------------------------------------------
def test_module_imports_without_django_or_other_frameworks():
    code = ("import sys, finance_tracker.finance_rules; "
            "bad = [m for m in ('django', 'streamlit', 'requests', 'sqlite3', 'socket', 'http.client', 'urllib.request') if m in sys.modules]; "
            "sys.exit(1 if bad else 0)")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr


# --- exactness beyond the default Decimal context (28 digits) ---------------
def test_parse_decimal_round_trips_38_significant_digits_exactly():
    text = "123456789012345678901234567890.12345678"
    assert parse_decimal(text) == Decimal(text)
    assert str(parse_decimal(text)) == text
    assert parse_decimal(Decimal(text)) == Decimal(text)


def test_product_over_28_digits_is_rounded_once_not_twice():
    # exact product 8917842636682.0014999999999996; x1000 = ...001.4999999999996
    # Rounding the product to 28 digits first gives ...001.5 and half-even then
    # yields ...002 (double rounding); the correct single rounding is ...001.
    assert holding_value_minor("123456.78901233", "72234526.00724412", 3) == 8917842636682001


def test_money_parse_is_exact_for_wide_values():
    assert parse_money_minor("92233720368547758.07", "TRY") == MAX_MINOR
    assert parse_money_minor(Decimal("92233720368547758.07"), "USD") == MAX_MINOR


# --- pinned boundaries (Red round 1) ------------------------------------------
def test_magnitude_boundary_for_quantities():
    assert parse_decimal("1" + "0" * 30) == Decimal(10) ** 30
    with pytest.raises(ValueError, match="too large"):
        parse_decimal("1" + "0" * 31)


def test_surrounding_whitespace_is_stripped_like_account_rules():
    assert parse_money_minor(" 1.00 ", "USD") == 100
    assert parse_decimal("\t2.5\n") == Decimal("2.5")


def test_string_length_cap_is_64_characters():
    assert parse_decimal("0" * 64) == 0
    with pytest.raises(ValueError, match="plain nonnegative decimal"):
        parse_decimal("0" * 65)


def test_unhashable_currency_is_a_value_error():
    with pytest.raises(ValueError, match="Unknown currency"):
        currency_scale(["TRY"])


def test_local_date_rejects_tzinfo_without_utc_offset():
    class NoOffset(tzinfo):
        def utcoffset(self, dt):
            return None

    with pytest.raises(ValueError, match="aware"):
        local_date(datetime(2026, 12, 9, 21, 30, tzinfo=NoOffset()), "UTC")


# --- distribution shares (FR-014, TC-014) -------------------------------------
@pytest.mark.parametrize("values, shares", [
    ([1, 1, 1], ["33.4", "33.3", "33.3"]),  # the tie goes to the earlier item
    ([1, 2], ["33.3", "66.7"]),
    ([5], ["100.0"]),
    ([0, 5], ["0.0", "100.0"]),
    ([1] * 7, ["14.3"] * 6 + ["14.2"]),
    ([1, 9999], ["0.0", "100.0"]),
    ([MAX_MINOR, MAX_MINOR], ["50.0", "50.0"]),  # the sum itself may pass the limit
    ([MAX_MINOR - 1, MAX_MINOR, 1], ["50.0", "50.0", "0.0"]),
    ([MAX_MINOR, MAX_MINOR - 1, MAX_MINOR - 2], ["33.4", "33.3", "33.3"]),
])
def test_distribution_shares_are_exact_tenths_that_sum_to_one_hundred(values, shares):
    result = distribution_shares(values)
    assert [str(share) for share in result] == shares  # str: one written decimal, also for 100.0
    assert all(type(share) is Decimal for share in result) and sum(result) == Decimal("100.0")


@pytest.mark.parametrize("values", [[], [0], [0, 0]])
def test_distribution_without_a_positive_total_has_no_shares(values):
    assert distribution_shares(values) is None


@pytest.mark.parametrize("bad", [True, -1, None, 1.0, "1", Decimal(1), MAX_MINOR + 1])
def test_distribution_shares_reject_anything_but_minor_units(bad):
    with pytest.raises(ValueError):
        distribution_shares([1, bad])


# --- goal progress (BR-020) ---------------------------------------------------
@pytest.mark.parametrize("target,values,expected", [
    (100000, [99999], GoalProgress(99999, 0, 1, 0, 999)),  # one minor unit short is never 100.0
    (100000, [60000, 40000], GoalProgress(100000, 0, 0, 0, 1000)),
    (100000, [100001], GoalProgress(100001, 0, 0, 1, 1000)),  # the bar stops, the excess is separate
    (300, [None, 100], GoalProgress(100, 1, 200, 0, 333)),
    (3, [2], GoalProgress(2, 0, 1, 0, 666)),  # cut, not rounded to 66.7
    (100, [], GoalProgress(0, 0, 100, 0, 0)),
    (MAX_MINOR, [MAX_MINOR - 1], GoalProgress(MAX_MINOR - 1, 0, 1, 0, 999)),
    (1, [MAX_MINOR], GoalProgress(MAX_MINOR, 0, 0, MAX_MINOR - 1, 1000)),
])
def test_goal_progress(target, values, expected):
    assert goal_progress(target, values) == expected


@pytest.mark.parametrize("target,values", [
    (1, [MAX_MINOR, 1]), (0, [1]), (-1, [1]), (MAX_MINOR + 1, [1]), (1.0, [1]), (True, [1]), (100, [-1]), (100, [1.0]),
])
def test_goal_progress_rejects_bad_values_and_overflow(target, values):
    with pytest.raises(ValueError):
        goal_progress(target, values)


# --- profile review (DEC-055, BR-013) -----------------------------------------
def test_profile_review_is_due_after_more_than_30_days():
    reviewed = date(2026, 12, 1)
    assert PROFILE_REVIEW_DAYS == 30
    assert [is_profile_review_due(reviewed, reviewed + timedelta(days=days)) for days in (-1, 0, 30, 31)] == [
        False, False, False, True]


@pytest.mark.parametrize("bad", [None, "2026-12-01", datetime(2026, 12, 1)])
def test_profile_review_needs_plain_dates(bad):
    for pair in ((bad, date(2026, 12, 1)), (date(2026, 12, 1), bad)):
        with pytest.raises(ValueError):
            is_profile_review_due(*pair)


# --- monthly report (FR-043) ----------------------------------------------------
@pytest.mark.parametrize("day,start,end", [
    (date(2027, 1, 1), date(2026, 12, 1), date(2026, 12, 31)),
    (date(2028, 3, 1), date(2028, 2, 1), date(2028, 2, 29)),
    (date(2027, 3, 31), date(2027, 2, 1), date(2027, 2, 28)),
    (date(2026, 12, 31), date(2026, 11, 1), date(2026, 11, 30)),
])
def test_previous_month_is_a_whole_calendar_month(day, start, end):
    assert previous_month(day) == (start, end)


def test_previous_month_follows_the_local_day():
    instant = datetime(2026, 11, 30, 21, 30, tzinfo=timezone.utc)
    assert previous_month(local_date(instant, "Europe/Istanbul"))[0] == date(2026, 11, 1)
    assert previous_month(local_date(instant, "UTC"))[0] == date(2026, 10, 1)


@pytest.mark.parametrize("bad", [None, "2026-12-01", datetime(2026, 12, 1)])
def test_previous_month_needs_a_plain_date(bad):
    with pytest.raises(ValueError):
        previous_month(bad)


# --- monthly schedule (BR-022, DEC-056) -----------------------------------------
def utc(*parts):
    return datetime(*parts, tzinfo=timezone.utc)


@pytest.mark.parametrize("day,at,zone,expected", [
    (date(2026, 12, 1), time(9, 0), "Europe/Istanbul", utc(2026, 12, 1, 6, 0)),
    (date(2026, 12, 1), time(0, 30), "Europe/Istanbul", utc(2026, 11, 30, 21, 30)),
    # Skipped local time: the first valid instant after the gap, not the same distance behind it.
    (date(2027, 3, 14), time(2, 0), "America/New_York", utc(2027, 3, 14, 7, 0)),
    (date(2027, 3, 14), time(2, 30), "America/New_York", utc(2027, 3, 14, 7, 0)),
    (date(2027, 3, 14), time(2, 59, 59), "America/New_York", utc(2027, 3, 14, 7, 0)),
    (date(2027, 3, 14), time(3, 0), "America/New_York", utc(2027, 3, 14, 7, 0)),
    (date(2027, 3, 14), time(1, 59), "America/New_York", utc(2027, 3, 14, 6, 59)),
    (date(2027, 3, 28), time(2, 30), "Europe/Berlin", utc(2027, 3, 28, 1, 0)),
    # Repeated local time: the first instant, whatever fold the caller's time carries.
    (date(2026, 11, 1), time(1, 30), "America/New_York", utc(2026, 11, 1, 5, 30)),
    (date(2026, 11, 1), time(1, 30, fold=1), "America/New_York", utc(2026, 11, 1, 5, 30)),
])
def test_local_instant(day, at, zone, expected):
    instant = local_instant(day, at, zone)
    assert instant == expected and instant.utcoffset() == timedelta(0)


@pytest.mark.parametrize("day,at,zone", [
    (date(2026, 12, 1), time(9, 0), "Mars/Olympus"), (date(2026, 12, 1), time(9, 0), None),
    (datetime(2026, 12, 1), time(9, 0), "UTC"), (date(2026, 12, 1), "09:00", "UTC"),
    (date(2026, 12, 1), time(9, 0, tzinfo=timezone.utc), "UTC"),
])
def test_local_instant_rejects_bad_input(day, at, zone):
    with pytest.raises(ValueError):
        local_instant(day, at, zone)


@pytest.mark.parametrize("instant,month_day,latest,following", [
    (utc(2026, 12, 1, 6, 0), 1, utc(2026, 12, 1, 6, 0), utc(2027, 1, 1, 6, 0)),  # exactly due is due
    (utc(2026, 12, 1, 5, 59, 59), 1, utc(2026, 11, 1, 6, 0), utc(2026, 12, 1, 6, 0)),
    (utc(2027, 1, 5), 10, utc(2026, 12, 10, 6, 0), utc(2027, 1, 10, 6, 0)),
    (utc(2026, 12, 31, 12, 0), 28, utc(2026, 12, 28, 6, 0), utc(2027, 1, 28, 6, 0)),
    (utc(2027, 3, 2), 28, utc(2027, 2, 28, 6, 0), utc(2027, 3, 28, 6, 0)),
    # 00:30 on 1 December in Istanbul is still November in UTC.
    (utc(2026, 11, 30, 21, 30), 1, utc(2026, 11, 1, 6, 0), utc(2026, 12, 1, 6, 0)),
])
def test_monthly_due_instants(instant, month_day, latest, following):
    assert monthly_due_instants(instant, month_day, time(9, 0), "Europe/Istanbul") == (latest, following)


def test_monthly_due_instants_follow_the_local_month():
    instant = utc(2026, 11, 30, 21, 30)
    assert monthly_due_instants(instant, 1, time(0, 15), "Europe/Istanbul") == (
        utc(2026, 11, 30, 21, 15), utc(2026, 12, 31, 21, 15))
    assert monthly_due_instants(instant, 1, time(0, 15), "UTC") == (utc(2026, 11, 1, 0, 15), utc(2026, 12, 1, 0, 15))


@pytest.mark.parametrize("month_day", [0, 29, -1, True, 1.0, "1", None])
def test_monthly_due_instants_reject_other_days(month_day):
    with pytest.raises(ValueError):
        monthly_due_instants(utc(2026, 12, 1), month_day, time(9, 0), "UTC")


def test_monthly_due_instants_reject_naive_instants_and_unknown_zones():
    for instant, zone in ((datetime(2026, 12, 1), "UTC"), (utc(2026, 12, 1), "Mars/Olympus")):
        with pytest.raises(ValueError):
            monthly_due_instants(instant, 1, time(9, 0), zone)
