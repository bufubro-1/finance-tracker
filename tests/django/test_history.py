"""TASK-010 part b: immutable wealth history, waiting rule, comparison and confirmation (TC-015/061/069/072).

Figures are calculated by hand in the comments. 2026-12-20 is a Sunday.
"""

from test_fetched_prices import FETCH_SETUP

HISTORY_SETUP = FETCH_SETUP + r'''
from finance_tracker.finance_rules import Attribution, AttributionStatus
from finance_tracker.django_app import services
from finance_tracker.django_app.models import (
    MovementConfirmation, RecurringFlow, SavingsMovement, SnapshotLine, WealthSnapshot)
from finance_tracker.django_app.services import (
    BalanceChange, HoldingChange, MovementChange, capture_snapshots, compare_snapshots, confirm_interval,
    create_recurring_flow, record_balance_update, rename_account, undo_money_flow)
on.disable()  # the provider stays off unless a test turns it on
UNKNOWN = Attribution(AttributionStatus.UNKNOWN, None)

def d(month, day, year=2026):
    return date(year, month, day)
def noon(month, day, minute=0, year=2026):
    return at(year, month, day, 12, minute)
def fresh(row):
    return type(row).objects.get(pk=row.pk)
def points(who=owner):
    """Newest revision per date, oldest date first."""
    return [(p.as_of_date, p.subtotal_minor, p.unknown_count, p.stale_count)
            for p in WealthSnapshot.objects.filter(owner=who, successor__isnull=True).order_by("as_of_date")]
def dates(who=owner):
    return [row[0] for row in points(who)]
def tip(day, who=owner):
    return WealthSnapshot.objects.get(owner=who, as_of_date=day, successor__isnull=True)
def lines(snapshot):
    return list(snapshot.lines.order_by("account_id", "pk"))
def flow(acc, direction, amount, when):
    return record_money_flow(acc.owner, account_id=acc.pk, expected_version=fresh(acc).version, direction=direction,
                             amount=amount, submission_key=uuid4(), clock=when)
def undo(movement, when):
    return undo_money_flow(movement.owner, movement_id=movement.pk, expected_version=fresh(movement.account).version,
                           submission_key=uuid4(), clock=when)
def archive(acc, archived, when):
    return set_account_archived(acc.owner, account_id=acc.pk, expected_version=fresh(acc).version, archived=archived, clock=when)
def price(asset, value, day, when=None):
    latest = PriceObservation.objects.filter(asset=asset).order_by("-pk").values_list("pk", flat=True).first() or 0
    return record_price(asset.owner, asset_id=asset.pk, expected_latest_id=latest, unit_price=value,
                        effective_date=day, submission_key=uuid4(), clock=when or at(2030, 1, 1)).price
def visit(when, who=owner):
    prepare_read(who, clock=when)
def compare(start, end, when=None, who=owner):
    return compare_snapshots(who, start=start, end=end, clock=when or at(2026, 12, 20))
def confirm(start, end, when=None, who=owner):
    when = when or at(2026, 12, 20)
    return confirm_interval(who, start=start, end=end, expected_digest=compare(start, end, when, who)["digest"], clock=when)
def reasons(result):
    names = {text: name for name, text in services.UNKNOWN_REASONS.items()}
    return {names[text] for text in result["reasons"]}
def supported(minor):
    return Attribution(AttributionStatus.SUPPORTED, minor)
'''

# TC-061: 9000 TL + 10 EUR x 100 = 10000 on 1 December; 1000 TL added on the 5th; 10 EUR x 120 on the 10th = 11200.
EXAMPLE = HISTORY_SETUP + r'''
tl = make_account(owner, "TL", "TRY", "9000", noon(12, 1))
euro = make_account(owner, "Euro", "EUR", "10", noon(12, 1))
eur = asset_for(owner, "EUR")
price(eur, "100", d(12, 1))
visit(noon(12, 1, 5))
added = flow(tl, "add", "1000", noon(12, 5)).movement
price(eur, "120", d(12, 10))
visit(noon(12, 10, 5))
START, END = d(12, 1), d(12, 10)
late = noon(12, 10, 30)
'''


def test_example_residual_is_known_only_after_confirmation(run_django, migrated_prototype):
    run_django(EXAMPLE + r'''
assert points() == [(d(12, 1), 1000000, 0, 0), (d(12, 5), 1100000, 0, 0), (d(12, 10), 1120000, 0, 0)]
before = compare(START, END, late)
assert (before["change_minor"], before["net_minor"]) == (120000, 100000)
assert before["attribution"] == UNKNOWN and reasons(before) == {"unconfirmed"} and not before["confirmed"]
assert before["change"] == "+1,200.00" and before["net"] == "+1,000.00" and before["residual"] is None

first = confirm(START, END, late)
after = compare(START, END, late)
assert after["attribution"] == supported(20000) and after["reasons"] == [] and after["confirmed"]
assert after["residual"] == "+200.00" and type(after["attribution"].residual_minor) is int
# Idempotent, and only for exactly these two points.
assert confirm(START, END, late).pk == first.pk and MovementConfirmation.objects.count() == 1
assert compare(START, d(12, 5), late)["attribution"] == UNKNOWN
assert compare(d(12, 5), END, late)["net_minor"] == 0  # the start day itself does not belong to the interval

# Undo on the same day: unknown at once, also before the point of today is updated.
undo(added, late)
gone = compare(START, END, late)
assert gone["net_minor"] == 0 and gone["attribution"] == UNKNOWN and "unconfirmed" in reasons(gone)
visit(noon(12, 10, 31))
# 9000 + 1200 = 10200: the fall of the balance is in the new revision, the point of the 5th stays.
assert points() == [(d(12, 1), 1000000, 0, 0), (d(12, 5), 1100000, 0, 0), (d(12, 10), 1020000, 0, 0)]
assert reasons(compare(START, END, noon(12, 10, 32))) == {"unconfirmed"}
confirm(START, END, noon(12, 10, 32))
assert compare(START, END, noon(12, 10, 32))["attribution"] == supported(20000)
''')


def test_changed_records_end_a_confirmation(run_django, migrated_prototype):
    run_django(EXAMPLE + r'''
confirm(START, END, late)
assert compare(START, END, late)["confirmed"]
# A second contribution today: known again only after the point is updated and confirmed again.
flow(tl, "add", "50", noon(12, 10, 35))
moved = compare(START, END, noon(12, 10, 36))
assert moved["net_minor"] == 105000 and moved["attribution"] == UNKNOWN
assert reasons(moved) == {"unconfirmed", "unreflected"}
visit(noon(12, 10, 37))
assert reasons(compare(START, END, noon(12, 10, 38))) == {"unconfirmed"}
confirm(START, END, noon(12, 10, 38))
assert compare(START, END, noon(12, 10, 38))["attribution"] == supported(20000)

# A corrected source row of the start point (its price) ends it as well; the saved figures do not move.
price(eur, "101", START, noon(12, 10, 40))
corrected = compare(START, END, noon(12, 10, 41))
assert reasons(corrected) == {"unconfirmed"} and corrected["change_minor"] == 125000
assert tip(START).subtotal_minor == 1000000
''')


def test_a_flow_the_point_of_its_day_never_saw_keeps_attribution_unknown(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
tl = make_account(owner, "TL", "TRY", "1000", noon(12, 1))
visit(noon(12, 1, 5)); visit(noon(12, 8)); visit(noon(12, 10))
# Money is added at 23:59 Istanbul time on the 10th and the next page opens after midnight.
flow(tl, "add", "100", at(2026, 12, 10, 20, 59))
visit(at(2026, 12, 10, 21, 1))
assert points() == [(d(12, 1), 100000, 0, 0), (d(12, 8), 100000, 0, 0), (d(12, 10), 100000, 0, 0), (d(12, 11), 110000, 0, 0)]
when = noon(12, 11)
for start, end, net in ((d(12, 1), d(12, 10), 10000), (d(12, 10), d(12, 11), 0)):
    confirm(start, end, when)
    result = compare(start, end, when)
    # A figure of -100 and of +100 would be wrong in these two intervals.
    assert result["confirmed"] and result["net_minor"] == net and result["attribution"] == UNKNOWN
    assert reasons(result) == {"unreflected"}
confirm(d(12, 1), d(12, 11), when)
assert compare(d(12, 1), d(12, 11), when)["attribution"] == supported(0)
# An explanation added later to an older balance changes no point, so it is no such case.
record_balance_update(owner, changes=[BalanceChange(tl.pk, fresh(tl).version, "1000", d(12, 7), movement=MovementChange("contribution", "30"))],
                      submission_key=uuid4(), clock=noon(12, 11, 5))
assert reasons(compare(d(12, 1), d(12, 11), noon(12, 11, 6))) == {"unconfirmed"}
assert reasons(compare(d(12, 1), d(12, 8), noon(12, 11, 6))) == {"unconfirmed", "unreflected"}
''')


def test_a_withdrawn_flow_inside_only_one_point_keeps_attribution_unknown(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
def judge(start, end, when, who=owner):
    confirm(start, end, when, who)
    result = compare(start, end, when, who)
    assert result["confirmed"]
    return result["change_minor"], reasons(result), result["attribution"].residual_minor
def fresh_owner(name, unit="TRY", amount="1000"):
    u = User.objects.create_user(f"{name}@example.invalid", password); set_reporting_currency(u, "TRY")
    return u, make_account(u, "Hesap", unit, amount, noon(12, 1))
def correct(acc, day, amount, when, **extra):
    holdings = (HoldingChange(asset_for(acc.owner, acc.unit).pk, amount),) if acc.unit != "TRY" else ()
    return record_balance_update(acc.owner, changes=[BalanceChange(
        acc.pk, fresh(acc).version, None if holdings else amount, day, extra.get("reason", "Düzeltme"), holdings=holdings,
        movement=extra.get("movement"))], submission_key=uuid4(), clock=when).movements
ONE = {"withdrawn"}

# 1000 added and saved on the 5th, undone on the 6th. Neither movement date lies in (5, 6].
u, tl = fresh_owner("undo")
visit(noon(12, 1, 5), u); visit(noon(12, 4), u)
added = flow(tl, "add", "1000", noon(12, 5)).movement; visit(noon(12, 5, 5), u)
visit(noon(12, 5, 6), u); undo(added, noon(12, 6)); visit(noon(12, 6, 5), u); visit(noon(12, 7), u)
late = noon(12, 7, 5)
assert judge(d(12, 4), d(12, 5), late, u) == (100000, ONE, None)
assert judge(d(12, 5), d(12, 6), late, u) == (-100000, ONE, None)
assert judge(d(12, 5), d(12, 7), late, u) == (-100000, ONE, None)
assert judge(d(12, 4), d(12, 6), late, u) == (0, set(), 0) and judge(d(12, 6), d(12, 7), late, u) == (0, set(), 0)
# Later flows start from the balance after the undo: 8 -> 9 December is not touched, 5 -> 9 still is.
flow(tl, "add", "30", noon(12, 8)); visit(noon(12, 8, 5), u); visit(noon(12, 9), u)
assert judge(d(12, 6), d(12, 9), noon(12, 9, 5), u) == (3000, set(), 0)
assert judge(d(12, 5), d(12, 9), noon(12, 9, 5), u) == (-97000, ONE, None)
with now_is(noon(12, 9, 5)):
    page = signed_in(u).get("/gecmis/?baslangic=2026-12-05&bitis=2026-12-06").content.decode()
assert services.UNKNOWN_REASONS["withdrawn"] in page and "Bilinmiyor" in page and "onayladınız" in page

# Both points hold the money: flows and balances built on it, then the undo afterwards.
u, tl = fresh_owner("both")
visit(noon(12, 1, 5), u)
added = flow(tl, "add", "500", noon(12, 2)).movement; visit(noon(12, 2, 5), u)
flow(tl, "add", "10", noon(12, 3)); visit(noon(12, 3, 5), u)               # 1510 on top of the 500
correct(tl, d(12, 4), "1600", noon(12, 4), reason=""); visit(noon(12, 4, 5), u)  # the owner's own count, 500 included
undo(added, noon(12, 5)); visit(noon(12, 5, 5), u)                          # 1100
late = noon(12, 5, 6)
assert judge(d(12, 2), d(12, 3), late, u) == (1000, set(), 0) and judge(d(12, 3), d(12, 4), late, u) == (9000, set(), 9000)
assert judge(d(12, 1), d(12, 3), late, u) == (51000, ONE, None) and judge(d(12, 4), d(12, 5), late, u) == (-50000, ONE, None)
assert judge(d(12, 1), d(12, 5), late, u) == (10000, set(), 9000)           # 100 - 10 recorded on the 3rd

# Two undos: the row of the first one does not take out the money of the second.
u, tl = fresh_owner("pair"); visit(noon(12, 1, 5), u)
kept = flow(tl, "add", "500", noon(12, 2)).movement; short = flow(tl, "add", "70", noon(12, 3)).movement; visit(noon(12, 3, 5), u)
undo(short, noon(12, 4)); visit(noon(12, 4, 5), u); undo(kept, noon(12, 5)); visit(noon(12, 5, 5), u); visit(noon(12, 6), u); late = noon(12, 6, 5)
assert judge(d(12, 4), d(12, 5), late, u) == (-50000, ONE, None) and judge(d(12, 3), d(12, 4), late, u) == (-7000, ONE, None)
assert judge(d(12, 1), d(12, 5), late, u) == (0, set(), 0)
# In 2 -> 4 December both points hold the 500 and neither the 70.
assert judge(d(12, 2), d(12, 4), late, u) == (0, set(), 0)

# Undone before the point of its day was saved: no point ever held it.
u, tl = fresh_owner("early"); visit(noon(12, 1, 5), u)
undo(flow(tl, "add", "500", noon(12, 2)).movement, noon(12, 2, 1)); visit(noon(12, 2, 5), u); visit(noon(12, 3), u)
assert judge(d(12, 1), d(12, 2), noon(12, 3, 5), u) == (0, set(), 0) and judge(d(12, 2), d(12, 3), noon(12, 3, 5), u) == (0, set(), 0)
# Undone after the first point of the day, then the point of that day is revised without it.
again = flow(tl, "add", "500", noon(12, 4)).movement; visit(noon(12, 4, 5), u)
assert tip(d(12, 4), u).subtotal_minor == 150000
undo(again, noon(12, 4, 6)); visit(noon(12, 4, 7), u)
assert judge(d(12, 3), d(12, 4), noon(12, 4, 9), u) == (0, set(), 0)

# The other way a movement is withdrawn: the balance it came with is corrected. Cash and a holding (x 40).
for name, unit, scale in (("cash", "TRY", 100), ("held", "EUR", 4000)):
    u, acc = fresh_owner(name, unit)
    if unit == "EUR": price(asset_for(u, unit), "40", d(12, 1))
    visit(noon(12, 1, 5), u)
    movement, = correct(acc, d(12, 2), "1500", noon(12, 2), reason="", movement=MovementChange("contribution", "500")); visit(noon(12, 2, 5), u)
    assert correct(acc, d(12, 2), "1000", noon(12, 3)) == [] and fresh(movement).withdrawn_at is not None
    visit(noon(12, 3, 5), u); visit(noon(12, 4), u); late = noon(12, 4, 5)
    assert judge(d(12, 2), d(12, 3), late, u) == (-500 * scale, ONE, None), name
    assert judge(d(12, 1), d(12, 2), late, u) == (500 * scale, ONE, None), name
    assert judge(d(12, 1), d(12, 3), late, u) == (0, set(), 0) and judge(d(12, 3), d(12, 4), late, u) == (0, set(), 0)

# Corrected under later flows: the flow of the 3rd and the one after the correction still stand on the 500.
u, tl = fresh_owner("deep"); visit(noon(12, 1, 5), u)
correct(tl, d(12, 2), "1500", noon(12, 2), reason="", movement=MovementChange("contribution", "500")); visit(noon(12, 2, 5), u)
flow(tl, "add", "100", noon(12, 3)); visit(noon(12, 3, 5), u)
correct(tl, d(12, 2), "1000", noon(12, 4)); flow(tl, "add", "10", noon(12, 5)); visit(noon(12, 5, 5), u)
late = noon(12, 5, 6)
assert judge(d(12, 2), d(12, 5), late, u) == (11000, set(), 0)
assert judge(d(12, 1), d(12, 5), late, u) == (61000, ONE, None)
# A balance the owner counts himself afterwards ends that.
correct(tl, d(12, 6), "1110", noon(12, 6), reason=""); visit(noon(12, 6, 5), u)
assert judge(d(12, 1), d(12, 6), noon(12, 6, 6), u) == (11000, set(), 0)
assert judge(d(12, 5), d(12, 6), noon(12, 6, 6), u) == (-50000, ONE, None)

# Undone first, and the balance of its day corrected after that: 30 November is saved from the corrected 900.
u = User.objects.create_user("order@example.invalid", password); set_reporting_currency(u, "TRY")
tl = make_account(u, "Hesap", "TRY", "1000", noon(11, 28)); visit(noon(11, 28, 5), u)
added = flow(tl, "add", "500", noon(11, 29)).movement; visit(noon(11, 29, 5), u)
undo(added, noon(12, 2)); correct(tl, d(11, 29), "900", noon(12, 3)); visit(noon(12, 3, 5), u); late = noon(12, 3, 6)
assert judge(d(11, 29), d(11, 30), late, u) == (-60000, ONE, None)
assert judge(d(11, 28), d(11, 30), late, u) == (-10000, set(), -10000)

# A correction whose typed reason is "Geri al" is no undo: the owner's own total of the 3rd stands without the 500.
u, tl = fresh_owner("typed"); visit(noon(12, 1, 5), u)
correct(tl, d(12, 2), "1500", noon(12, 2), reason="", movement=MovementChange("contribution", "500")); visit(noon(12, 2, 5), u)
correct(tl, d(12, 3), "1600", noon(12, 3), reason=""); visit(noon(12, 3, 5), u)
correct(tl, d(12, 2), "1000", noon(12, 4), reason="Geri al"); late = noon(12, 4, 5)
assert judge(d(12, 2), d(12, 3), late, u) == (10000, ONE, None) and judge(d(12, 1), d(12, 3), late, u) == (60000, set(), 60000)

# A corrected leg of a transfer: the point of the 2nd holds it, the one of the 3rd does not.
u, one = fresh_owner("leg"); two = make_account(u, "Diğer", "TRY", "0", noon(12, 1)); visit(noon(12, 1, 5), u)
record_balance_update(u, changes=[
    BalanceChange(one.pk, 1, "800", d(12, 2), movement=MovementChange("internal_out", "200", two.pk)),
    BalanceChange(two.pk, 1, "200", d(12, 2), movement=MovementChange("internal_in", "200", one.pk))], submission_key=uuid4(), clock=noon(12, 2))
visit(noon(12, 2, 5), u); correct(one, d(12, 2), "1000", noon(12, 3)); visit(noon(12, 3, 5), u)
assert judge(d(12, 2), d(12, 3), noon(12, 3, 6), u) == (20000, ONE, None)
# From the 1st neither point holds the corrected leg, but the leg that is left has no counterpart.
assert judge(d(12, 1), d(12, 3), noon(12, 3, 6), u) == (20000, {"transfer"}, None)

# A due flow is posted, the owner then counts the balance, and undoing the flow leaves that count alone.
u, tl = fresh_owner("auto")
create_recurring_flow(u, account_id=tl.pk, name="Aylık", direction="add", amount="500", weekday=None, month_day=2,
                      start_date=d(12, 2), submission_key=uuid4(), clock=noon(12, 1))
visit(noon(12, 1, 5), u); visit(noon(12, 2), u); assert tip(d(12, 2), u).subtotal_minor == 150000
correct(tl, d(12, 3), "1000", noon(12, 3), reason=""); visit(noon(12, 3, 5), u)
undo(SavingsMovement.objects.get(owner=u), noon(12, 4)); visit(noon(12, 4, 5), u); late = noon(12, 4, 6)
assert tip(d(12, 4), u).subtotal_minor == 100000
assert judge(d(12, 2), d(12, 3), late, u) == (-50000, ONE, None)
assert judge(d(12, 1), d(12, 3), late, u) == (0, set(), 0) and judge(d(12, 3), d(12, 4), late, u) == (0, set(), 0)
''')


def test_transfer_legs_must_pair_up_inside_the_interval(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
a = make_account(owner, "A", "TRY", "1000", noon(12, 1)); b = make_account(owner, "B", "TRY", "0", noon(12, 1))
def leg(acc, balance, day, kind, amount, counter, when):
    record_balance_update(owner, changes=[BalanceChange(acc.pk, fresh(acc).version, balance, day, movement=MovementChange(kind, amount, counter.pk))],
                          submission_key=uuid4(), clock=when)
def judge(start, end, when):
    confirm(start, end, when)
    result = compare(start, end, when)
    assert result["confirmed"]
    return result["change_minor"], reasons(result), result["attribution"].residual_minor
visit(noon(12, 1, 5))
leg(a, "800", d(12, 2), "internal_out", "200", b, noon(12, 2)); visit(noon(12, 2, 5))
assert judge(d(12, 1), d(12, 2), noon(12, 2, 6)) == (-20000, {"transfer"}, None)
leg(b, "200", d(12, 3), "internal_in", "200", a, noon(12, 3)); visit(noon(12, 3, 5)); when = noon(12, 3, 6)
assert judge(d(12, 1), d(12, 3), when) == (0, set(), 0)
assert judge(d(12, 1), d(12, 2), when) == (-20000, {"transfer"}, None)  # one leg on each side of the 2nd
assert judge(d(12, 2), d(12, 3), when) == (20000, {"transfer"}, None)

# Another amount, the wrong way round, or one leg for two: none of these is a pair.
leg(a, "700", d(12, 4), "internal_out", "100", b, noon(12, 4)); leg(b, "290", d(12, 4), "internal_in", "90", a, noon(12, 4, 1)); visit(noon(12, 4, 5))
assert judge(d(12, 3), d(12, 4), noon(12, 4, 6)) == (-1000, {"transfer"}, None)
leg(a, "650", d(12, 5), "internal_out", "50", b, noon(12, 5)); leg(b, "240", d(12, 5), "internal_out", "50", a, noon(12, 5, 1)); visit(noon(12, 5, 5))
assert judge(d(12, 4), d(12, 5), noon(12, 5, 6)) == (-10000, {"transfer"}, None)
leg(a, "640", d(12, 6), "internal_out", "10", b, noon(12, 6)); leg(a, "630", d(12, 7), "internal_out", "10", b, noon(12, 7))
leg(b, "250", d(12, 7), "internal_in", "10", a, noon(12, 7, 1)); visit(noon(12, 7, 5))
assert judge(d(12, 5), d(12, 7), noon(12, 7, 6)) == (-1000, {"transfer"}, None)
assert judge(d(12, 6), d(12, 7), noon(12, 7, 6)) == (0, set(), 0)
# Out to B and back from B are two transfers, each with its other leg missing.
leg(a, "600", d(12, 8), "internal_out", "30", b, noon(12, 8)); leg(a, "630", d(12, 9), "internal_in", "30", b, noon(12, 9)); visit(noon(12, 9, 5))
assert judge(d(12, 7), d(12, 9), noon(12, 9, 6)) == (0, {"transfer"}, None)
# With the owner's confirmation missing, both reasons are listed.
visit(noon(12, 10)); assert reasons(compare(d(12, 5), d(12, 10), noon(12, 10, 1))) == {"unconfirmed", "transfer"}
with now_is(noon(12, 10, 1)):
    page = signed_in(owner).get("/gecmis/?baslangic=2026-12-05&bitis=2026-12-10").content.decode()
assert services.UNKNOWN_REASONS["transfer"] in page and services.UNKNOWN_REASONS["unconfirmed"] in page
''')


def test_different_accounts_make_attribution_unknown(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
def unknown_accounts(start, end, when):
    confirm(start, end, when)
    result = compare(start, end, when)
    return result["confirmed"] and result["attribution"] == UNKNOWN and reasons(result) == {"accounts"}
one = make_account(owner, "Bir", "TRY", "1000", noon(12, 1)); visit(noon(12, 1, 5))
two = make_account(owner, "İki", "TRY", "500", noon(12, 3)); visit(noon(12, 3, 5))
assert unknown_accounts(d(12, 1), d(12, 3), noon(12, 3, 9))  # opened
archive(two, True, noon(12, 5)); visit(noon(12, 5, 5))
assert points()[-1] == (d(12, 5), 100000, 0, 0)
assert unknown_accounts(d(12, 3), d(12, 5), noon(12, 5, 9))  # archived
archive(two, False, noon(12, 7)); visit(noon(12, 7, 5))
assert points()[-1] == (d(12, 7), 150000, 0, 0)
assert unknown_accounts(d(12, 5), d(12, 7), noon(12, 7, 9))  # unarchived
# Archived and unarchived in between: the same accounts and the same money at both ends.
confirm(d(12, 3), d(12, 7), noon(12, 7, 9))
assert compare(d(12, 3), d(12, 7), noon(12, 7, 9))["attribution"] == supported(0)

# Opened, emptied by a transfer and archived in between: both ends list the same accounts, but 200 came from outside them.
three = make_account(owner, "Üç", "TRY", "200", noon(12, 8))
record_balance_update(owner, changes=[
    BalanceChange(three.pk, 1, "0", d(12, 9), movement=MovementChange("internal_out", "200", one.pk)),
    BalanceChange(one.pk, fresh(one).version, "1200", d(12, 9), movement=MovementChange("internal_in", "200", three.pk)),
], submission_key=uuid4(), clock=noon(12, 9))
archive(three, True, noon(12, 10)); visit(noon(12, 10, 5))
assert compare(d(12, 7), d(12, 10), noon(12, 10, 9))["change_minor"] == 20000
assert unknown_accounts(d(12, 7), d(12, 10), noon(12, 10, 9))
''')


def test_missing_stale_and_other_currency_endpoints(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
tl = make_account(owner, "TL", "TRY", "100", noon(12, 1))
make_account(owner, "Euro", "EUR", "10", noon(12, 1))
eur = asset_for(owner, "EUR")
visit(noon(12, 1, 5))
price(eur, "40", d(12, 2)); visit(noon(12, 2, 5))
visit(noon(12, 9)); visit(noon(12, 10))
# Without a price only the 100 TL are known. 2 -> 9 December is 7 days (fresh), the 10th is 8 days (stale).
assert points() == [(d(12, 1), 10000, 1, 0), (d(12, 2), 50000, 0, 0), (d(12, 9), 50000, 0, 0), (d(12, 10), 50000, 0, 1)]
cash, held = lines(tip(d(12, 1)))
assert (cash.issue, cash.quantity, cash.value_minor, cash.asset_id, cash.unit) == ("", Decimal("100"), 10000, None, "TRY")
assert (held.issue, held.quantity, held.value_minor, held.unit_price, held.asset_id) == ("missing_price", Decimal("10"), None, None, eur.pk)
stale = lines(tip(d(12, 10)))[1]
assert (stale.issue, stale.stale, stale.value_minor, stale.unit_price, stale.price_date) == ("", True, 40000, Decimal("40"), d(12, 2))
assert stale.price_observation.unit_price == Decimal("40") and stale.holding_observation.quantity == Decimal("10")
when = noon(12, 10, 9)
for start, end, expected in ((d(12, 1), d(12, 2), {"missing"}), (d(12, 9), d(12, 10), {"stale"}),
                             (d(12, 1), d(12, 10), {"missing", "stale"}), (d(12, 2), d(12, 9), set())):
    confirm(start, end, when)
    result = compare(start, end, when)
    assert reasons(result) == expected and (result["attribution"] == UNKNOWN) == bool(expected), (start, end)

# Another calculation version or currency, and a total above the limit.
base = {f.attname: getattr(tip(d(12, 9)), f.attname) for f in WealthSnapshot._meta.concrete_fields if f.attname != "id"}
def copy(day, **changes):
    row = WealthSnapshot.objects.create(**{**base, "as_of_date": day, **changes})
    for line in lines(tip(d(12, 9))):
        line.pk, line.snapshot = None, row
        line.save(force_insert=True)
copy(d(12, 3), calculation_version=99); copy(d(12, 4), currency="USD"); copy(d(12, 5), subtotal_minor=None)
for day, expected, change in ((d(12, 3), {"version"}, 0), (d(12, 4), {"version"}, None), (d(12, 5), {"missing"}, None)):
    confirm(day, d(12, 9), when)
    result = compare(day, d(12, 9), when)
    assert reasons(result) == expected and result["change_minor"] == change and result["attribution"] == UNKNOWN, day
''')


def test_contributions_in_another_unit_use_the_price_of_their_date(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
gold_acc = make_account(owner, "Altın", "gold", "10", noon(12, 1))
euro = make_account(owner, "Euro", "EUR", "100", noon(12, 1))
euro2 = make_account(owner, "Euro 2", "EUR", "100", noon(12, 1))
gold, eur = asset_for(owner, "gold"), asset_for(owner, "EUR")
def net(start, end):
    return net_contributions(owner, start=start, end=end, clock=noon(12, 20))
flow(gold_acc, "add", "0.5", noon(12, 8))
assert net(d(12, 7), d(12, 8)) is None                                  # no price at all
price(gold, "7000", d(12, 9)); assert net(d(12, 7), d(12, 8)) is None    # a later price does not count
wrong = price(gold, "6000", d(12, 1))
assert net(d(12, 7), d(12, 8)) == 300000                                 # 7 days old: 0.5 x 6000
price(gold, "6001.29050525", d(12, 1))
assert net(d(12, 7), d(12, 8)) == 300065                                 # 3000.645252625, rounded once
# 8 days: unknown. 1 December -> 9 December, with the price of the 9th itself replaced by none for the euro.
price(eur, "50", d(12, 1))
taken = flow(euro, "withdraw", "2.50", noon(12, 9)).movement
assert net(d(12, 8), d(12, 9)) is None and net(d(12, 7), d(12, 9)) is None
price(eur, "52", d(12, 9))
assert net(d(12, 8), d(12, 9)) == -13000 and net(d(12, 7), d(12, 9)) == 287065   # -2.5 x 52; 300065 - 13000
undo(taken, noon(12, 10)); assert net(d(12, 8), d(12, 9)) == 0

# Transfers need no price and count zero, also where the price is too old.
record_balance_update(owner, changes=[
    BalanceChange(euro.pk, fresh(euro).version, None, d(12, 20), holdings=(HoldingChange(eur.pk, "90"),), movement=MovementChange("internal_out", "10", euro2.pk)),
    BalanceChange(euro2.pk, fresh(euro2).version, None, d(12, 20), holdings=(HoldingChange(eur.pk, "110"),), movement=MovementChange("internal_in", "10", euro.pk)),
], submission_key=uuid4(), clock=noon(12, 20))
assert net(d(12, 19), d(12, 20)) == 0
# A value below half a kuruş is a known zero; one above the limit is unknown.
price(gold, "6000", d(12, 15))
flow(gold_acc, "add", "0.00000001", noon(12, 16)); assert net(d(12, 15), d(12, 16)) == 0
flow(gold_acc, "add", "99999999999999999", noon(12, 17)); assert net(d(12, 15), d(12, 17)) is None

# The digest names the price that was used, so correcting it ends the confirmation.
u = User.objects.create_user("priced@example.invalid", password); set_reporting_currency(u, "TRY")
acc = make_account(u, "Euro", "EUR", "10", noon(12, 1)); asset = asset_for(u, "EUR")
price(asset, "40", d(12, 1)); visit(noon(12, 1, 5), u)
price(asset, "41", d(12, 4))
flow(acc, "add", "5", noon(12, 5)); price(asset, "50", d(12, 6)); visit(noon(12, 6, 5), u)
confirm(d(12, 1), d(12, 6), noon(12, 6, 9), u)
result = compare(d(12, 1), d(12, 6), noon(12, 6, 9), u)
# 10 x 40 = 400; 15 x 50 = 750; 5 x 41 = 205; 750 - 400 - 205 = 145
assert (result["change_minor"], result["net_minor"], result["attribution"]) == (35000, 20500, supported(14500))
price(asset, "42", d(12, 4), noon(12, 6, 10))
result = compare(d(12, 1), d(12, 6), noon(12, 6, 11), u)
assert result["net_minor"] == 21000 and reasons(result) == {"unconfirmed"} and result["attribution"] == UNKNOWN
# Without a usable price the comparison names that reason too.
flow(acc, "add", "1", noon(12, 15)); visit(noon(12, 15, 5), u)
result = compare(d(12, 6), d(12, 15), noon(12, 15, 9), u)
assert result["net_minor"] is None and result["net"] is None and reasons(result) == {"unconfirmed", "unpriced", "stale"}
''')


def test_absence_over_two_month_ends_with_a_weekly_flow(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
# Opened on 1 October, first visit on Thursday the 15th: nothing is made up for the days before.
tl = make_account(owner, "TL", "TRY", "1000", noon(10, 1))
create_recurring_flow(owner, account_id=tl.pk, name="Haftalık", direction="add", amount="100", weekday=1, month_day=None,
                      start_date=d(10, 15), submission_key=uuid4(), clock=noon(10, 15))
visit(noon(10, 15, 5))
assert points() == [(d(10, 15), 100000, 0, 0)]
back = noon(12, 2)
visit(back)
expected = [
    (d(10, 15), 100000, 0, 0), (d(10, 19), 110000, 0, 0), (d(10, 26), 120000, 0, 0), (d(10, 31), 120000, 0, 0),
    (d(11, 2), 130000, 0, 0), (d(11, 9), 140000, 0, 0), (d(11, 16), 150000, 0, 0), (d(11, 23), 160000, 0, 0),
    (d(11, 30), 170000, 0, 0), (d(12, 2), 170000, 0, 0),
]
assert points() == expected
assert {p.generated_at for p in WealthSnapshot.objects.filter(as_of_date__gt=d(10, 15))} == {back()}
rows = list(WealthSnapshot.objects.order_by("pk").values())
visit(noon(12, 2, 40)); visit(noon(12, 2, 41))
assert list(WealthSnapshot.objects.order_by("pk").values()) == rows
# Every flow is a contribution, so nothing is left over: 700 - 7 x 100.
confirm(d(10, 15), d(12, 2), noon(12, 2, 42))
assert compare(d(10, 15), d(12, 2), noon(12, 2, 42))["attribution"] == supported(0)
''')


def test_a_visit_across_midnight_posts_the_flows_of_the_day_it_saves(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
def setup(name):
    u = User.objects.create_user(f"{name}@example.invalid", password); set_reporting_currency(u, "TRY")
    tl = make_account(u, "TL", "TRY", "1000", noon(12, 9)); make_account(u, "Dolar", "USD", "10", noon(12, 9))
    price(asset_for(u, "USD"), "40", d(12, 9))
    create_recurring_flow(u, account_id=tl.pk, name="Aylık", direction="add", amount="100", weekday=None, month_day=11,
                          start_date=d(12, 11), submission_key=uuid4(), clock=noon(12, 9))
    return u
BEFORE, AFTER = at(2026, 12, 10, 20, 59), at(2026, 12, 10, 21, 0)  # 23:59 on the 10th and 00:00 on the 11th in Istanbul
time = {}
def slow(base, quote, start, end):
    time["now"] = AFTER()  # the price round lasts past midnight
    return {}
on.enable()
u = setup("midnight"); time["now"] = BEFORE()
with patch("finance_tracker.django_app.price_provider.fetch_rates", slow):
    visit(lambda: time["now"], u)
# 1000 + 100 + 10 x 40, as Genel Bakış says at that moment.
assert points(u) == [(d(12, 11), 150000, 0, 0)] and recorded_accounts(u, clock=AFTER)["total_balance"] == "1,500.00"
assert tip(d(12, 11), u).generated_at == AFTER() and SavingsMovement.objects.get(owner=u).effective_date == d(12, 11)

# The clock moves on with every reading; the last resolve and the capture still share one instant.
u = setup("ticking"); ticks = iter(BEFORE() + timedelta(seconds=second) for second in range(10))
seen = {}
def spy(name):
    real = getattr(services, name)
    def call(owner, *, clock):
        seen.setdefault(name, []).append(clock()); return real(owner, clock=lambda: seen[name][-1])
    return patch(f"finance_tracker.django_app.services.{name}", call)
on.disable()
with spy("resolve_due_occurrences"), spy("capture_snapshots"):
    visit(lambda: next(ticks), u)
assert seen["capture_snapshots"] == seen["resolve_due_occurrences"][-1:] and len(set(seen["resolve_due_occurrences"])) == 2

# Busy at the second resolve: the balance may miss a flow, so nothing is saved. Busy only at the first: saved.
busy = UpdateError("x", "busy")
u = setup("busy")
with patch("finance_tracker.django_app.services.resolve_due_occurrences", side_effect=[[], busy]):
    visit(AFTER, u); assert points(u) == []
with patch("finance_tracker.django_app.services.resolve_due_occurrences", side_effect=[busy, []]):
    visit(noon(12, 10), u); assert dates(u) == [d(12, 10)]
''')


def test_revisions_only_today_and_only_for_changed_sources(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
visit(noon(12, 1)); assert points() == []  # no account yet
tl = make_account(owner, "Eski ad", "TRY", "100", noon(12, 1))
euro = make_account(owner, "Euro", "EUR", "10", noon(12, 1)); eur = asset_for(owner, "EUR")
price(eur, "40", d(12, 1))
visit(noon(12, 1, 1)); visit(noon(12, 1, 2))
root = tip(d(12, 1))
assert WealthSnapshot.objects.count() == 1 and root.subtotal_minor == 50000 and root.supersedes_id is None
assert (root.currency, root.minor_unit_scale, root.calculation_version, root.generated_at) == ("TRY", 2, 1, noon(12, 1, 1)())
# A new name alone is no new revision, and the saved line keeps the old one.
rename_account(owner, account_id=tl.pk, expected_version=1, name="Yeni ad")
visit(noon(12, 1, 3)); assert WealthSnapshot.objects.count() == 1
flow(tl, "add", "7", noon(12, 1, 4)); visit(noon(12, 1, 5))
second = tip(d(12, 1))
assert second.supersedes_id == root.pk and second.subtotal_minor == 50700 and WealthSnapshot.objects.count() == 2
assert [line.account_name for line in lines(root)] == ["Eski ad", "Euro"]
assert [line.account_name for line in lines(second)] == ["Yeni ad", "Euro"]
# Archive and unarchive on one day: the third revision equals the second in content and is still saved.
archive(euro, True, noon(12, 1, 6)); visit(noon(12, 1, 7)); assert tip(d(12, 1)).subtotal_minor == 10700
archive(euro, False, noon(12, 1, 8)); visit(noon(12, 1, 9))
assert tip(d(12, 1)).source_digest == second.source_digest and tip(d(12, 1)).subtotal_minor == 50700
assert WealthSnapshot.objects.count() == 4

# The next day an older price and an older balance arrive: the saved day stays, today uses them.
visit(noon(12, 2)); saved = list(WealthSnapshot.objects.filter(as_of_date=d(12, 1)).order_by("pk").values())
saved_lines = list(SnapshotLine.objects.filter(snapshot__as_of_date=d(12, 1)).order_by("pk").values())
price(eur, "50", d(12, 1), noon(12, 2, 1))
record_balance_update(owner, changes=[BalanceChange(tl.pk, fresh(tl).version, "1", d(12, 1), "Düzeltme")], submission_key=uuid4(), clock=noon(12, 2, 2))
visit(noon(12, 2, 3))
assert points() == [(d(12, 1), 50700, 0, 0), (d(12, 2), 50100, 0, 0)]
assert list(WealthSnapshot.objects.filter(as_of_date=d(12, 1)).order_by("pk").values()) == saved
assert list(SnapshotLine.objects.filter(snapshot__as_of_date=d(12, 1)).order_by("pk").values()) == saved_lines
# A price for today, and then its correction, each give today a new revision: 1 + 10 x 51 and 1 + 10 x 52.
for value, subtotal in (("51", 51100), ("52", 52100)):
    price(eur, value, d(12, 2), noon(12, 2, 4)); visit(noon(12, 2, 5)); assert tip(d(12, 2)).subtotal_minor == subtotal
''')


def test_only_records_and_accounts_of_that_date_count(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
tl = make_account(owner, "TL", "TRY", "100", noon(11, 1)); visit(noon(11, 1, 5))
gone = make_account(owner, "Giden", "TRY", "30", noon(11, 10))
archive(gone, True, noon(11, 20))
new = make_account(owner, "Yeni", "TRY", "5", noon(11, 25))
visit(noon(12, 1))
# 10 Nov: 100 + 30. 25 Nov: 100 + 5, as the archived one left on the 20th. The balance of an unopened account never appears.
assert points() == [(d(11, 1), 10000, 0, 0), (d(11, 10), 13000, 0, 0), (d(11, 25), 10500, 0, 0), (d(11, 30), 10500, 0, 0), (d(12, 1), 10500, 0, 0)]
# The archive day itself no longer counts the account; the day before does.
rows = services._load_history(owner, UserSettings.objects.get(owner=owner), d(12, 1))
names = lambda day: [account.name for account, _ in services._value_date(rows, day)]
assert names(d(11, 19)) == ["TL", "Giden"] and names(d(11, 20)) == ["TL"] and names(d(10, 31)) == []

# A legacy account with a second holding, and an account without any balance: unknown, as on Genel Bakış.
u = User.objects.create_user("legacy@example.invalid", password); set_reporting_currency(u, "TRY")
mixed = make_account(u, "Karma", "TRY", "10", noon(12, 1)); empty = Account.objects.create(
    owner=u, name="Boş", normalized_name="boş", unit="EUR", created_at=noon(12, 1)())
coin = Asset.objects.create(owner=u, kind="gold", currency="", unit="ceyrek", karat=22)
HoldingObservation.objects.create(owner=u, account=mixed, asset=coin, batch=UpdateBatch.objects.get(owner=u),
                                  quantity=Decimal(3), effective_date=d(12, 1), recorded_at=NOW)
visit(noon(12, 1, 5), u)
view = recorded_accounts(u, clock=noon(12, 1, 5))
assert points(u) == [(d(12, 1), 1000, 2, 0)] and view["chart"]["unknown"] == 2 and view["total_balance"] == "10.00"
assert [(l.issue, l.value_minor, l.asset_id) for l in lines(tip(d(12, 1), u))] == [("", 1000, None), ("missing_price", None, coin.pk), ("missing_balance", None, None)]

# Every account archived: today gets no point.
archive(tl, True, noon(12, 5)); archive(new, True, noon(12, 5)); visit(noon(12, 5, 5))
assert dates()[-1] == d(12, 1)
''')


def test_overflowing_values_and_totals(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
top = "92233720368547758.07"
make_account(owner, "Bir", "TRY", top, noon(12, 1)); visit(noon(12, 1, 1))
assert points() == [(d(12, 1), 2**63 - 1, 0, 0)]
make_account(owner, "İki", "TRY", "0.01", noon(12, 1)); visit(noon(12, 1, 2))
assert points() == [(d(12, 1), None, 0, 0)]
u = User.objects.create_user("over@example.invalid", password); set_reporting_currency(u, "TRY")
make_account(u, "Altın", "gold", "99999999999999999", noon(12, 1)); price(asset_for(u, "gold"), "6000", d(12, 1))
visit(noon(12, 1, 1), u)
line, = lines(tip(d(12, 1), u))
assert points(u) == [(d(12, 1), 0, 1, 0)] and (line.issue, line.value_minor, line.unit_price) == ("overflow", None, Decimal("6000"))
# Nothing at all is known here, so the page shows no zero.
with now_is(noon(12, 1, 3)):
    page = signed_in(u).get("/gecmis/").content.decode()
    assert "0.00" not in page and "Bilinmiyor" in page
    page = signed_in().get("/gecmis/").content.decode()
    assert "2026-12-01 1 kez güncellendi Desteklenen sınırın üstünde —" in " ".join(re.sub(r"<[^>]*>", " ", page).split())
    assert "Tam" not in re.search(r"<tbody>.*?</tbody>", page, re.S)[0]
''')


WAIT = HISTORY_SETUP + r'''
# 10 EUR since 1 November, priced on the 10th; the last day of November then has only a 20 days old price.
euro = make_account(owner, "Euro", "EUR", "10", noon(11, 1)); eur = asset_for(owner, "EUR")
price(eur, "40", d(11, 10)); visit(noon(11, 10, 5))
assert points() == [(d(11, 10), 40000, 0, 0)]
MONTH_END = d(11, 30)
ERROR = PriceProviderError()
'''


def test_waiting_with_the_provider_off_ends_after_seven_days(run_django, migrated_prototype):
    run_django(WAIT + r'''
visit(noon(12, 7)); assert dates() == [d(11, 10), d(12, 7)]           # 7 days old
visit(noon(12, 8)); assert points()[1] == (MONTH_END, 40000, 0, 1)    # 8 days old: saved with its old price
price(eur, "45", MONTH_END, noon(12, 8, 5)); visit(noon(12, 8, 6))
assert points()[1] == (MONTH_END, 40000, 0, 1)                        # and never changed again

# With a price of at most 7 days there is nothing to wait for. Day 7 and day 8 before the month end.
for name, day, waits in (("seven", 23, False), ("eight", 22, True)):
    u = User.objects.create_user(f"{name}@example.invalid", password); set_reporting_currency(u, "TRY")
    make_account(u, "Euro", "EUR", "10", noon(11, 1)); price(asset_for(u, "EUR"), "41", d(11, day))
    visit(noon(11, 1, 5), u); visit(noon(12, 1), u)
    assert (MONTH_END in dates(u)) != waits, name
# A missing price waits the same way; an emptied account does not wait.
u = User.objects.create_user("missing@example.invalid", password); set_reporting_currency(u, "TRY")
acc = make_account(u, "Euro", "EUR", "10", noon(11, 1)); visit(noon(11, 1, 5), u)
visit(noon(12, 7), u); assert dates(u) == [d(11, 1), d(12, 7)]
visit(noon(12, 8), u); assert points(u)[1] == (MONTH_END, 0, 1, 0)
u = User.objects.create_user("empty@example.invalid", password); set_reporting_currency(u, "TRY")
acc = make_account(u, "Euro", "EUR", "10", noon(11, 1)); visit(noon(11, 1, 5), u)
flow(acc, "withdraw", "10", noon(11, 15)); visit(noon(12, 1), u)
assert points(u)[1:] == [(d(11, 15), 0, 0, 0), (MONTH_END, 0, 0, 0), (d(12, 1), 0, 0, 0)]
''')


def test_a_fetched_price_completes_a_waiting_date(run_django, migrated_prototype):
    run_django(WAIT + r'''
on.enable()
with provider(EUR={MONTH_END: "44", d(12, 1): "44.5", d(12, 3): "45"}) as fake:
    visit(noon(12, 3))
    assert fake.calls == [("EUR", "TRY", d(11, 23), d(12, 3))]  # seven days before the date that waits
assert points() == [(d(11, 10), 40000, 0, 0), (MONTH_END, 44000, 0, 0), (d(12, 3), 45000, 0, 0)]
assert [row[1] for row in stored()] == [d(11, 10), MONTH_END, d(12, 3)]  # the 1st was not needed
# Nothing waits any more, so the next round asks for the last days only.
with provider() as fake:
    visit(noon(12, 20)); assert fake.calls == [("EUR", "TRY", d(12, 14), d(12, 20))]
''')


def test_a_past_date_takes_the_newest_rate_of_the_seven_days_before_it(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
def holder(name):
    u = User.objects.create_user(f"{name}@example.invalid", password); set_reporting_currency(u, "TRY")
    acc = make_account(u, "Euro", "EUR", "10", noon(5, 1)); price(asset_for(u, "EUR"), "40", d(5, 1)); capture_snapshots(u, clock=noon(5, 1, 5))
    return u, acc
on.enable()
# 31 May 2026 is a Sunday: Friday's rate values it, under its own date. 10 x 44 = 440, not stale.
u, acc = holder("sunday")
with provider(EUR={d(5, 28): "43", d(5, 29): "44", d(6, 1): "45"}) as fake:
    visit(noon(6, 1), u); assert fake.calls == [("EUR", "TRY", d(5, 24), d(6, 1))]
assert points(u) == [(d(5, 1), 40000, 0, 0), (d(5, 31), 44000, 0, 0), (d(6, 1), 45000, 0, 0)]
assert [row[1:3] for row in stored(u)] == [(d(5, 1), "40"), (d(5, 29), "44"), (d(6, 1), "45")]
assert lines(tip(d(5, 31), u))[0].price_date == d(5, 29)

# Two waiting dates and today are served by one rate, written once. 10 and 12 EUR x 44.
u, acc = holder("twice")
record_balance_update(u, changes=[BalanceChange(acc.pk, 1, None, d(5, 30), holdings=(HoldingChange(asset_for(u, "EUR").pk, "12"),))], submission_key=uuid4(), clock=noon(5, 30))
with provider(EUR={d(5, 29): "44"}) as fake:
    visit(noon(6, 1), u); assert fake.calls == [("EUR", "TRY", d(5, 23), d(6, 1))]
    visit(noon(6, 1, 40), u); assert fake.calls[1:] == [("EUR", "TRY", d(5, 26), d(6, 1))]
assert [row[1:3] for row in stored(u)] == [(d(5, 1), "40"), (d(5, 29), "44")]
assert points(u)[1:] == [(d(5, 30), 52800, 0, 0), (d(5, 31), 52800, 0, 0), (d(6, 1), 52800, 0, 0)]

# The oldest rate that serves 31 May is of the 24th. One of the 23rd is stale, and one of the next day is not its price.
for name, day, served in (("seventh", d(5, 24), True), ("eighth", d(5, 23), False)):
    u, acc = holder(name)
    with provider(EUR={day: "44", d(6, 1): "45"}):
        visit(noon(6, 2), u); assert (d(5, 31) in dates(u)) == served, name
        assert [row[1] for row in stored(u)] == [d(5, 1), *([day] if served else []), d(6, 1)], name
        visit(noon(6, 8), u)  # eight days old and answered: the waiting rule as before
    assert points(u)[1] == ((d(5, 31), 44000, 0, 0) if served else (d(5, 31), 40000, 0, 1)), name
# Rows older than the newest are saved only where a past date needs them, and an own rate of the day wins.
u, acc = holder("own")
with provider(EUR={d(5, 28): "42", d(5, 29): "43", d(5, 31): "44", d(6, 1): "45"}):
    visit(noon(6, 1), u)
assert [row[1] for row in stored(u)] == [d(5, 1), d(5, 31), d(6, 1)] and points(u)[1] == (d(5, 31), 44000, 0, 0)
''')


def test_a_holding_emptied_on_a_waiting_date_gets_a_price_for_its_withdrawal(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
euro = make_account(owner, "Euro", "EUR", "10", noon(11, 1)); eur = asset_for(owner, "EUR"); price(eur, "40", d(11, 1))
make_account(owner, "TL", "TRY", "5", noon(11, 1)); visit(noon(11, 1, 5))
flow(euro, "withdraw", "10", noon(11, 16))
on.enable()
with provider(EUR={d(11, 13): "42"}) as fake:
    visit(noon(11, 18)); assert fake.calls == [("EUR", "TRY", d(11, 9), d(11, 18))]
    # The point needs no price and did not wait. 16 November is a Monday; its rate was Friday's: -10 x 42.
    assert points()[1] == (d(11, 16), 500, 0, 0)
    result = compare(d(11, 1), d(11, 16), noon(11, 18, 5))
    assert result["net_minor"] == -42000 and reasons(result) == {"unconfirmed"}
    visit(noon(11, 18, 50)); assert fake.calls[1:] == [("EUR", "TRY", d(11, 12), d(11, 18))]
    # On 30 November the holding has been empty for two weeks: nothing to value, nothing to ask for.
    visit(noon(12, 1)); assert fake.calls[2:] == [("EUR", "TRY", d(11, 25), d(12, 1))] and d(11, 30) in dates()

# A failed round does not hold the point back either.
u = User.objects.create_user("failing@example.invalid", password); set_reporting_currency(u, "TRY")
acc = make_account(u, "Euro", "EUR", "10", noon(11, 1)); price(asset_for(u, "EUR"), "40", d(11, 1))
with provider(EUR=PriceProviderError()) as fake:
    visit(noon(11, 1, 5), u); flow(acc, "withdraw", "10", noon(11, 16)); visit(noon(11, 18), u)
    assert fake.calls[-1][2] == d(11, 9) and points(u)[1] == (d(11, 16), 0, 0, 0)
# With a fresh price of its own there is nothing to ask for.
u = User.objects.create_user("priced@example.invalid", password); set_reporting_currency(u, "TRY")
acc = make_account(u, "Euro", "EUR", "10", noon(11, 1)); price(asset_for(u, "EUR"), "40", d(11, 9))
with provider() as fake:
    visit(noon(11, 9), u); flow(acc, "withdraw", "10", noon(11, 16)); visit(noon(11, 18), u)
    assert fake.calls[-1] == ("EUR", "TRY", d(11, 12), d(11, 18))
''')


def test_waiting_with_the_provider_on_needs_a_round_that_could_answer(run_django, migrated_prototype):
    run_django(WAIT + r'''
on.enable()
# A round that failed, or never ran, proves nothing, however old the date is.
with provider(EUR=ERROR) as fake:
    visit(noon(12, 9)); assert fake.calls[0][2] == d(11, 23) and MONTH_END not in dates()
    visit(noon(12, 19)); assert MONTH_END not in dates()
# Seven days old and answered without a row for that date: still waits, the provider may be late.
u = User.objects.create_user("answered@example.invalid", password); set_reporting_currency(u, "TRY")
make_account(u, "Euro", "EUR", "10", noon(11, 1))
with provider(EUR={d(12, 7): "45"}):
    visit(noon(11, 1, 5), u); visit(noon(12, 7), u); assert MONTH_END not in dates(u)
# The good round of the 7th counts on the 8th, also when no new round could start.
capture_snapshots(u, clock=noon(12, 8)); assert points(u)[1] == (MONTH_END, 0, 1, 0)
# Not when a later round failed: the last answer is what counts.
u = User.objects.create_user("failed@example.invalid", password); set_reporting_currency(u, "TRY")
make_account(u, "Euro", "EUR", "10", noon(11, 1))
with provider(EUR={d(12, 7): "45"}):
    visit(noon(11, 1, 5), u); visit(noon(12, 7), u)
with provider(EUR=ERROR):
    visit(noon(12, 8), u)
assert rounds(u) == (noon(12, 8)(), noon(12, 7)()) and MONTH_END not in dates(u)
with provider():
    visit(noon(12, 8, 40), u); assert (MONTH_END, 0, 1, 0) in points(u)
# For the first owner a good but empty answer ends the wait.
with provider():
    visit(noon(12, 20)); assert (MONTH_END, 40000, 0, 1) in points()

# A good round from before the date in question could not have asked for it.
u = User.objects.create_user("busy@example.invalid", password); set_reporting_currency(u, "TRY")
make_account(u, "Euro", "EUR", "10", noon(11, 1))
with provider(EUR={d(11, 10): "40"}):
    visit(noon(11, 10, 5), u)
assert rounds(u) == (noon(11, 10, 5)(), noon(11, 10, 5)())
capture_snapshots(u, clock=noon(12, 9)); assert MONTH_END not in dates(u)
''')


def test_a_round_from_before_the_holding_was_recorded_does_not_count(run_django, migrated_prototype):
    run_django(WAIT + r'''
on.enable()
with provider():
    visit(noon(12, 9)); assert MONTH_END in dates()
# Ten minutes later a balance of 20 November is recorded; its price is 10 days old and nobody asked for that date yet.
record_balance_update(owner, changes=[BalanceChange(euro.pk, fresh(euro).version, None, d(11, 20), holdings=(HoldingChange(eur.pk, "20"),))],
                      submission_key=uuid4(), clock=noon(12, 9, 10))
with provider() as fake:
    visit(noon(12, 9, 11)); assert fake.calls == [] and d(11, 20) not in dates()
    visit(noon(12, 9, 30)); assert fake.calls == [("EUR", "TRY", d(11, 13), d(12, 9))]
assert (d(11, 20), 80000, 0, 1) in points()  # 20 x 40
''')


def test_dates_beyond_the_request_limit_do_not_wait_for_a_round(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
def old_owner(name):
    u = User.objects.create_user(f"{name}@example.invalid", password); set_reporting_currency(u, "TRY")
    make_account(u, "Euro", "EUR", "10", noon(11, 1, year=2025)); visit(noon(11, 1, 5, 2025), u)
    return u
a, b = old_owner("a"), old_owner("b")
END_2025 = d(11, 30, 2025)
on.enable()
with provider(EUR=PriceProviderError()) as fake:
    visit(noon(12, 1), a)   # 366 days: asked for, so it waits
    assert fake.calls[0][2] == d(11, 23, 2025) and dates(a) == [d(11, 1, 2025), d(12, 1)]
    visit(noon(12, 2), b)   # 367 days: never asked for; the next month end is the first one that is
    assert fake.calls[1][2] == d(12, 24, 2025) and dates(b) == [d(11, 1, 2025), END_2025, d(12, 2)]
assert points(b)[1] == (END_2025, 0, 1, 0)
# A coin has no provider price at all: with the provider on it waits the seven days and no longer.
c = User.objects.create_user("coin@example.invalid", password); set_reporting_currency(c, "TRY")
acc = make_account(c, "TL", "TRY", "10", noon(11, 1))
coin = Asset.objects.create(owner=c, kind="gold", currency="", unit="ceyrek", karat=22)
HoldingObservation.objects.create(owner=c, account=acc, asset=coin, batch=UpdateBatch.objects.get(owner=c),
                                  quantity=Decimal(3), effective_date=d(11, 1), recorded_at=noon(11, 1)())
with provider():
    visit(noon(11, 1, 5), c); visit(noon(12, 7), c); assert d(11, 30) not in dates(c)
    visit(noon(12, 8), c); assert (d(11, 30), 1000, 1, 0) in points(c)
''')


def test_leap_day_and_istanbul_midnight(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
make_account(owner, "TL", "TRY", "10", at(2028, 1, 31, 20, 59))   # 23:59 on 31 January in Istanbul
capture_snapshots(owner, clock=at(2028, 1, 31, 20, 59)); capture_snapshots(owner, clock=at(2028, 1, 31, 21, 0))
assert dates() == [d(1, 31, 2028), d(2, 1, 2028)]
capture_snapshots(owner, clock=at(2028, 4, 30, 20, 59))
assert dates() == [d(1, 31, 2028), d(2, 1, 2028), d(2, 29, 2028), d(3, 31, 2028), d(4, 30, 2028)]
capture_snapshots(owner, clock=at(2028, 4, 30, 21, 0)); assert dates()[-1] == d(5, 1, 2028)
# An account opened at 00:30 on the 2nd in Istanbul is still 1 May in UTC and does not belong to that day.
make_account(owner, "Yeni", "TRY", "5", at(2028, 5, 1, 21, 30))
capture_snapshots(owner, clock=at(2028, 5, 1, 21, 31))
assert points()[-2:] == [(d(5, 1, 2028), 1000, 0, 0), (d(5, 2, 2028), 1500, 0, 0)]
''')


def test_capture_is_skipped_when_busy_and_reads_with_a_fixed_number_of_queries(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + r'''
from django.db import transaction
tl = make_account(owner, "TL", "TRY", "10", noon(10, 1))
locked = OperationalError("database is locked")
c = signed_in()
# Due flows could not be resolved: the balance may miss them, so nothing is saved.
with patch("finance_tracker.django_app.services.resolve_due_occurrences", side_effect=UpdateError("x", "busy")), now_is(noon(10, 1, 5)):
    assert c.get("/").status_code == 200 and points() == []
# Busy while saving, or another tab was faster: no error page, the next visit saves the point.
for target, fault in (("SnapshotLine.objects.bulk_create", locked),
                      ("WealthSnapshot.objects.bulk_create", IntegrityError("UNIQUE constraint failed: django_app_wealthsnapshot.owner_id, django_app_wealthsnapshot.as_of_date"))):
    with patch(f"finance_tracker.django_app.services.{target}", side_effect=fault), now_is(noon(10, 1, 6)):
        assert c.get("/").status_code == 200 and WealthSnapshot.objects.count() == 0, target
# Any other fault is not hidden, and a caller's open transaction is refused.
for fault in (IntegrityError("CHECK constraint failed: x"),
              IntegrityError("UNIQUE constraint failed: django_app_snapshotline.snapshot_id, django_app_snapshotline.account_id"), OperationalError("no such table")):
    with patch("finance_tracker.django_app.services.WealthSnapshot.objects.bulk_create", side_effect=fault):
        rejects(lambda: capture_snapshots(owner, clock=noon(10, 1, 6)), exc=type(fault))
# A real duplicate line, as a defect of the valuation would write it: seen, not a silent end of the history.
real_lines = services._new_snapshot
def doubled(*args, **kwargs):
    snapshot, lines = real_lines(*args, **kwargs)
    return snapshot, lines + [SnapshotLine(**{f.name: getattr(lines[0], f.name) for f in SnapshotLine._meta.concrete_fields if f.name not in ("id", "snapshot")})]
with patch("finance_tracker.django_app.services._new_snapshot", doubled):
    rejects(lambda: capture_snapshots(owner, clock=noon(10, 1, 6)), exc=IntegrityError)
assert WealthSnapshot.objects.count() == 0
def nested():
    with transaction.atomic():
        capture_snapshots(owner, clock=noon(10, 1, 6))
rejects(nested, exc=RuntimeError)

def queries(when):
    with CaptureQueriesContext(connection) as captured:
        capture_snapshots(owner, clock=when)
    return len(captured)
first = queries(noon(10, 1, 7)); again = queries(noon(10, 1, 8))
for day in range(2, 28):
    flow(tl, "add", "1", noon(10, day))
many = queries(noon(12, 1))
assert len(points()) == 1 + 26 + 2 + 1 and many == first and again < first, (first, again, many)
''')


def test_only_the_owner_sees_history_and_confirms(run_django, migrated_prototype):
    run_django(EXAMPLE + r'''
make_account(other, "Diğer", "TRY", "777", noon(12, 1)); visit(noon(12, 1, 5), other); visit(noon(12, 3), other)
admin = User.objects.create_user("staff@example.invalid", password, is_staff=True)
for call in (capture_snapshots, prepare_read, services.snapshot_history, services.wealth_chart):
    rejects(lambda: call(admin, **({"clock": late} if call in (capture_snapshots, prepare_read) else {})), exc=PermissionDenied)
rejects(lambda: compare(START, END, late, admin), exc=PermissionDenied)
rejects(lambda: confirm_interval(admin, start=START, end=END, expected_digest="x", clock=late), exc=PermissionDenied)

# A date only another owner has is simply not there; order, type and an outdated page are refused.
assert rejects(lambda: compare(START, d(12, 3), late), code="not_found")
assert rejects(lambda: compare(START, START, late), code="invalid") and rejects(lambda: compare(END, START, late), code="invalid")
assert rejects(lambda: compare("2026-12-01", END, late), code="invalid")
digest = compare(START, END, late)["digest"]
def send(**changes):
    return confirm_interval(**{"owner": owner, "start": START, "end": END, "expected_digest": digest, "clock": late, **changes})
rejects(lambda: send(start=END, end=START), code="invalid"); rejects(lambda: send(end=START), code="invalid")
rejects(lambda: send(owner=other), code="not_found")
for bad in ("", None, "0" * 64):
    rejects(lambda: send(expected_digest=bad), code="stale")
flow(tl, "add", "1", noon(12, 10, 31))
rejects(send, code="stale")
assert MovementConfirmation.objects.count() == 0
assert [p["text"] for p in services.wealth_chart(other)["points"]] == ["TRY 777.00", "TRY 777.00"]
''')


PAGE = r'''
from html import unescape
def text(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())
def table(html):
    body = re.search(r"<tbody>(.*?)</tbody>", html, re.S)
    return [text(row) for row in re.findall(r"<tr>(.*?)</tr>", body[1], re.S)] if body else []
def chart(html):
    found = re.search(r'<script id="history-data" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(found[1]) if found else None
def field(html, name):
    return re.search(rf'name="{name}"[^>]*value="([^"]*)"', html)[1]
def result(html):
    return text(re.search(r'<dl[^>]*>(.*?)</dl>', html, re.S)[1])
'''


def test_history_page_compares_and_confirms(run_django, migrated_prototype):
    run_django(EXAMPLE + PAGE + r'''
c = signed_in(owner, csrf=True)
with now_is(late):
    res = c.get("/gecmis/")
    page = res.content.decode()
    assert res.status_code == 200 and "no-store" in res["Cache-Control"]
    # Newest first. The point of the 5th was made on the 10th, so its time is shown.
    assert table(page) == ["2026-12-10 TRY 11,200.00 Tam", "2026-12-05 Oluşturma: 2026-12-10 15:05 TRY 11,000.00 Tam", "2026-12-01 TRY 10,000.00 Tam"]
    assert [p["text"] for p in chart(page)["points"]] == ["TRY 10,000.00", "TRY 11,000.00", "TRY 11,200.00"]
    assert (field(page, "baslangic"), field(page, "bitis")) == ("2026-12-05", "2026-12-10")  # the last two points
    assert result(page) == "Kayıtlı değişim TRY +200.00 Bildirilen net katkı TRY 0.00 Kalan fark (kâr veya getiri değildir) Bilinmiyor"
    # Genel Bakış stays current and the navigation keeps its items.
    nav = re.search(r"<nav.*?</nav>", page, re.S)[0]
    assert "/gecmis/" not in nav and re.search(r'href="/" aria-current="page"', nav)

    url = "/gecmis/?baslangic=2026-12-01&bitis=2026-12-10"
    page = c.get(url).content.decode()
    assert result(page) == "Kayıtlı değişim TRY +1,200.00 Bildirilen net katkı TRY +1,000.00 Kalan fark (kâr veya getiri değildir) Bilinmiyor"
    assert services.UNKNOWN_REASONS["unconfirmed"] in text(page) and "Bu aralıktaki tüm para giriş ve çıkışları kayıtlı" in page
    form = re.search(r'<form method="post" action="/gecmis/onay/#karsilastirma">(.*?)</form>', page, re.S)[1]
    data = {name: field(form, name) for name in ("csrfmiddlewaretoken", "baslangic", "bitis", "digest")}
    assert c.post("/gecmis/onay/", {k: v for k, v in data.items() if k != "csrfmiddlewaretoken"}).status_code == 403
    assert c.get("/gecmis/onay/").status_code == 405
    res = c.post("/gecmis/onay/", data)
    assert res.status_code == 302 and res.url == url + "&onay=1#karsilastirma"
    page = c.get(res.url.split("#")[0]).content.decode()
    assert result(page).endswith("(kâr veya getiri değildir) TRY +200.00") and "Onay kaydedildi." in page
    assert "/gecmis/onay/" not in page  # nothing left to confirm
    # No result is called a gain and no percentage is shown.
    shown = text(re.search(r"<main.*?</main>", page, re.S)[0]).replace("(kâr veya getiri değildir)", "").lower()
    assert not re.search(r"kazanç|kâr|getiri|kar\b|%", shown), shown

    # An outdated page is refused with a message and the current figures.
    flow(tl, "add", "1", noon(12, 10, 31))
    res = c.post("/gecmis/onay/", data)
    page = res.content.decode()
    assert res.status_code == 200 and "değişti" in page and 'role="alert"' in page and "TRY +1,001.00" in result(page)
    assert MovementConfirmation.objects.count() == 1
    # Falling values keep their sign: the 2nd is a day of the other owner, 10 -> 5 is no interval.
    undo(added, noon(12, 10, 32)); c.get("/gecmis/")
    page = c.get("/gecmis/?baslangic=2026-12-05&bitis=2026-12-10").content.decode()
    # 9000 + 1 + 1200 = 10201 against 11000
    assert "Kayıtlı değişim TRY -799.00" in result(page)
    assert "1 kez güncellendi" in table(page)[0]

    make_account(other, "Diğer", "TRY", "1", noon(12, 2)); visit(noon(12, 2, 5), other)
    for query, message in (("baslangic=2026-12-02&bitis=2026-12-10", "2026-12-02 için kayıtlı nokta yok"),
                           ("baslangic=2026-12-10&bitis=2026-12-01", "önce olmalı"), ("baslangic=2026-12-10&bitis=2026-12-10", "önce olmalı"),
                           ("baslangic=x&bitis=2026-02-30", "Geçerli"), ("baslangic=%00&bitis=", "Geçerli"),
                           ("baslangic=9999-12-31&bitis=0001-01-01", "önce olmalı"), ("baslangic=20261201&bitis=20261210", "Geçerli")):
        res = c.get("/gecmis/?" + query)
        assert res.status_code == 200 and message in text(res.content.decode()) and "<dl" not in res.content.decode(), query
    for page_number in ("0", "-1", "x", "99", "9" * 5000):
        assert c.get("/gecmis/?page=" + page_number).status_code == 200
    token = field(c.get("/gecmis/").content.decode(), "csrfmiddlewaretoken")
    for bad in ({}, {"baslangic": "x", "bitis": "y"}, {"baslangic": "2026-12-02", "bitis": "2026-12-10", "digest": "0"}):
        res = c.post("/gecmis/onay/", {"csrfmiddlewaretoken": token, **bad})
        assert res.status_code == 200 and 'role="alert"' in res.content.decode()
assert MovementConfirmation.objects.count() == 1
''')


def test_history_table_marks_and_pages(run_django, migrated_prototype):
    run_django(HISTORY_SETUP + PAGE + r'''
make_account(owner, "TL", "TRY", "100", noon(9, 1)); make_account(owner, "Euro", "EUR", "10", noon(9, 1))
eur = asset_for(owner, "EUR"); c = signed_in()
with now_is(noon(9, 1, 5)):
    page = c.get("/").content.decode()
    assert "Varlık geçmişi" in page and chart(page) is None and "history.js" not in page and "en az iki" in page and 'href="/gecmis/"' in page
    page = c.get("/gecmis/").content.decode()
    assert table(page) == ["2026-09-01 TRY 100.00 Eksik: 1"] and chart(page) is None and "<dl" not in page and "en az iki" in page
    assert "karsilastirma" not in page
    for query, message in (("baslangic=x&bitis=y", "Geçerli"), ("baslangic=2026-09-01&bitis=2026-09-02", "2026-09-02 için kayıtlı nokta yok")):
        page = c.get("/gecmis/?" + query).content.decode()
        assert message in text(page) and "<dl" not in page and '<form method="get"' not in page, query
price(eur, "40", d(9, 1))
start = datetime(2026, 9, 2, 12, tzinfo=timezone.utc)
for number in range(50):
    visit(lambda moment=start + timedelta(days=number): moment)
with now_is(noon(10, 21, 5)):
    page = c.get("/gecmis/").content.decode()
    rows = table(page)
    # 2 September + 49 days = 21 October; the price of 1 September is old from the 9th on.
    assert len(rows) == 50 and rows[0] == "2026-10-21 TRY 500.00 Eski fiyat" and rows[-1] == "2026-09-02 TRY 500.00 Tam"
    assert "Sayfa 1 / 2" in page and rows[-8:-6] == ["2026-09-09 TRY 500.00 Eski fiyat", "2026-09-08 TRY 500.00 Tam"]
    page = c.get("/gecmis/?page=2").content.decode()
    assert table(page) == ["2026-09-01 TRY 100.00 Eksik: 1"]
    data = chart(page)["points"]
    assert len(data) == 51 and data[0] == {"day": 20697, "date": "2026-09-01", "minor": 10000, "text": "TRY 100.00", "note": "Eksik: 1", "incomplete": True}
    assert data[-1] == {"day": 20747, "date": "2026-10-21", "minor": 50000, "text": "TRY 500.00", "note": "Eski fiyat", "incomplete": False}
    page = c.get("/").content.decode()
    assert chart(page)["points"] == data and page.count("chart.umd.min.js") == 1 and "history.js" in page
    assert page.index("overview-chart") < page.index("history-chart")
    # The first point misses a value, and the summary says so in the text and in the label of the drawing.
    summary = "2026-09-01: TRY 100.00 (eksik); 2026-10-21: TRY 500.00"
    assert f'aria-label="Varlık geçmişi çizgi grafiği. {summary}"' in page and f'<p class="muted">{summary}</p>' in page
    # An account name never reaches the page or the payload of the history.
    assert "Euro" not in json.dumps(chart(page))
    with patch("finance_tracker.django_app.services.CHART_POINT_LIMIT", 3):
        assert [p["date"] for p in chart(c.get("/gecmis/").content.decode())["points"]] == ["2026-10-19", "2026-10-20", "2026-10-21"]
# No account and no history: nothing about history, no chart scripts.
page = signed_in(other).get("/").content.decode()
assert "Varlık geçmişi" not in page and "chart.umd" not in page
empty = signed_in(other).get("/gecmis/")
assert empty.status_code == 200 and "chart.umd" not in empty.content.decode() and table(empty.content.decode()) == []
# The same text is true for an owner who has accounts but no point yet, here because the database was busy.
make_account(other, "Var", "TRY", "1", noon(10, 21))
with patch("finance_tracker.django_app.services.WealthSnapshot.objects.bulk_create", side_effect=OperationalError("database is locked")), now_is(noon(10, 21, 6)):
    busy = signed_in(other).get("/gecmis/").content.decode()
for page in (empty.content.decode(), busy):
    assert "Henüz kayıtlı nokta yok" in page and "İlk hesabınızı oluşturduğunuzda" not in page
    assert "Arşivde olmayan bir hesabınız varken Genel Bakış veya Geçmiş sayfasını açtığınızda" in page
    assert "O an kaydedilemezse sonraki açılışta yeniden denenir." in page
''')


def test_schema_refuses_inconsistent_rows_and_reverses(run_django, migrated_prototype):
    run_django(EXAMPLE + r'''
from django.core.management import call_command
from django.db import transaction
snapshot = tip(END)
cash, held = lines(snapshot)
def refused(name, build):
    try:
        with transaction.atomic():
            build()
    except IntegrityError as error:
        assert name in str(error), (name, str(error))
    else:
        raise AssertionError(name)
def line(base, **changes):
    values = {f.attname: getattr(base, f.attname) for f in SnapshotLine._meta.concrete_fields if f.attname != "id"}
    return lambda: SnapshotLine.objects.create(**{**values, "snapshot_id": empty.pk, **changes})
def point(**changes):
    values = {f.attname: getattr(snapshot, f.attname) for f in WealthSnapshot._meta.concrete_fields if f.attname != "id"}
    return WealthSnapshot.objects.create(**{**values, **changes})
empty = point(as_of_date=d(1, 1))
refused("UNIQUE constraint failed: django_app_wealthsnapshot.", lambda: point())
refused("UNIQUE constraint failed: django_app_wealthsnapshot.", lambda: (point(supersedes_id=snapshot.pk), point(supersedes_id=snapshot.pk)))
refused("snapshot_supersedes_older", lambda: point(id=5000, as_of_date=d(1, 2), supersedes_id=5000))
refused("snapshot_subtotal_range", lambda: point(as_of_date=d(1, 3), subtotal_minor=-1))
refused("snapshotline_known_issue", line(cash, issue="other", value_minor=None))
refused("snapshotline_value_or_issue", line(cash, value_minor=None))
refused("snapshotline_value_or_issue", line(cash, issue="overflow"))
refused("snapshotline_one_source", line(cash, observation_date=None))
refused("snapshotline_one_source", line(held, asset_id=None))
refused("snapshotline_one_source", line(held, balance_observation_id=cash.balance_observation_id))
refused("snapshotline_price_with_date", line(held, price_date=None))
line(cash)(); line(held)()
refused("UNIQUE", line(cash)); refused("UNIQUE", line(held))
refused("confirmation_distinct_snapshots", lambda: MovementConfirmation.objects.create(
    owner=owner, start_snapshot=empty, end_snapshot=empty, source_digest="0" * 64, confirmed_at=NOW))
prices_before = list(PriceObservation.objects.order_by("pk").values())
call_command("migrate", "django_app", "0011", interactive=False, verbosity=0)
assert "django_app_wealthsnapshot" not in connection.introspection.table_names()
call_command("migrate", interactive=False, verbosity=0)
assert WealthSnapshot.objects.count() == 0 and list(PriceObservation.objects.order_by("pk").values()) == prices_before
''')
