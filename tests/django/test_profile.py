"""TASK-030: optional monthly income and expense estimates and their explicit review (TC-062, SQLite)."""

from test_goals import WEB

PROFILE = WEB + r'''
from contextlib import contextmanager
from decimal import Decimal
from unittest.mock import patch
from finance_tracker.django_app.financial_profile import confirm_profile, profile_summary, save_profile
from finance_tracker.django_app.models import FinancialProfile
def save(income="1000.00", expenses="750.25", version=0, who=owner, clock=CLOCK):
    return save_profile(who, expected_version=version, income=income, expenses=expenses, clock=clock)
def confirm(version, who=owner, clock=CLOCK):
    return confirm_profile(who, expected_version=version, clock=clock)
def summary(who=owner, today=date(2026, 12, 20)):
    return profile_summary(who, today=today)
def stored(who=owner):
    return FinancialProfile.objects.filter(owner=who).values().first()
def words(html):
    """The page as it is read: main only, without tags."""
    return " ".join(re.sub(r"<[^>]+>", " ", html.split("<main", 1)[1].split("</main>", 1)[0]).split())
def sent(income="1000.00", expenses="750.25", version=0):
    return {"income": income, "expenses": expenses, "expected_version": version}
@contextmanager
def now_is(when):
    with patch("finance_tracker.django_app.views.utc_now", side_effect=when):
        yield
def zero(html):
    """A zero amount that is shown, not the end of a larger number."""
    return re.search(r"(?<![\d,])0\.00", words(html)) is not None
CONFIRM = 'action="/profil/onay/'
'''


def test_blank_is_unknown_and_zero_is_known(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account()
assert summary() is None
saved = save("1000.00", "  ")
assert (saved.income_minor, saved.expenses_minor, saved.version) == (100000, None, 1)
assert summary() == {"income_minor": 100000, "expenses_minor": None, "surplus_minor": None,
                     "reviewed_on": date(2026, 12, 20), "review_due": False, "version": 1}
html = page("/profil/"); text = words(html)
assert "gider tahmini eksik" in text and "USD 1,000.00" in text and not zero(html), text
save("", "20.00", 1)
assert "gelir tahmini eksik" in words(page("/profil/"))
save("0", "0.00", 2)
assert summary()["income_minor"] == summary()["expenses_minor"] == summary()["surplus_minor"] == 0
html = page("/profil/")
assert "eksik" not in words(html) and zero(html) and 'name="income" value="0.00"' in html and "Tahmini aylık fazla USD 0.00" in words(html)
# Both blank: there is no estimate, so nothing to confirm and nothing to be late with.
save("", "", 3)
late = summary(today=date(2027, 12, 20))
assert late["income_minor"] is late["expenses_minor"] is late["surplus_minor"] is None and late["review_due"] is False
html = page("/profil/")
assert "Henüz tahmin girmediniz" in html and CONFIRM not in html and not zero(html)
before = stored()
rejects(lambda: confirm(4), code="invalid")
assert stored() == before
''')


def test_surplus_needs_both_values_and_can_be_negative(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account()
save("1000.00", "1200.50")
assert summary()["surplus_minor"] == -20050
text = words(page("/profil/"))
assert "Tahmini aylık açık USD -200.50" in text and "Tahmini aylık fazla" not in text
assert "Tahmindir; gerçek birikim veya bakiye değildir." in text
save("1200.50", "1000.00", 1)
text = words(page("/profil/"))
assert "Tahmini aylık fazla USD +200.50" in text and "Tahmini aylık açık" not in text
assert "Tahmindir; gerçek birikim veya bakiye değildir." in text
save("0", str(Decimal(2**63 - 1).scaleb(-2)), 2)  # the largest deficit still fits
assert summary()["surplus_minor"] == -(2**63 - 1) and "-92,233,720,368,547,758.07" in page("/profil/")
''')


def test_viewing_never_changes_the_review_date(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account(); save(clock=at(2026, 1, 1))
before = stored()
for path in ("/profil/", "/", "/hedefler/", "/profil/"):
    page(path)
assert stored() == before
''')


def test_confirm_changes_only_the_review_date(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account(); save()
before, later = stored(), at(2027, 1, 25)
assert confirm(1, clock=later).version == 2
assert stored() == before | {"reviewed_at": later(), "version": 2}
html = page("/profil/")
assert CONFIRM in html and "2027-01-25" in html
version = re.search(r'action="/profil/onay/[^"]*".*?name="expected_version" value="(\d+)"', html, re.S)[1]
assert posted("/profil/onay/", {"expected_version": version}, 302).url == "/profil/?reviewed=1"
assert "Tahminleriniz gözden geçirildi olarak kaydedildi." in page("/profil/?reviewed=1")
after = stored()
assert after["version"] == 3 and after["reviewed_at"] > before["reviewed_at"]
assert after == before | {name: after[name] for name in ("reviewed_at", "version")}
for data in ({}, {"expected_version": "x"}, {"expected_version": 0}):
    assert "Profil bilgileri geçersiz." in posted("/profil/onay/", data)
assert stored() == after
''')


def test_saving_the_same_values_reviews_again(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account(); save()
later = at(2027, 1, 25)
assert save(version=1, clock=later).version == 2
row = stored()
assert (row["income_minor"], row["expenses_minor"], row["reviewed_at"], row["version"]) == (100000, 75025, later(), 2)
''')


def test_the_filled_form_can_be_sent_back_as_it_is(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account()
posted("/profil/", sent("1234.56", "1000.00"), 302)
before = stored()
form = page("/profil/").split('action="/profil/#', 1)[1]  # the confirm form above has a version of its own
filled = {name: hidden(form, name) for name in ("income", "expenses", "expected_version")}
assert posted("/profil/", filled, 302).url == "/profil/?saved=1"
after = stored()
assert (after["income_minor"], after["expenses_minor"], after["version"]) == (123456, 100000, before["version"] + 1)
assert after["reviewed_at"] > before["reviewed_at"]
''')


def test_review_is_due_on_day_31_in_the_owners_timezone(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account()
# 22:30 UTC on 30 November is already 1 December in Istanbul; day 31 starts there at 21:00 UTC on 31 December.
save(clock=at(2026, 11, 30, 22, 30))
assert summary(today=date(2026, 12, 31))["reviewed_on"] == date(2026, 12, 1)
assert not summary(today=date(2026, 12, 31))["review_due"] and summary(today=date(2027, 1, 1))["review_due"]
NOTE = "30 günden uzun süredir gözden geçirilmedi"
with now_is(at(2026, 12, 31, 20, 59)):
    html = page("/profil/")
    assert NOTE not in html and "2026-12-01" in html
with now_is(at(2026, 12, 31, 21, 0)):
    assert NOTE in page("/profil/")
# In New York the same instants are one local day earlier.
UserSettings.objects.filter(owner=owner).update(timezone="America/New_York")
assert summary()["reviewed_on"] == date(2026, 11, 30)
with now_is(at(2026, 12, 31, 4, 59)):
    assert NOTE not in page("/profil/")
with now_is(at(2026, 12, 31, 5, 0)):
    assert NOTE in page("/profil/")
''')


def test_double_submit_changes_nothing_twice(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account()
def twice(call):
    first = call(CLOCK); before = stored()
    assert call(at(2027, 2, 1)).pk == first.pk and stored() == before, before
    return before["version"]
assert twice(lambda clock: save(clock=clock)) == 1
assert twice(lambda clock: save("5.00", "", 1, clock=clock)) == 2
assert twice(lambda clock: save("5.00", "", 2, clock=clock)) == 3  # unchanged values, sent twice
assert twice(lambda clock: confirm(3, clock=at(2026, 12, 21) if clock is CLOCK else clock)) == 4
assert FinancialProfile.objects.count() == 1
data = sent(version=4)
for _ in range(2):
    assert posted("/profil/", data, 302).url == "/profil/?saved=1"
assert stored()["version"] == 5 and "Profil kaydedildi." in page("/profil/?saved=1")
for _ in range(2):
    posted("/profil/onay/", {"expected_version": 5}, 302)
assert stored()["version"] == 6
''')


def test_lost_first_save_race_replays_the_winner_or_is_stale(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account(); winner = save(); before = stored()
def blind(*args, **kwargs):  # the first lookup runs before the winner commits
    return FinancialProfile.objects.none()
with patch.object(FinancialProfile.objects, "select_for_update", blind):
    assert save().pk == winner.pk
    rejects(lambda: save("1.00"), code="stale")
assert stored() == before
''')


def test_stale_form_is_refused(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account()
rejects(lambda: save(version=1), code="stale")  # there is no row yet
rejects(lambda: confirm(1), code="invalid")
save(); save("2000.00", "1.00", 1)
before = stored()
for version in (0, 1, 3):
    rejects(lambda: save("3.00", "", version), code="stale")
rejects(lambda: confirm(1), code="stale")  # the values changed since that page was opened
for version in (-1, True, "2", None, 2.0):
    rejects(lambda: save(version=version), code="invalid")
    rejects(lambda: confirm(version), code="invalid")
rejects(lambda: confirm(0), code="invalid")
for path, data, box in (("/profil/", sent("3.00", "4.00", 1), "profil-hatasi"), ("/profil/onay/", {"expected_version": 1}, "onay-hatasi")):
    html = posted(path, data)
    assert "Profil başka bir güncellemeyle değişti" in html and f'id="{box}" role="alert"' in html and f'action="{path}#{box}"' in html
    assert 'href="/profil/">Formu güncel bilgilerle yeniden aç' in html
    if path == "/profil/":
        assert 'name="income" value="3.00"' in html and 'name="expenses" value="4.00"' in html
assert stored() == before
# Two confirms after one page: the second page is older than a change it has not seen.
confirm(2, clock=at(2026, 12, 21)); save("9.00", "9.00", 3)
rejects(lambda: confirm(2), code="stale")
rejects(lambda: confirm(3), code="stale")
''')


def test_bad_amounts_are_field_errors_and_keep_the_text(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account()
for bad in ("-1", "1.001", "1.000,50", "NaN", "Infinity", "1e3", str(2**63), "92233720368547758.08", "<b>"):
    rejects(lambda: save(bad, ""), code="invalid")
    rejects(lambda: save("", bad), code="invalid")
    typed = bad.replace("<b>", "&lt;b&gt;")
    html = posted("/profil/", sent(bad, "12.5"))
    assert 'id="id_income_error"' in html and 'id="id_expenses_error"' not in html, bad
    assert f'name="income" value="{typed}"' in html and 'name="expenses" value="12.5"' in html, bad
    html = posted("/profil/", sent("12.5", bad))
    assert 'id="id_expenses_error"' in html and 'id="id_income_error"' not in html, bad
    assert f'name="expenses" value="{typed}"' in html, bad
for bad in (1.5, True, None):
    rejects(lambda: save(bad, ""), code="invalid")
for bad in ("", "-1", "x"):
    assert "Profil bilgileri geçersiz." in posted("/profil/", sent(version=bad)), bad
assert not FinancialProfile.objects.exists()
save("92233720368547758.07", "0.01")
assert stored()["income_minor"] == 2**63 - 1
for values in ({"income_minor": -1}, {"expenses_minor": -1}, {"version": 0}):  # the database refuses them too
    try:
        with transaction.atomic():
            FinancialProfile.objects.update(**values)
    except DatabaseError:
        continue
    raise AssertionError(values)
''')


def test_profile_changes_no_total_goal_movement_or_snapshot(run_django, migrated_prototype):
    run_django(PROFILE + r'''
from finance_tracker.django_app.models import BalanceObservation, SavingsMovement
acc = account(); account(name="Altın", unit="gold", amount="2.5"); flow(acc, "add", "5.00")
item = goal().goal; link(item, acc); capture_snapshots(owner, clock=CLOCK)
MODELS = (Account, Asset, BalanceObservation, Goal, GoalAccountLink, HoldingObservation, SavingsMovement, UpdateBatch,
          UserSettings, WealthSnapshot)
def state():
    return recorded_accounts(owner, clock=CLOCK), listed(), [list(model.objects.order_by("pk").values()) for model in MODELS]
before = state()
save("5000.00", "100.00"); confirm(1); save("", "", 2)
assert state() == before
page("/profil/"); posted("/profil/", sent(version=3), 302); posted("/profil/onay/", {"expected_version": 4}, 302)
assert state() == before  # the page itself saves no point of history either
''')


def test_pages_open_without_a_profile(run_django, migrated_prototype):
    run_django(PROFILE + r'''
acc = account(); item = goal().goal
for path in ("/", "/accounts/", f"/accounts/{acc.pk}/", "/hedefler/", f"/hedefler/{item.pk}/", "/fiyatlar/", "/gecmis/",
             "/bildirimler/", "/profil/"):
    html = page(path)
    # One link in the header, named also without its icon, and marked only on its own page.
    tag, = re.findall(r'<a [^>]*href="/profil/"[^>]*>.*?</a>', html, re.S)
    assert '<span class="label">Profil</span>' in tag and ('aria-current="page"' in tag) == (path == "/profil/"), path
html = page("/profil/")
assert "Henüz tahmin girmediniz" in html and CONFIRM not in html and hidden(html, "expected_version") == "0"
assert not FinancialProfile.objects.exists()
''')


def test_profile_needs_an_account_first(run_django, migrated_prototype):
    run_django(PROFILE + r'''
set_reporting_currency(owner, "EUR")  # settings alone are not enough: the currency can still change
rejects(save, code="invalid", text="Önce bir hesap oluşturun.")
for html in (page("/profil/"), posted("/profil/", sent()), posted("/profil/onay/", {"expected_version": 1})):
    assert "Önce bir hesap oluşturun." in html and 'href="/accounts/create/"' in html and 'name="income"' not in html
assert not FinancialProfile.objects.exists()
acc = account(unit="EUR")
set_account_archived(owner, account_id=acc.pk, expected_version=acc.version, archived=True, clock=CLOCK)
posted("/profil/", sent(), 302)  # an archived account locks the currency too
assert "EUR 1,000.00" in words(page("/profil/"))
UserSettings.objects.filter(owner=owner).update(reporting_currency="GBP")
rejects(lambda: save(version=1), code="invalid", text="para birimi ayarları desteklenmiyor")
rejects(lambda: confirm(1), code="invalid", text="para birimi ayarları desteklenmiyor")
before = stored()
UNSUPPORTED, REFUSED = "Para birimi desteklenmediği için tahminler gösterilemiyor.", "Mevcut para birimi ayarları desteklenmiyor. Profil kaydedilmedi."
def closed(html):
    """The message stands in place of every amount and form of the page."""
    main = html.split("<main", 1)[1].split("</main>", 1)[0]
    return UNSUPPORTED in main and not any(text in main for text in ("None", "1,000.00", "1000.00", "<form", "Sıfır veya pozitif"))
html = page("/profil/")
assert closed(html) and REFUSED not in html
for path, data in (("/profil/", sent(version=1)), ("/profil/", sent("", "", 1)), ("/profil/", sent("x", "", 1)),
                   ("/profil/onay/", {"expected_version": 1})):
    html = posted(path, data)
    assert closed(html) and REFUSED in html, (path, data)
assert stored() == before
''')


def test_profile_is_private_to_its_owner(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account(); account(other); save("4321.00", "1.00")
before = stored()
foreign = signed_in(other)
html = page("/profil/", foreign)
assert "4,321" not in html and "4321" not in html and "Henüz tahmin girmediniz" in html and summary(other) is None
posted("/profil/onay/", {"expected_version": 1}, 200, foreign)
posted("/profil/", sent("7.00", ""), 302, foreign)
assert stored() == before and stored(other)["income_minor"] == 700
staff = User.objects.create_user("staff@example.invalid", secrets.token_urlsafe(24), is_staff=True)
admin = signed_in(staff)
page("/profil/", admin, 403)
posted("/profil/", sent(), 403, admin); posted("/profil/onay/", {"expected_version": 1}, 403, admin)
for call in (lambda: save(who=staff), lambda: confirm(1, who=staff), lambda: summary(staff)):
    rejects(call, exc=PermissionDenied)
assert client.get("/profil/onay/").status_code == client.put("/profil/").status_code == 405
strict = signed_in(owner, enforce_csrf_checks=True)
posted("/profil/", sent(version=1), 403, strict); posted("/profil/onay/", {"expected_version": 1}, 403, strict)
anonymous = Client(HTTP_HOST="127.0.0.1")
assert anonymous.get("/profil/").url.startswith("/login/") and 'href="/profil/"' not in page("/login/", anonymous)
assert stored() == before
''')


def test_admin_pages_have_no_profile_link(run_django, migrated_prototype):
    from test_admin import ADMIN_SETUP
    run_django(ADMIN_SETUP + r'''
for name in ("admin_members", "admin_invitations", "admin_health", "admin_keys"):
    html = as_admin.get(reverse(name)).content.decode()
    assert 'action="/logout/"' in html and "/profil/" not in html and "Profil" not in html, name
assert 'href="/profil/"' in as_member.get("/").content.decode()
''')


def test_migration_0015_reverses_and_reapplies(run_django, migrated_prototype):
    run_django(PROFILE + r'''
account(); save()
def tables():
    return set(connection.introspection.table_names())
call_command("migrate", "django_app", "0014", interactive=False, verbosity=0)
assert "django_app_financialprofile" not in tables() and Account.objects.count() == 1
call_command("migrate", interactive=False, verbosity=0)
assert "django_app_financialprofile" in tables() and not FinancialProfile.objects.exists()
assert save().version == 1
call_command("makemigrations", check=True, dry_run=True, verbosity=0)
''')
