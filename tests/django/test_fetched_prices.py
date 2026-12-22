"""TASK-010 part a: fetched prices through a fake provider, fixed clocks and no network (TC-079, FR-055, BR-027)."""

from test_prices import HISTORY, PRICE_SETUP

FETCH_SETUP = PRICE_SETUP + HISTORY + r'''
from contextlib import contextmanager
from django.test import override_settings
from finance_tracker.django_app import price_provider
from finance_tracker.django_app.price_provider import PriceProviderError
from finance_tracker.django_app.services import prepare_read, refresh_prices
set_reporting_currency(owner, "TRY"); set_reporting_currency(other, "TRY")
on = override_settings(PRICE_PROVIDER="frankfurter"); on.enable()

class Fake:
    """Answers per base: {date: rate} or an error. Records every call and whether a transaction was open."""
    def __init__(self, **answers):
        self.answers, self.calls, self.open_transactions = answers, [], []
    def __call__(self, base, quote, start, end):
        self.calls.append((base, quote, start, end))
        self.open_transactions.append(connection.in_atomic_block)
        answer = self.answers.get(base, {})
        if isinstance(answer, Exception):
            raise answer
        return {day: Decimal(rate) for day, rate in answer.items()}

@contextmanager
def provider(**answers):
    fake = Fake(**answers)
    with patch("finance_tracker.django_app.price_provider.fetch_rates", fake):
        yield fake
    assert not any(fake.open_transactions), "a transaction was open during the call"

@contextmanager
def now_is(when):
    with patch("finance_tracker.django_app.views.utc_now", side_effect=when), \
         patch("finance_tracker.django_app.services.utc_now", side_effect=when):
        yield

def stored(who=owner):
    return [(p.asset.currency or "gold", p.effective_date, quantity_text(p.unit_price), p.source, p.reason,
             p.supersedes_id is not None)
            for p in PriceObservation.objects.filter(owner=who).select_related("asset").order_by("pk")]
def rounds(who=owner):
    row = UserSettings.objects.get(owner=who)
    return row.prices_checked_at, row.prices_succeeded_at
from finance_tracker.django_app.account_rules import quantity_text
YESTERDAY = TODAY - timedelta(days=1)
'''


def test_provider_off_opens_no_socket_and_shows_only_the_labels(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
attempts = []
def refuse(*args, **kwargs):
    attempts.append(args)
    raise OSError("synthetic")
socket.socket.connect = refuse
socket.getaddrinfo = refuse
acc = make_account(owner, "Euro", "EUR", "10")
eur = asset_for(owner, "EUR")
save(owner, eur, "40", TODAY)
c = signed_in(owner)
urls = ("/", "/accounts/", f"/accounts/{acc.pk}/", "/fiyatlar/")
with override_settings(PRICE_PROVIDER=""), now_is(clock):
    for url in urls:
        assert c.get(url).status_code == 200, url
    assert refresh_prices(owner, force=True, clock=clock) is None
    assert c.post("/fiyatlar/guncelle/").status_code == 302
    page = c.get("/fiyatlar/?refresh=saved").content.decode()
assert attempts == [] and rounds() == (None, None)
assert "Şimdi güncelle" not in page and "Frankfurter" not in page and "Son kontrol" not in page
assert "Fiyatlar güncellendi." not in page and "/fiyatlar/guncelle/" not in page
assert "Kaynak: Elle" in page
assert history(page, eur)[0][0][1] == "TRY 40 Elle"

# The same guard does notice the real provider: the check above can fail.
assert refresh_prices(owner, clock=clock) == "failed" and attempts
''')


def test_a_page_visit_saves_todays_prices_with_source_and_exact_gold(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
make_account(owner, "TL", "TRY", "100"); make_account(owner, "Dolar", "USD", "2")
gold_acc = make_account(owner, "Altın", "gold", "3"); make_account(other, "Euro", "EUR", "1")
c = signed_in(owner)
with provider(USD={YESTERDAY: "40", TODAY: "41.25"}, XAU={TODAY: "187067"}) as fake, now_is(clock):
    page = c.get("/").content.decode()
    assert fake.calls == [("USD", "TRY", TODAY - timedelta(days=6), TODAY), ("XAU", "TRY", TODAY - timedelta(days=6), TODAY)]
    for url in ("/", "/accounts/", f"/accounts/{gold_acc.pk}/", "/fiyatlar/"):
        assert c.get(url).status_code == 200
    assert len(fake.calls) == 2  # one round per interval, whichever page opens
# Only the needed date is kept; yesterday's row was not asked for.
assert stored() == [("USD", TODAY, "41.25", "api", "", False), ("gold", TODAY, "6014.34370835", "api", "", False)]
# 100 + 2 x 41.25 + 3 x 6014.34370835 (18043.03)
assert "18,225.53" in page
assert rounds() == (NOW, NOW)
assert stored(other) == [] and rounds(other) == (None, None)
batches = UpdateBatch.objects.filter(owner=owner, prices__isnull=False)
assert batches.count() == 2 and all(b.recorded_at == NOW for b in batches)
''')


def test_each_page_starts_a_round_and_other_pages_do_not(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
acc = make_account(owner, "Euro", "EUR", "1")
foreign = make_account(other, "Diğer", "USD", "1")
c = signed_in(owner)
minutes = 0
for url, calls in (("/", 1), ("/accounts/", 1), (f"/accounts/{acc.pk}/", 1), ("/fiyatlar/", 1),
                   ("/bildirimler/", 0), ("/accounts/create/", 0), (f"/accounts/{foreign.pk}/", 0)):
    minutes += 30
    when = lambda moment=NOW + timedelta(minutes=minutes): moment
    with provider(EUR={TODAY: "45"}) as fake, now_is(when):
        assert c.get(url).status_code == (404 if url.endswith(f"/{foreign.pk}/") else 200)
        assert len(fake.calls) == calls, url
# A form post is a write, not a visit.
with provider() as fake, now_is(lambda: NOW + timedelta(days=2)):
    assert c.post(f"/accounts/{acc.pk}/", {}).status_code == 200
    assert c.post(f"/fiyatlar/{asset_for(owner, 'EUR').pk}/", {}).status_code == 200
    assert fake.calls == []
''')


def test_interval_and_force_floor_edges_also_after_a_failure(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
make_account(owner, "Euro", "EUR", "1")
def later(**kw):
    return lambda: NOW + timedelta(**kw)
with provider(EUR={TODAY: "45"}) as fake:
    assert refresh_prices(owner, clock=clock) == "saved"
    assert refresh_prices(owner, clock=later(minutes=29, seconds=59)) == "recent" and len(fake.calls) == 1
    assert rounds() == (NOW, NOW)
    assert refresh_prices(owner, clock=later(minutes=30)) == "current" and len(fake.calls) == 2
    base = timedelta(minutes=30)
    assert refresh_prices(owner, force=True, clock=lambda: NOW + base + timedelta(seconds=59)) == "recent"
    assert len(fake.calls) == 2
    assert refresh_prices(owner, force=True, clock=lambda: NOW + base + timedelta(seconds=60)) == "current"
    assert len(fake.calls) == 3
    good = NOW + base + timedelta(seconds=60)
    assert rounds() == (good, good)

with provider(EUR=PriceProviderError()) as fake, now_is(lambda: good + timedelta(minutes=30)):
    c = signed_in(owner)
    for url in ("/", "/fiyatlar/"):
        assert c.get(url).status_code == 200
    assert "TRY 45" in c.get("/fiyatlar/").content.decode()
    assert len(fake.calls) == 1
bad = good + timedelta(minutes=30)
assert rounds() == (bad, good)
with provider(EUR={TODAY: "46"}) as fake:
    # A failed round waits like any other; the answer says only that a check was just made.
    assert refresh_prices(owner, force=True, clock=lambda: bad + timedelta(seconds=59)) == "recent"
    assert refresh_prices(owner, clock=lambda: bad + timedelta(minutes=29)) == "recent" and fake.calls == []
    assert refresh_prices(owner, clock=lambda: bad + timedelta(minutes=30)) == "saved" and len(fake.calls) == 1
''')


def test_first_asset_is_kept_when_the_second_fails_and_the_round_stops(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
for name, unit in (("Euro", "EUR"), ("Dolar", "USD"), ("Altın", "gold")):
    make_account(owner, name, unit, "1")
with provider(EUR={TODAY: "45"}, USD=PriceProviderError(), XAU={TODAY: "187067"}) as fake:
    assert refresh_prices(owner, clock=clock) == "failed"
    assert [call[0] for call in fake.calls] == ["EUR", "USD"]
assert stored() == [("EUR", TODAY, "45", "api", "", False)]
assert rounds() == (NOW, None)

# A rate that rounds to nothing is a failed answer as well, not a server error.
with provider(EUR={TODAY: "1e-20"}) as fake:
    assert refresh_prices(owner, clock=lambda: NOW + timedelta(minutes=30)) == "failed"
assert len(stored()) == 1
''')


def test_unchanged_changed_and_manual_prices(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
make_account(owner, "Euro", "EUR", "1")
eur = asset_for(owner, "EUR")
step = iter(range(0, 6000, 30))
def refresh(rate, day=TODAY):
    minutes = next(step)
    with provider(EUR={day: rate}):
        return refresh_prices(owner, clock=lambda: NOW + timedelta(minutes=minutes))

# A manual price of the same date is replaced, also when the value is equal, and stays in the history.
save(owner, eur, "45", TODAY)
assert refresh("45.00") == "saved"
assert stored() == [("EUR", TODAY, "45", "manual", "", False), ("EUR", TODAY, "45", "api", "API fiyatı", True)]
before = (stored(), UpdateBatch.objects.count())
assert refresh("45.0") == "current" and (stored(), UpdateBatch.objects.count()) == before
assert refresh("46") == "saved" and refresh("45") == "saved"  # back to an earlier value
assert stored()[2:] == [("EUR", TODAY, "46", "api", "API fiyatı", True), ("EUR", TODAY, "45", "api", "API fiyatı", True)]
chain = list(PriceObservation.objects.filter(owner=owner).order_by("pk"))
assert [p.supersedes_id for p in chain] == [None, chain[0].pk, chain[1].pk, chain[2].pk]

# A fetched date takes no manual price, whichever id the form carries, also with the provider off.
latest = chain[-1].pk
for provider_name in ("frankfurter", ""):
    for expected in (latest, 0):
        for amount in ("45", "50"):
            with override_settings(PRICE_PROVIDER=provider_name):
                error = rejects(lambda: record_price(
                    owner, asset_id=eur.pk, expected_latest_id=expected, unit_price=amount,
                    effective_date=TODAY, submission_key=uuid4(), clock=clock), code="api_price")
            assert str(error) == "Bu tarih için API fiyatı kayıtlı; elle fiyat girilemez."
assert len(stored()) == 4
# Another date still takes one, and its own correction.
save(owner, eur, "44", YESTERDAY); save(owner, eur, "44.5", YESTERDAY)
assert stored()[-1] == ("EUR", YESTERDAY, "44.5", "manual", "Fiyat düzeltmesi", True)
''')


def test_an_earlier_manual_submission_still_replays_after_a_fetch(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
make_account(owner, "Euro", "EUR", "1")
eur = asset_for(owner, "EUR")
key = uuid4()
def submit(amount="44"):
    return record_price(owner, asset_id=eur.pk, expected_latest_id=0, unit_price=amount,
                        effective_date=TODAY, submission_key=key, clock=clock)
first = submit()
with provider(EUR={TODAY: "45"}):
    assert refresh_prices(owner, clock=clock) == "saved"
again = submit()
assert not again.created and again.price.pk == first.price.pk and len(stored()) == 2
rejects(lambda: submit("50"), code="key_conflict")
''')


def test_a_rate_is_only_ever_saved_under_its_own_date(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
make_account(owner, "Euro", "EUR", "1", when=at(2026, 12, 1))
def refresh(minutes, **rates):
    with provider(**rates):
        return refresh_prices(owner, clock=lambda: NOW + timedelta(minutes=minutes))
two_ago = TODAY - timedelta(days=2)
# Before today's publication the newest earlier row is saved, dated as the provider dated it.
assert refresh(0, EUR={TODAY - timedelta(days=5): "41", two_ago: "43"}) == "saved"
assert stored() == [("EUR", two_ago, "43", "api", "", False)]
assert refresh(30, EUR={two_ago: "43"}) == "current"
# A date after the owner's today is ignored, also next to a usable one.
assert refresh(60, EUR={TODAY + timedelta(days=1): "99"}) == "failed"  # no usable row
assert refresh(90, EUR={YESTERDAY: "44", TODAY + timedelta(days=1): "99"}) == "saved"
assert stored()[1:] == [("EUR", YESTERDAY, "44", "api", "", False)]
# A valid empty answer brings no price, but the provider did answer: the round counts as good.
assert refresh(120, EUR={}) == "failed" and len(stored()) == 2
assert rounds() == (NOW + timedelta(minutes=120), NOW + timedelta(minutes=120))
assert refresh(150, EUR={YESTERDAY: "44", TODAY: "45"}) == "saved"
assert stored()[2:] == [("EUR", TODAY, "45", "api", "", False)]
''')


def test_today_is_the_owners_local_day(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
make_account(owner, "Euro", "EUR", "1", when=at(2026, 12, 1))
rates = {date(2026, 12, 20): "44", date(2026, 12, 21): "45"}
with provider(EUR=rates) as fake:
    refresh_prices(owner, clock=at(2026, 12, 20, 20, 59))  # 23:59 in Istanbul
    assert fake.calls[-1][2:] == (date(2026, 12, 14), date(2026, 12, 20))
    assert [row[1:3] for row in stored()] == [(date(2026, 12, 20), "44")]
    refresh_prices(owner, force=True, clock=at(2026, 12, 20, 21, 0))  # 00:00 on the 21st
    assert fake.calls[-1][2:] == (date(2026, 12, 15), date(2026, 12, 21))
    assert [row[1:3] for row in stored()] == [(date(2026, 12, 20), "44"), (date(2026, 12, 21), "45")]
''')


def test_only_mvp_assets_and_ordinary_owners_are_fetched(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
with provider() as fake:
    # Nothing held, only the reporting currency, or no settings at all: no call and no used-up interval.
    assert refresh_prices(owner, force=True, clock=clock) is None
    acc = make_account(owner, "TL", "TRY", "1")
    assert refresh_prices(owner, force=True, clock=clock) is None and rounds() == (None, None)
    bare = User.objects.create_user("bare@example.invalid", password)
    assert refresh_prices(bare, clock=clock) is None
    # A coin has no provider price; the gram price must not be given to it.
    coin = Asset.objects.create(owner=owner, kind="gold", currency="", unit="ceyrek", karat=22)
    batch = UpdateBatch.objects.create(owner=owner, submission_key=uuid4(), fingerprint="c" * 64, recorded_at=NOW)
    HoldingObservation.objects.create(owner=owner, account=acc, asset=coin, batch=batch, quantity=Decimal(1),
                                      effective_date=TODAY, recorded_at=NOW, origin="owner")
    assert refresh_prices(owner, force=True, clock=clock) is None and rounds() == (None, None)
    # A reporting currency outside the MVP.
    odd = User.objects.create_user("odd@example.invalid", password)
    UserSettings.objects.create(owner=odd, reporting_currency="GBP", minor_unit_scale=2)
    assert refresh_prices(odd, clock=clock) is None
    # Admin has no financial path.
    staff = User.objects.create_user("staff@example.invalid", password, is_staff=True)
    for call in (refresh_prices, prepare_read):
        rejects(lambda: call(staff, clock=clock), exc=PermissionDenied)
    assert signed_in(staff).post("/fiyatlar/guncelle/").status_code == 403
    assert signed_in(staff).get("/").status_code in (302, 403)
    assert fake.calls == []

# TRY is itself an asset when the reporting currency is another one.
usd = User.objects.create_user("usd@example.invalid", password)
make_account(usd, "TL", "TRY", "100")
with provider(TRY={TODAY: "0.0234"}) as fake:
    assert refresh_prices(usd, clock=clock) == "saved"
    assert fake.calls[0][:2] == ("TRY", "USD")
assert stored(usd) == [("TRY", TODAY, "0.0234", "api", "", False)]
''')


def test_a_busy_database_is_not_an_error_page(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
make_account(owner, "Euro", "EUR", "1")
locked = OperationalError("database is locked")
c = signed_in(owner)
# Busy while saving: the page works and the round does not count as good.
with provider(EUR={TODAY: "45"}) as fake, now_is(clock), \
     patch("finance_tracker.django_app.services.Asset.objects.select_for_update", side_effect=locked):
    assert c.get("/").status_code == 200 and len(fake.calls) == 1
assert stored() == [] and rounds() == (NOW, None)
# Busy while claiming: no call at all.
with provider(EUR={TODAY: "45"}) as fake, \
     patch("finance_tracker.django_app.services.UserSettings.objects.filter", side_effect=locked):
    assert refresh_prices(owner, clock=lambda: NOW + timedelta(hours=1)) == "failed" and fake.calls == []
# Any other database fault is not hidden.
with provider(), patch("finance_tracker.django_app.services.UserSettings.objects.filter",
                       side_effect=OperationalError("no such table")):
    rejects(lambda: refresh_prices(owner, clock=lambda: NOW + timedelta(hours=1)), exc=OperationalError)
''')


def test_a_stalled_round_never_replaces_the_prices_of_a_newer_one(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
make_account(owner, "Euro", "EUR", "1")
newer = NOW + timedelta(seconds=61)
def overlapping(old, new, when=NOW):
    """The older round is still in its call when a forced newer one runs from claim to end."""
    def stalled(*args):
        with provider(EUR=new):
            inner.append(refresh_prices(owner, force=True, clock=lambda: when + timedelta(seconds=61)))
        return {day: Decimal(rate) for day, rate in old.items()}
    inner = []
    with patch("finance_tracker.django_app.price_provider.fetch_rates", stalled):
        return refresh_prices(owner, clock=lambda: when), inner[0]
assert overlapping({TODAY: "45"}, {TODAY: "46"}) == ("recent", "saved")
assert stored() == [("EUR", TODAY, "46", "api", "", False)] and rounds() == (newer, newer)
# Also when the older round has nothing to write: it is overtaken, not "current", and marks nothing.
later = NOW + timedelta(hours=1)
assert overlapping({TODAY: "46"}, {TODAY: "46"}, later) == ("recent", "current")
assert overlapping({}, {TODAY: "46"}, later + timedelta(hours=1)) == ("recent", "current")
last = later + timedelta(hours=1, seconds=61)
assert len(stored()) == 1 and rounds() == (last, last)

# Overtaken between two of its own saves: the first one stands and is reported, the second is not written.
from finance_tracker.django_app import services
make_account(owner, "Dolar", "USD", "1")
real, third, saves = services._save_fetched_price, NOW + timedelta(hours=5), []
def between(*args, **kw):
    saves.append(1)
    if len(saves) == 2:
        with patch.object(services, "_save_fetched_price", real), provider(EUR={TODAY: "48"}, USD={TODAY: "42"}):
            assert refresh_prices(owner, force=True, clock=lambda: third + timedelta(seconds=61)) == "saved"
    return real(*args, **kw)
with patch.object(services, "_save_fetched_price", between), provider(EUR={TODAY: "47"}, USD={TODAY: "41"}):
    assert refresh_prices(owner, clock=lambda: third) == "saved"
assert [row[0::2][:2] for row in stored()] == [("EUR", "46"), ("EUR", "47"), ("EUR", "48"), ("USD", "42")]
''')


def test_current_needs_a_usable_row_for_every_asset(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
make_account(owner, "Euro", "EUR", "1"); make_account(owner, "Dolar", "USD", "1")
def refresh(hours, **rates):
    with provider(**rates):
        return refresh_prices(owner, clock=lambda: NOW + timedelta(hours=hours))
assert refresh(0, EUR={TODAY: "45"}, USD={}) == "saved"
assert refresh(1, EUR={TODAY: "45"}, USD={}) == "failed" and rounds()[1] == NOW + timedelta(hours=1)
assert refresh(2, EUR={TODAY: "45"}, USD={YESTERDAY: "41"}) == "saved"
assert refresh(3, EUR={TODAY: "45"}, USD={YESTERDAY: "41"}) == "current"
''')


def test_a_last_check_in_the_future_does_not_block_rounds(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
make_account(owner, "Euro", "EUR", "1")
def stamp(ahead):
    UserSettings.objects.filter(owner=owner).update(prices_checked_at=NOW + ahead, prices_succeeded_at=NOW + ahead)
for force in (False, True):
    with provider(EUR={TODAY: "45"}) as fake:
        # Up to a minute ahead is another tab that read the clock a little later and claimed first.
        for ahead in (timedelta(milliseconds=1), timedelta(seconds=60)):
            stamp(ahead)
            assert refresh_prices(owner, force=force, clock=clock) == "recent" and fake.calls == []
        # Further ahead the clock was corrected backwards.
        for ahead in (timedelta(seconds=61), timedelta(days=400)):
            stamp(ahead)
            assert refresh_prices(owner, force=force, clock=clock) in ("saved", "current")
            assert rounds() == (NOW, NOW)
        assert len(fake.calls) == 2
''')


def test_update_panel_needs_a_fetchable_asset_and_the_card_names_todays_api_price(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
HINT = "Bugünün fiyatı API’den alındı; elle fiyat için başka bir tarih seçin."
acc = make_account(owner, "TL", "TRY", "1")
coin = Asset.objects.create(owner=owner, kind="gold", currency="", unit="ceyrek", karat=22)
batch = UpdateBatch.objects.create(owner=owner, submission_key=uuid4(), fingerprint="c" * 64, recorded_at=NOW)
HoldingObservation.objects.create(owner=owner, account=acc, asset=coin, batch=batch, quantity=Decimal(1),
                                  effective_date=TODAY, recorded_at=NOW, origin="owner")
c = signed_in(owner)
def page(when=clock, **rates):
    with provider(**rates), now_is(when):
        return c.get("/fiyatlar/?refresh=saved").content.decode()
def card(html, asset):
    return re.search(rf'<section id="fiyat-{asset.pk}".*?</section>', html, re.S)[0]
html = page()
assert "1 çeyrek altın" in html
for text in ("Şimdi güncelle", "Son kontrol", "Frankfurter", "Fiyatlar güncellendi."):
    assert text not in html, text

make_account(owner, "Euro", "EUR", "1")
eur = asset_for(owner, "EUR")
html = page(EUR={YESTERDAY: "44"})
for text in ("Şimdi güncelle", "Son kontrol", "Frankfurter"):
    assert text in html, text
assert HINT not in html  # the newest API price is of yesterday, so today still takes a manual one
save(owner, eur, "45", TODAY)
assert HINT not in page()  # today's price is manual
html = page(lambda: NOW + timedelta(minutes=30), EUR={TODAY: "46"})
assert HINT in card(html, eur) and html.count(HINT) == 1 and HINT not in card(html, coin)
with override_settings(PRICE_PROVIDER=""):  # the refusal does not depend on the provider being on
    assert HINT in card(page(), eur)
assert HINT not in page(lambda: NOW + timedelta(days=1), EUR=PriceProviderError())  # another day
''')


def test_update_button_result_texts_and_source_labels(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
TEXTS = {"saved": "Fiyatlar güncellendi.", "current": "Fiyatlar zaten güncel.",
         "recent": "Fiyatlar az önce kontrol edildi.",
         "failed": "Fiyatların tamamı alınamadı; kayıtlı fiyatlar gösteriliyor."}
make_account(owner, "Euro", "EUR", "1")
eur = asset_for(owner, "EUR")
save(owner, eur, "44", TODAY)
c = signed_in(owner, csrf=True)
def shown(page):
    return [key for key, text in TEXTS.items() if text in page]
def press(when, **answers):
    with provider(**answers) as fake, now_is(when):
        token = re.search(r'action="/fiyatlar/guncelle/"[^>]*>\s*<input[^>]*value="([^"]+)"', page)[1]
        res = c.post("/fiyatlar/guncelle/", {"csrfmiddlewaretoken": token})
        assert res.status_code == 302 and "no-store" in res["Cache-Control"], res.status_code
        return res["Location"], c.get(res["Location"]).content.decode(), len(fake.calls)

# 12:00 UTC is 15:00 in Istanbul. The visit itself makes the first round.
with provider(EUR={TODAY: "45"}), now_is(clock):
    page = c.get("/fiyatlar/").content.decode()
assert "Şimdi güncelle</button>" in page and "Son kontrol: 2026-12-20 15:00" in page
assert ("Kaynak: Frankfurter referans kurları. Gram altın, ons fiyatından hesaplanır; "
        "kuyumcu fiyatı değildir.") in page
assert "Kaynak: API" in page and shown(page) == []

location, page, calls = press(at(2026, 12, 20, 12, 1), EUR={TODAY: "46"})
assert (location, shown(page), calls) == ("/fiyatlar/?refresh=saved", ["saved"], 1)
assert "Son kontrol: 2026-12-20 15:01" in page
location, page, calls = press(at(2026, 12, 20, 12, 1), EUR={TODAY: "47"})
assert (location, shown(page), calls) == ("/fiyatlar/?refresh=recent", ["recent"], 0)
location, page, calls = press(at(2026, 12, 20, 12, 3), EUR={TODAY: "46"})
assert (location, shown(page), calls) == ("/fiyatlar/?refresh=current", ["current"], 1)
location, page, calls = press(at(2026, 12, 20, 12, 5), EUR=PriceProviderError())
assert (location, shown(page), calls) == ("/fiyatlar/?refresh=failed", ["failed"], 1)

# A chain of one date: manual, fetched, fetched again. Each row names its source and why it was replaced.
assert history(page, eur) == ([
    ["2026-12-20 Kayıt: 2026-12-20 15:01", "TRY 46 API", "Etkin API fiyatı"],
    ["2026-12-20 Kayıt: 2026-12-20 15:00", "TRY 45 API", "Düzeltildi API fiyatı"],
    ["2026-12-20 Kayıt: 2026-12-20 15:00", "TRY 44 Elle", "Düzeltildi API fiyatı"],
], False)

# The flag only picks a fixed text.
with provider(), now_is(at(2026, 12, 20, 12, 6)):
    odd = c.get("/fiyatlar/?refresh=%3Cb%3Ex%3C/b%3E").content.decode()
    assert shown(odd) == [] and "<b>x</b>" not in odd and "&lt;b&gt;x" not in odd

# A manual price for the fetched date is refused on its card.
with provider(), now_is(at(2026, 12, 20, 12, 6)):
    block = re.search(rf'action="/fiyatlar/{eur.pk}/#fiyat-{eur.pk}"[^>]*>(.*?)</form>', page, re.S)[1]
    data = {name: re.search(rf'name="{name}"[^>]*value="([^"]*)"', block)[1]
            for name in ("csrfmiddlewaretoken", "expected_latest_id", "submission_key")}
    res = c.post(f"/fiyatlar/{eur.pk}/", {**data, "unit_price": "50", "effective_date": TODAY.isoformat()})
assert res.status_code == 200 and "Bu tarih için API fiyatı kayıtlı; elle fiyat girilemez." in res.content.decode()

# Access rules of the button.
assert c.get("/fiyatlar/guncelle/").status_code == 405
assert c.post("/fiyatlar/guncelle/").status_code == 403  # no CSRF token
anonymous = Client(HTTP_HOST="127.0.0.1").post("/fiyatlar/guncelle/")
assert anonymous.status_code == 302 and anonymous.url.startswith("/login/")
''')


def test_an_unfinished_round_is_said_on_the_page_and_never_shown_as_success(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
NOTE = "Son fiyat kontrolü tamamlanmadı; kayıtlı fiyatlar gösteriliyor."
FAILED = "Fiyatların tamamı alınamadı; kayıtlı fiyatlar gösteriliyor."
DOWN = PriceProviderError()
make_account(owner, "Euro", "EUR", "1"); make_account(owner, "Dolar", "USD", "1"); eur = asset_for(owner, "EUR")
c = signed_in(owner)
def panel(when, query="", **answers):
    """(class, text) of every message in the panel, and the line with the two times."""
    with provider(**answers), now_is(when):
        html = c.get("/fiyatlar/" + query).content.decode()
    part = re.search(r'<section class="price-refresh".*?</section>', html, re.S)[0]
    line = re.search(r'<p class="muted">(Son kontrol.*?)</p>', part, re.S)[1]
    return re.findall(r'<(?:div|p) class="([^"]*)" role="status">(.*?)</', part), " ".join(line.split())

# The visit itself makes the failing round. EUR was saved before USD failed.
messages, line = panel(at(2026, 12, 20, 12, 0), EUR={TODAY: "45"}, USD=DOWN)
assert messages == [("stale-note", NOTE)] and line == "Son kontrol: 2026-12-20 15:00 · Son başarılı kontrol: henüz yok"
assert [row[0] for row in stored()] == ["EUR"]
# No typed or outdated result contradicts it, and the failure is said once.
for query, text in (("saved", NOTE), ("current", NOTE), ("recent", NOTE), ("failed", FAILED), ("x", NOTE)):
    assert panel(at(2026, 12, 20, 12, 1), "?refresh=" + query)[0] == [("stale-note", text)], query
with provider() as fake, now_is(at(2026, 12, 20, 12, 0)):
    assert c.post("/fiyatlar/guncelle/")["Location"] == "/fiyatlar/?refresh=recent" and fake.calls == []
# It stays on a page that refuses a typed price.
with provider(), now_is(at(2026, 12, 20, 12, 1)):
    refused = c.post(f"/fiyatlar/{eur.pk}/", {"unit_price": "x"}).content.decode()
assert refused.count(NOTE) == 1

# A good round ends it; "recent" is then plain information, not a success.
messages, line = panel(at(2026, 12, 20, 12, 30), EUR={TODAY: "45"}, USD={TODAY: "41"})
assert messages == [] and line == "Son kontrol: 2026-12-20 15:30"
for query, expected in (("saved", ("success-state", "Fiyatlar güncellendi.")), ("current", ("success-state", "Fiyatlar zaten güncel.")),
                        ("recent", ("muted", "Fiyatlar az önce kontrol edildi.")), ("failed", ("stale-note", FAILED))):
    assert panel(at(2026, 12, 20, 12, 31), "?refresh=" + query)[0] == [expected], query
# Down again: the time of the last good round stays visible.
messages, line = panel(at(2026, 12, 20, 13, 0), "?refresh=saved", EUR=DOWN)
assert messages == [("stale-note", NOTE)] and line == "Son kontrol: 2026-12-20 16:00 · Son başarılı kontrol: 2026-12-20 15:30"
''')


def test_fetched_prices_keep_the_page_query_count_and_the_settings_check(run_django, migrated_prototype):
    run_django(FETCH_SETUP + r'''
make_account(owner, "Euro", "EUR", "1")
def queries():
    with CaptureQueriesContext(connection) as captured:
        price_list(owner, clock=clock)
    return len(captured)
before = queries()
with provider(EUR={TODAY: "45"}):
    refresh_prices(owner, clock=clock)
assert queries() == before
try:
    with transaction.atomic():
        PriceObservation.objects.update(source="other")
except IntegrityError as error:
    assert "price_known_source" in str(error)
else:
    raise AssertionError("unknown source accepted")
''')


def test_migration_0011_keeps_existing_prices_both_ways(run_django, migrated_prototype):
    run_django(PRICE_SETUP + HISTORY + r'''
from django.core.management import call_command
from django.db.migrations.executor import MigrationExecutor
make_account(owner, "Euro", "EUR", "1")
eur = asset_for(owner, "EUR")
save(owner, eur, "1.12345678", TODAY); save(owner, eur, "1.2", TODAY)
rows = list(PriceObservation.objects.order_by("pk").values())
settings_rows = list(UserSettings.objects.values("owner_id", "reporting_currency", "minor_unit_scale", "timezone"))
call_command("migrate", "django_app", "0010", interactive=False, verbosity=0)
old = MigrationExecutor(connection).loader.project_state([("django_app", "0010_price_observations")]).apps
kept = list(old.get_model("django_app", "PriceObservation").objects.order_by("pk").values())
assert kept == [{k: v for k, v in row.items() if k != "source"} for row in rows]
call_command("migrate", interactive=False, verbosity=0)
assert list(PriceObservation.objects.order_by("pk").values()) == rows and {r["source"] for r in rows} == {"manual"}
assert list(UserSettings.objects.values("owner_id", "reporting_currency", "minor_unit_scale", "timezone")) == settings_rows
''')
