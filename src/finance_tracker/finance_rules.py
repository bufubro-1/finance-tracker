"""Pure exact wealth, savings and date rules (TASK-002).

Standard library only: no Django, ORM, UI, clock reads, network or floats.
Money is an int of minor units at the currency scale (range 0..±(2**63-1); -2**63 is rejected on purpose).
Quantities and prices are Decimal with at most 8 fractional digits; a price is
in major units of the reporting currency (cash in that currency has price 1).
Inputs may be str, Decimal or int (an int money/price/quantity is a whole major
unit); float, bool, NaN and infinity are rejected. Nothing is rounded silently:
a value with more written fractional digits than allowed is rejected, trailing
zeros included ("1.500" is not a 2-digit amount). Authority: BR-001/002/005/009/011/017/018/020, OQ-002 defaults (DEC-036).
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import (
    ROUND_HALF_EVEN, Context, Decimal, DivisionByZero, Inexact, InvalidOperation,
    Overflow, Rounded, localcontext,
)
from enum import Enum
from types import MappingProxyType
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_MINOR = 2**63 - 1
MAX_FRACTION_DIGITS = 8
STALE_PRICE_DAYS = 7
PROFILE_REVIEW_DAYS = 30
_MAX_ADJUSTED = 30  # rejects absurd magnitudes before any exact arithmetic
_CURRENCY_SCALES = {"TRY": 2, "USD": 2, "EUR": 2, "GBP": 2, "JPY": 0, "KWD": 3}
CURRENCY_SCALES = MappingProxyType(_CURRENCY_SCALES)  # read-only view for persistence constraints
_PLAIN_DECIMAL = re.compile(r"[0-9]+(?:\.[0-9]+)?")
# Every Decimal operation runs in this context: wide enough to be exact, and any
# rounding raises (Inexact/Rounded) instead of happening silently (BR-011).
_EXACT = Context(prec=200, traps=[Inexact, Rounded, InvalidOperation, DivisionByZero, Overflow])


def currency_scale(code):
    if type(code) is not str or code not in _CURRENCY_SCALES:
        raise ValueError("Unknown currency code.")
    return _CURRENCY_SCALES[code]


def _check_minor(value, *, minimum=0, name="amount"):
    if type(value) is not int or not minimum <= value <= MAX_MINOR:
        raise ValueError(f"{name} must be an integer in {minimum}..{MAX_MINOR}.")
    return value


def _to_decimal(value):
    """Exact nonnegative finite Decimal from str/Decimal/int; never from float or bool."""
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError("Float and bool values are not accepted.")
    if isinstance(value, str):
        text = value.strip()
        if len(text) > 64 or not _PLAIN_DECIMAL.fullmatch(text):
            raise ValueError("Enter a plain nonnegative decimal number.")
        value = Decimal(text)
    elif isinstance(value, int):
        value = Decimal(value)
    elif not isinstance(value, Decimal):
        raise ValueError("Unsupported number type.")
    if not value.is_finite():
        raise ValueError("NaN and infinity are not accepted.")
    if value.is_signed():
        if value != 0:
            raise ValueError("Negative values are not accepted.")
        value = value.copy_abs()  # -0
    if value != 0 and value.adjusted() > _MAX_ADJUSTED:
        raise ValueError("Value is too large.")
    return value  # unchanged: the written exponent is the digit count


def _fraction_digits(value):
    return max(-value.as_tuple().exponent, 0)


def parse_decimal(value):
    """Quantity or price: exact Decimal, nonnegative, at most 8 fractional digits."""
    number = _to_decimal(value)
    if _fraction_digits(number) > MAX_FRACTION_DIGITS:
        raise ValueError("At most 8 fractional digits are allowed.")
    return number


def parse_money_minor(value, currency):
    """Nonnegative money amount to int minor units at the currency scale."""
    scale = currency_scale(currency)
    number = _to_decimal(value)
    if _fraction_digits(number) > scale:
        raise ValueError(f"{currency} allows at most {scale} fractional digits.")
    with localcontext(_EXACT):
        minor = number.scaleb(scale)
    return _check_minor(int(minor), name="Amount")


def _scale(scale):
    if type(scale) is not int or not 0 <= scale <= 18:
        raise ValueError("Scale must be an integer from 0 to 18.")
    return scale


def holding_value_minor(quantity, price, scale):
    """Exact quantity*price rounded half-even to the minor unit, once per holding (BR-002)."""
    scale = _scale(scale)
    quantity, price = parse_decimal(quantity), parse_decimal(price)
    with localcontext(_EXACT):  # product of two <=39-digit values is exact
        scaled = (quantity * price).scaleb(scale)
    with localcontext(Context(prec=200, rounding=ROUND_HALF_EVEN)):  # the only rounding
        minor = scaled.quantize(Decimal(1))
    return _check_minor(int(minor), name="Holding value")


@dataclass(frozen=True)
class WealthTotal:
    known_minor: int
    unknown_count: int

    @property
    def complete(self):
        return self.unknown_count == 0


def total_wealth(values):
    """Sum priced values (int minor units); None means unpriced/unknown, never zero.

    Liabilities and goal links are not inputs: liabilities are excluded and goal
    links add no assets (BR-005). Per-holding rounding happens before this sum.
    """
    known = unknown = 0
    for value in values:
        if value is None:
            unknown += 1
        else:
            known = _check_minor(known + _check_minor(value, name="Value"), name="Total")
    return WealthTotal(known, unknown)


@dataclass(frozen=True)
class GoalProgress:
    known_minor: int
    unknown_count: int
    remaining_minor: int
    excess_minor: int
    tenths: int  # tenths of a percent for the bar, 0..1000


def goal_progress(target_minor, values):
    """Progress of linked account values towards a target (BR-020); None is unknown, as in total_wealth.

    The share is cut, never rounded up, so 1000 means that the target is reached.
    """
    _check_minor(target_minor, minimum=1, name="Target")
    total = total_wealth(values)
    known = total.known_minor
    return GoalProgress(
        known, total.unknown_count, max(target_minor - known, 0), max(known - target_minor, 0),
        min(known * 1000 // target_minor, 1000),
    )


def distribution_shares(values):
    """Percentages with one decimal that sum to exactly 100.0; None without a positive total (FR-014).

    Largest-remainder method in integer tenths; equal remainders go to the earlier item.
    The total may pass MAX_MINOR here because it is never shown or stored.
    """
    values = [_check_minor(value, name="Value") for value in values]
    total = sum(values)
    if total == 0:
        return None
    tenths, remainders = zip(*(divmod(value * 1000, total) for value in values))
    tenths = list(tenths)
    by_remainder = sorted(range(len(values)), key=lambda index: -remainders[index])  # stable sort
    for index in by_remainder[:1000 - sum(tenths)]:
        tenths[index] += 1
    return [Decimal(count).scaleb(-1) for count in tenths]


class MovementKind(Enum):
    CONTRIBUTION = "contribution"
    WITHDRAWAL = "withdrawal"
    INTERNAL = "internal"


def net_external_contributions(movements):
    """Contributions minus withdrawals; internal movements add zero (BR-017)."""
    net = 0
    for kind, amount in movements:
        if not isinstance(kind, MovementKind):
            raise ValueError("Unknown movement kind.")
        _check_minor(amount, minimum=1, name="Movement amount")
        if kind is MovementKind.CONTRIBUTION:
            net += amount
        elif kind is MovementKind.WITHDRAWAL:
            net -= amount
        if abs(net) > MAX_MINOR:
            raise ValueError("Net contributions overflow ±(2**63-1).")
    return net


class AttributionStatus(Enum):
    SUPPORTED = "supported"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Attribution:
    """Residual = end - start - net external contributions; other effects, not profit or return."""
    status: AttributionStatus
    residual_minor: "int | None"


def attribute_change(start_minor, end_minor, net_minor, *, interval_complete, comparable_coverage):
    _check_minor(start_minor, name="Start")
    _check_minor(end_minor, name="End")
    if type(net_minor) is not int or abs(net_minor) > MAX_MINOR:
        raise ValueError("Net must be an integer within ±(2**63-1).")
    if type(interval_complete) is not bool or type(comparable_coverage) is not bool:
        raise ValueError("Completeness flags must be bool.")
    if not (interval_complete and comparable_coverage):
        return Attribution(AttributionStatus.UNKNOWN, None)
    residual = end_minor - start_minor - net_minor
    if abs(residual) > MAX_MINOR:
        raise ValueError("Residual overflows ±(2**63-1).")
    return Attribution(AttributionStatus.SUPPORTED, residual)


def _zone(timezone_name):
    try:
        return ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError, TypeError, OSError):
        raise ValueError("Unknown timezone.") from None


def local_date(instant, timezone_name):
    """The User's local calendar date for an aware instant and an IANA zone name."""
    if not isinstance(instant, datetime) or instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("An aware datetime is required.")
    return instant.astimezone(_zone(timezone_name)).date()


def _check_date(value):
    if type(value) is not date:
        raise ValueError("A plain date is required.")
    return value


def local_instant(day, at, timezone_name):
    """UTC instant of a local wall time: the first one of a repeated time, the end of the gap for a skipped one (BR-022)."""
    if type(at) is not time or at.tzinfo is not None:
        raise ValueError("A plain time is required.")
    zone = _zone(timezone_name)
    local = datetime.combine(_check_date(day), at.replace(fold=0))
    while True:
        instant = local.replace(tzinfo=zone).astimezone(timezone.utc)
        if instant.astimezone(zone).replace(tzinfo=None) == local:
            return instant
        local = local.replace(second=0, microsecond=0) + timedelta(minutes=1)  # gaps end on a whole minute


def monthly_due_instants(instant, month_day, at, timezone_name):
    """(latest due <= instant, next due > instant) of a monthly schedule in the User's zone (BR-022)."""
    if type(month_day) is not int or not 1 <= month_day <= 28:
        raise ValueError("month_day must be an integer in 1..28.")
    first = local_date(instant, timezone_name).replace(day=1)
    before, this, after = (
        local_instant(month.replace(day=month_day), at, timezone_name)
        for month in (first - timedelta(days=1), first, first + timedelta(days=31))
    )
    return (this, after) if this <= instant else (before, this)


def is_price_stale(effective_date, today):
    """True when a manual price is older than 7 calendar days (DEC-036, BR-013, FR-050)."""
    return (_check_date(today) - _check_date(effective_date)).days > STALE_PRICE_DAYS


def is_profile_review_due(reviewed_on, today):
    """True when the last explicit profile review is more than 30 calendar days old (DEC-055, BR-013)."""
    return (_check_date(today) - _check_date(reviewed_on)).days > PROFILE_REVIEW_DAYS


def recurring_due_dates(after, through, *, weekday=None, month_day=None):
    """Ascending matching dates with after < d <= through (BR-026); never overflows date.max."""
    _check_date(after)
    _check_date(through)
    if (weekday is None) == (month_day is None):
        raise ValueError("Specify exactly one of weekday or month_day.")
    if weekday is not None:
        if type(weekday) is not int or not 1 <= weekday <= 7:
            raise ValueError("weekday must be an ISO weekday in 1..7.")
    else:
        if type(month_day) is not int or not 1 <= month_day <= 28:
            raise ValueError("month_day must be an integer in 1..28.")
    if after >= through:
        return []
    out = []
    if weekday is not None:
        delta = (weekday - after.isoweekday()) % 7 or 7
        if (through - after).days < delta:
            return []
        current = after + timedelta(days=delta)
        while True:
            out.append(current)
            if (through - current).days < 7:
                break
            current = current + timedelta(days=7)
        return out
    year, month = after.year, after.month
    if after.day >= month_day:
        if month == 12:
            if year == date.max.year:
                return []
            year, month = year + 1, 1
        else:
            month += 1
    current = date(year, month, month_day)
    while current <= through:
        out.append(current)
        if month == 12:
            if year == date.max.year:
                break
            year, month = year + 1, 1
        else:
            month += 1
        current = date(year, month, month_day)
    return out


def previous_month(day):
    """First and last day of the calendar month before the one a local day belongs to (FR-043)."""
    end = _check_date(day).replace(day=1) - timedelta(days=1)
    return end.replace(day=1), end


def monthly_opportunities(today, deadline):
    """12*(dy)+dm+1 for a deadline that is not before today (BR-009); raises when overdue."""
    if _check_date(deadline) < _check_date(today):
        raise ValueError("Deadline is overdue.")
    return 12 * (deadline.year - today.year) + deadline.month - today.month + 1


class SavingStatus(Enum):
    FUNDED = "funded"
    PLAN = "plan"
    OVERDUE = "overdue"


@dataclass(frozen=True)
class MonthlySaving:
    status: SavingStatus
    amount_minor: "int | None"  # None only when OVERDUE
    remaining_minor: int
    opportunities: "int | None"
    qualified: bool  # True when valuation is incomplete


def indicative_monthly_saving(target_minor, progress_minor, today, deadline, *, valuation_complete):
    """Indicative plan only: ceiling(remaining / opportunities) to the minor unit (BR-009/020)."""
    _check_minor(target_minor, name="Target")
    _check_minor(progress_minor, name="Progress")
    if type(valuation_complete) is not bool:
        raise ValueError("valuation_complete must be bool.")
    qualified = not valuation_complete
    remaining = max(target_minor - progress_minor, 0)
    if remaining == 0:
        return MonthlySaving(SavingStatus.FUNDED, 0, 0, None, qualified)
    if _check_date(deadline) < _check_date(today):
        return MonthlySaving(SavingStatus.OVERDUE, None, remaining, None, qualified)
    opportunities = monthly_opportunities(today, deadline)
    amount = -(-remaining // opportunities)  # integer ceiling, no float
    return MonthlySaving(SavingStatus.PLAN, amount, remaining, opportunities, qualified)
