"""TASK-040 / TASK-008B: Overview donut payload, grouping, shares, unknown values, script scope (synthetic data only)."""

from test_accounts import SETUP

HELPERS = r'''
import json
import re
from finance_tracker.django_app.models import Asset, HoldingObservation
from finance_tracker.django_app.services import record_price
def make(user, name, amount, unit="USD"):
    return create_savings_account(user, name=name, unit=unit, opening_balance=amount, submission_key=uuid4()).account
def dashboard(who=owner, query=""):
    c = Client(HTTP_HOST="127.0.0.1"); c.force_login(who)
    html = c.get("/" + query).content.decode()
    match = re.search(r'<script id="overview-data" type="application/json">(.*?)</script>', html, re.S)
    return html, (json.loads(match[1]) if match else None)
def by_account(who=owner):
    """The page together with the distribution by account that it is built from."""
    html, data = dashboard(who)
    return html, {"slices": recorded_accounts(who)["account_slices"], "unknown": data["unknown"]}
def words(html):
    return " ".join(re.sub(r"<[^>]*>", " ", html).split())
def total(html):
    """The total in the band."""
    return re.search(r'<div class="total[^"]*">(.*?)</div>', html, re.S)[1]
def card(html, heading):
    """The section labelled by this heading, or None."""
    found = re.search(rf'<section class="[^"]*" aria-labelledby="{heading}">.*?</section>', html, re.S)
    return found and found[0]
def bars(html):
    """Rows of the account card as (text, (max, value, colour class) of the bar or None)."""
    found = []
    for row in re.findall(r"<li>(.*?)</li>", re.search(r'<ul class="account-bars">(.*?)</ul>', html, re.S)[1], re.S):
        bar = re.search(r'<progress class="([\w-]+)" max="(\d+)" value="(\d+)"', row)
        found.append((words(row), bar and (int(bar[2]), int(bar[3]), bar[1])))
    return found
def aria(html):
    return re.search(r'<canvas id="overview-chart" role="img" aria-label="([^"]*)"', html)[1]
def legend(html):
    """Rows of the visible distribution list as (swatch class, text with single spaces)."""
    block = re.search(r'<ul class="distribution-list"[^>]*>(.*?)</ul>', html, re.S)
    rows = re.findall(r"<li>(.*?)</li>", block[1], re.S) if block else []
    return [(re.search(r"swatch (sw-\w+)", row)[1], " ".join(re.sub(r"<[^>]*>", " ", row).split())) for row in rows]
def account_swatches(html):
    return re.findall(r"swatch (sw-\w+)", re.search(r"<tbody>.*?</tbody>", html, re.S)[0])
def price(user, unit, amount):
    asset = (Asset.objects.get(owner=user, kind="gold") if unit == "gold"
             else Asset.objects.get(owner=user, kind="currency", currency=unit))
    record_price(user, asset_id=asset.pk, expected_latest_id=0, unit_price=amount,
                 effective_date=datetime.now(timezone.utc).date() - timedelta(days=1), submission_key=uuid4())
'''


def test_payload_has_only_the_owners_known_accounts_as_exact_integers(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
other = User.objects.create_user("other@example.invalid", password)
make(other, "OTHER-OWNER-NAME", "999.00")
make(owner, "Vadesiz", "1250.50"); make(owner, "Tatil", "0.05")
html, data = by_account()
ids = dict(Account.objects.filter(owner=owner).values_list("name", "pk"))
assert data["unknown"] == 0 and sorted(data["slices"], key=lambda item: item["name"]) == [
    {"name": "Tatil", "unit": "USD", "id": ids["Tatil"], "minor": 5, "text": "USD 0.05", "share": "%0.0"},
    {"name": "Vadesiz", "unit": "USD", "id": ids["Vadesiz"], "minor": 125050, "text": "USD 1,250.50", "share": "%100.0"}], data
assert all(type(item["minor"]) is int for item in data["slices"])
assert "OTHER-OWNER-NAME" not in html and "999.00" not in html
assert "USD 1,250.50" in card(html, "by-account-heading")
# Maximum in-range total: exact total text, small-font class, integers stay exact in the payload.
big = User.objects.create_user("big@example.invalid", password)
make(big, "Bir", "46116860184273879.03"); make(big, "İki", "46116860184273879.04")
html, data = by_account(big)
assert "92,233,720,368,547,758.07" in html and "total-xl" in html
assert [item["minor"] for item in data["slices"]] == [4611686018427387903, 4611686018427387904]
# Two maximum balances overflow signed-64-bit total (BR-011): total unknown, individual slices stay exact.
huge = User.objects.create_user("huge@example.invalid", password)
make(huge, "Bir", "92233720368547758.07"); make(huge, "İki", "92233720368547758.07")
html, data = by_account(huge)
assert "desteklenen sınırı aşıyor" in html and "Bilinmiyor" in html
assert [item["minor"] for item in data["slices"]] == [9223372036854775807] * 2
''')


def test_script_in_an_account_name_cannot_leave_the_json_block(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
make(owner, "</script><img src=x onerror=alert(1)>", "1.00")
html, data = by_account()
assert data["slices"][0]["name"] == "</script><img src=x onerror=alert(1)>"
assert "<img src=x" not in html and "</script><img" not in html
assert "&lt;/script&gt;&lt;img" in html
assert "alert" not in json.dumps(dashboard()[1])  # only fixed type names reach the script block
''')


def test_unknown_accounts_are_never_slices_but_stay_visible(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
make(owner, "Bilinen", "10.00")
lost = make(owner, "Fiyatsız", "5.00")
BalanceObservation.objects.filter(account=lost).delete()
html, data = by_account()
assert [item["name"] for item in data["slices"]] == ["Bilinen"] and data["unknown"] == 1
assert "Fiyatsız" not in aria(html) and "1 hesap için değer bilinmiyor" in aria(html)
table = re.search(r"<tbody>.*?</tbody>", html, re.S)[0]
assert "Fiyatsız" in table and "değer bilinmiyor" in table
assert "Değer bilinmiyor — boyut temsilidir" in html and "Eksik" in html and "sıfır kabul edilmez" in html
# Every account unknown: no slices, the marker is still requested.
solo = User.objects.create_user("solo@example.invalid", password)
BalanceObservation.objects.filter(account=make(solo, "Hiç", "1.00")).delete()
html, data = by_account(solo)
assert data == {"slices": [], "unknown": 1} and "1 hesap için değer bilinmiyor" in aria(html)
centre = total(html)
assert "Bilinmiyor" in centre and "0.00" not in centre and "USD" not in centre  # never a known-looking zero
# Nothing recorded: empty state, no chart payload and no chart scripts.
empty = User.objects.create_user("empty@example.invalid", password)
html, data = dashboard(empty)
assert data is None and "Henüz kayıtlı bakiye yok" in html and "chart.umd" not in html and "overview.js" not in html
# All zero: the total is still shown and nothing is marked unknown.
zero = User.objects.create_user("zero@example.invalid", password)
make(zero, "A", "0.00"); make(zero, "B", "0")
html, data = by_account(zero)
centre = total(html)
assert "0.00" in centre and "Bilinmiyor" not in centre
assert data["unknown"] == 0 and [i["minor"] for i in data["slices"]] == [0, 0] and "0.00" in html
''')


def test_exact_share_text_and_scripts_only_on_the_overview(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
for name, amount in [("A", "10.00"), ("B", "30.00"), ("C", "60.00")]:
    make(owner, name, amount)
html, data = by_account()
assert re.findall(r"%[\d.]+", words(card(html, "by-account-heading"))) == ["%60.0", "%30.0", "%10.0"]  # largest first
assert re.findall(r"%[\d.]+", card(html, "by-type-heading")) == ["%100.0"]
assert [item["share"] for item in data["slices"]] == ["%10.0", "%30.0", "%60.0"]
assert "vendor/chartjs/chart.umd.min.js" in html and "prototype/overview.js" in html
assert "holdings.js" not in html
c = Client(HTTP_HOST="127.0.0.1"); c.force_login(owner)
anon = Client(HTTP_HOST="127.0.0.1")
for page in (c.get("/accounts/"), c.get("/accounts/create/"), anon.get("/login/"), anon.get("/missing/")):
    text = page.content.decode()
    assert "chart.umd" not in text and "overview.js" not in text and "overview-data" not in text
    assert "holdings.js" not in text
''')


def test_the_table_lists_every_account_in_the_colour_of_its_unit(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
for number, unit in enumerate(["USD", "gold", "USD", "TRY", "EUR", "USD", "USD", "USD"], 1):
    make(owner, f"Hesap {number}", f"{number}.00", unit)
for unit in ("gold", "TRY"):
    price(owner, unit, "1")
html, data = by_account()
assert account_swatches(html) == ["sw-usd", "sw-gold", "sw-usd", "sw-try", "sw-unknown", "sw-usd", "sw-usd", "sw-usd"]
assert len(data["slices"]) == 7
''')


def test_overview_lists_unpriced_holdings_from_active_accounts_only(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
from finance_tracker.django_app.services import set_account_archived
make(owner, "Bir", "70.00", unit="USD")
make(owner, "İki", "50.00", unit="USD")
make(owner, "TL Hesabı", "100", unit="TRY")
make(owner, "Altın 1", "1.25", unit="gold")
make(owner, "Altın 2", "0.75", unit="gold")
c_acc = make(owner, "Arşivlik", "9", unit="gold")
set_account_archived(owner, account_id=c_acc.pk, expected_version=1, archived=True)
html, data = dashboard()
assert "120.00" in html
assert "Fiyatı girilmemiş varlıklar: 100 TRY, 2 Gram altın — fiyat girilince toplama eklenecek." in html
assert "Arşivlik" not in html and "9 Gram altın" not in html
''')


def test_type_grouping_is_the_default_and_both_groupings_sum_to_the_subtotal(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
from finance_tracker.django_app.services import set_reporting_currency
set_reporting_currency(owner, "TRY")
make(owner, "Altın Hesabı", "2", "gold"); make(owner, "Birinci", "100.00", "TRY"); make(owner, "İkinci", "200.00", "TRY")
price(owner, "gold", "50.005")
lost = make(owner, "Kayıp", "7", "EUR")  # no price: unknown
foreign = User.objects.create_user("other@example.invalid", password)
make(foreign, "YABANCI", "123456.00", "EUR")
view = recorded_accounts(owner)
assert "group" not in view and view["total_balance"] == "400.01" and not view["total_complete"]
assert view["chart"] == {"slices": [
    {"name": "TL", "unit": "TRY", "minor": 30000, "text": "TRY 300.00", "share": "%75.0"},
    {"name": "Gram altın", "unit": "gold", "minor": 10001, "text": "TRY 100.01", "share": "%25.0"}], "unknown": 1}
assert [(item["name"], item["id"], item["unit"]) for item in view["account_slices"]] == [
    (card["name"], card["id"], card["unit"]) for card in view["accounts"] if card["minor"] is not None]
for slices in (view["chart"]["slices"], view["account_slices"]):
    assert sum(item["minor"] for item in slices) == 40001

html, data = dashboard()
assert data == view["chart"] and "YABANCI" not in html and "123,456" not in html
assert aria(html) == ("Varlık türüne göre dağılım: TL TRY 300.00; Gram altın TRY 100.01; "
                      "1 hesap için değer bilinmiyor (dış kesikli yay, pay değil)")
assert legend(html) == [("sw-try", "TL TRY 300.00 %75.0"), ("sw-gold", "Gram altın TRY 100.01 %25.0"),
                        ("sw-unknown", "1 hesapta değeri bilinmeyen kısım var; o kısım dağılıma dahil değil")]
colours = {card["name"]: card["swatch"] for card in view["accounts"]}
assert colours == {"Altın Hesabı": "gold", "Birinci": "TRY", "İkinci": "TRY", "Kayıp": None}
assert account_swatches(html) == [f"sw-{(colours[card['name']] or 'unknown').lower()}" for card in view["accounts"]]
assert account_swatches(html).count("sw-unknown") == 1
# The same page shows the accounts, largest first and in the colour of their type.
assert bars(html) == [("İkinci TRY TRY 200.00 %50.0", (20000, 20000, "sw-try")),
                      ("Altın Hesabı 2 Gram altın TRY 100.01 %25.0", (20000, 10001, "sw-gold")),
                      ("Birinci TRY TRY 100.00 %25.0", (20000, 10000, "sw-try"))]
assert "1 hesabın değeri bilinmiyor" in card(html, "by-account-heading")
''')


def test_both_distributions_are_visible_and_the_address_changes_nothing(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
make(owner, "Tatil", "5.00")
def stable(html):
    return re.sub(r'name="csrfmiddlewaretoken" value="[^"]*"', "", html)
plain, data = dashboard()
assert [item["name"] for item in data["slices"]] == ["USD"] and legend(plain) == [("sw-usd", "USD USD 5.00 %100.0")]
assert bars(plain) == [("Tatil USD USD 5.00 %100.0", (500, 500, "sw-usd"))] and "segmented" not in plain
for query in ("?dagilim=hesap", "?dagilim=", "?dagilim=tur", "?dagilim=HESAP", "?dagilim=account", "?dagilim=%3Cscript%3E", "?dagilim=hesap&dagilim=x"):
    html, _ = dashboard(query=query)
    assert stable(html) == stable(plain), query
    assert "%3Cscript" not in html and "&lt;script&gt;" not in html and "dagilim" not in html
''')


def test_a_type_keeps_its_colour_when_another_type_is_missing(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
from finance_tracker.django_app.services import set_account_archived
accounts = {unit: make(owner, unit, "10", unit) for unit in ("TRY", "USD", "EUR", "gold")}
for unit in ("TRY", "EUR", "gold"):
    price(owner, unit, "2")
def colours():
    html, data = dashboard()
    classes = [name for name, _ in legend(html)]
    assert classes == [f"sw-{item['unit'].lower()}" for item in data["slices"]]
    assert {bar[2] for _, bar in bars(html)} == set(classes) == set(account_swatches(html))
    return classes
assert colours() == ["sw-try", "sw-usd", "sw-eur", "sw-gold"]
set_account_archived(owner, account_id=accounts["TRY"].pk, expected_version=1, archived=True)
set_account_archived(owner, account_id=accounts["EUR"].pk, expected_version=1, archived=True)
assert colours() == ["sw-usd", "sw-gold"]
''')


def test_no_invented_shares_for_zero_or_unknown_portfolios(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
def no_shares(html):
    return not re.search(r"\d\s*%|%\s*\d|Pay\b", html)
zero = User.objects.create_user("zero@example.invalid", password)
make(zero, "A", "0.00"); make(zero, "B", "0"); make(zero, "C", "0", "gold")
for read, names in ((dashboard, ["USD", "Gram altın"]), (by_account, ["A", "B", "C"])):
    html, data = read(zero)
    assert [(i["name"], i["minor"], i["share"]) for i in data["slices"]] == [(name, 0, None) for name in names]
    assert no_shares(html) and html.count("Bilinen değerlerin hepsi sıfır olduğu için pay gösterilmiyor.") == 1
assert [text for _, text in legend(html)] == ["USD USD 0.00", "Gram altın USD 0.00"]
assert bars(html) == [("A USD USD 0.00", None), ("B USD USD 0.00", None), ("C 0 Gram altın USD 0.00", None)]
unknown = User.objects.create_user("unknown@example.invalid", password)
make(unknown, "Fiyatsız", "3", "gold")
for read in (dashboard, by_account):
    html, data = read(unknown)
    assert data == {"slices": [], "unknown": 1}
    assert aria(html).startswith("Varlık türüne göre dağılım: Bilinen bakiye yok; 1 hesap için değer bilinmiyor")
    assert legend(html) == [("sw-unknown", "1 hesapta değeri bilinmeyen kısım var; o kısım dağılıma dahil değil")]
    assert no_shares(html) and html.count("Bilinen değer olmadığı için pay gösterilmiyor.") == 1
    assert "girilince dağılım burada görünür" in html and "<progress" not in html
    assert "1 hesabın değeri bilinmiyor" in card(html, "by-account-heading")
# The price is already there but the value passes the limit: entering one is no way out.
over = User.objects.create_user("over@example.invalid", password)
make(over, "Dev", "9" * 20, "gold"); price(over, "gold", "9" * 20)
html, data = dashboard(over)
assert data == {"slices": [], "unknown": 1} and "Bilinen değer olmadığı için pay gösterilmiyor." in html
assert "girilince dağılım burada görünür" not in html
''')


def test_overflow_shows_no_invented_type_sum_or_share(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
top = "92233720368547758.07"
# One type passes the limit: no type slice at all, because the others alone would look like the whole.
huge = User.objects.create_user("huge@example.invalid", password)
make(huge, "Bir", top); make(huge, "İki", "0.01"); make(huge, "Üç", "1", "gold")
price(huge, "gold", "1")
view = recorded_accounts(huge)
assert view["total_overflow"] and view["total_balance"] is None and view["chart"] == {"slices": [], "unknown": 0}
assert {card["name"]: card["swatch"] for card in view["accounts"]} == {"Bir": "USD", "İki": "USD", "Üç": "gold"}
html, data = dashboard(huge)
assert aria(html) == "Varlık türüne göre dağılım: Toplam desteklenen sınırı aşıyor"
assert legend(html) == [] and "92,233,720,368,547,758.08" not in html
centre = total(html)
assert "Bilinmiyor" in centre and "sw-unknown" not in html
# The types fit one by one but not together: exact amounts stay, shares do not.
split = User.objects.create_user("split@example.invalid", password)
make(split, "Bir", top); make(split, "İki", "1", "gold"); price(split, "gold", "1")
for who, read, names in ((split, dashboard, ["USD", "Gram altın"]), (split, by_account, ["Bir", "İki"]), (huge, by_account, ["Bir", "Üç", "İki"])):
    html, data = read(who)
    assert sorted(i["name"] for i in data["slices"]) == sorted(names) and {i["share"] for i in data["slices"]} == {None}
    assert len(legend(html) if read is dashboard else bars(html)) == len(names) and not re.search(r"%\d", html)
    assert "<progress" not in html  # without a total no bar may look like a part of it
for who in (huge, split):
    html, _ = dashboard(who)
    assert "Toplam tutar desteklenen sınırı aşıyor" in html
    assert html.count("Toplam desteklenen sınırı aştığı için pay gösterilmiyor.") == 1
    assert "olmadığı için pay" not in html and "sıfır olduğu için" not in html
''')


def test_every_warning_is_on_the_page_once(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
old = datetime.now(timezone.utc) - timedelta(days=20)
make(owner, "Nakit", "10.00"); make(owner, "Altın", "2", "gold"); make(owner, "Euro", "3", "EUR"); make(owner, "TL", "92233720368547758.07", "TRY")
gold = Asset.objects.get(owner=owner, kind="gold")
record_price(owner, asset_id=gold.pk, expected_latest_id=0, unit_price="5", effective_date=old.date(), submission_key=uuid4())
price(owner, "TRY", "2")
BalanceObservation.objects.filter(account=make(owner, "Eksik", "1.00")).delete()
notes = re.findall(r'<p[^>]*role="status"[^>]*>.*?</p>|<p class="unknown-note">.*?</p>|<h2 id="balance-heading">.*?</h2>', dashboard()[0], re.S)
text = " ".join(notes)
for part in ("Eski fiyat", "Fiyatı girilmemiş varlıklar: 3 EUR", "sınırı aştığı için bilinmiyor", "Bazı nakit bilgileri eksik", "Değer bilinmiyor — boyut", "Bilinen kayıtlı ara toplam · Eksik"):
    assert text.count(part) == 1, part
''')


def test_doors_summarise_every_section(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
from finance_tracker.finance_rules import previous_month
from finance_tracker.django_app.goals import create_goal
from finance_tracker.django_app.models import Notification
from finance_tracker.django_app.reports import generate_report
from finance_tracker.django_app.services import set_account_archived
def doors(who):
    html, _ = dashboard(who)
    rows = re.findall(r'<a href="([^"]*)">(.*?)</a>', re.search(r'<ul class="doors">(.*?)</ul>', html, re.S)[1], re.S)
    assert [href for href, _ in rows] == ["/accounts/", "/hedefler/", "/fiyatlar/", "/gecmis/", "/raporlar/", "/bildirimler/"]
    return [words(row) for _, row in rows]
def someone(name):
    return User.objects.create_user(f"{name}@example.invalid", password)
today = datetime.now(timezone(timedelta(hours=3))).date()
MONTHS = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
last_month = previous_month(today)[0]
month = f"{MONTHS[last_month.month - 1]} {last_month.year}"
stranger = someone("other")
make(stranger, "YABANCI", "5", "gold")  # its missing price, its account and its report must not count here
generate_report(stranger, period_start=last_month, expected_latest_id=0)
assert doors(owner) == ["Hesaplar Henüz hesap yok", "Hedefler Etkin hedef yok", "Fiyatlar Fiyat gerekmiyor",
                        "Geçmiş Henüz kayıt yok", f"Raporlar {month} raporu yok", "Bildirimler Yeni bildirim yok"]
only = make(owner, "Nakit", "10")
create_goal(owner, name="Tatil", target="5", target_date=today, submission_key=uuid4())
assert doors(owner)[:4] == ["Hesaplar 1 hesap", "Hedefler 1 etkin hedef", "Fiyatlar Fiyat gerekmiyor", f"Geçmiş Son kayıt: {today}"]
set_account_archived(owner, account_id=only.pk, expected_version=1, archived=True)
assert doors(owner)[:4] == ["Hesaplar Etkin hesap yok", "Hedefler 1 etkin hedef", "Fiyatlar Fiyat gerekmiyor", f"Geçmiş Son kayıt: {today}"]
first = generate_report(owner, period_start=last_month, expected_latest_id=0).report
generate_report(owner, period_start=last_month, expected_latest_id=first.pk)
assert doors(owner)[4] == f"Raporlar {month} raporu hazır"

def prices(who):
    return doors(who)[2].removeprefix("Fiyatlar ")
who = someone("prices")
make(who, "Boş", "0", "EUR"); assert prices(who) == "Fiyat girilmedi"  # nothing held, so no price is missing
make(who, "Altın", "1", "gold"); assert prices(who) == "Eksik fiyat var"
gold = Asset.objects.get(owner=who, kind="gold")
old = record_price(who, asset_id=gold.pk, expected_latest_id=0, unit_price="5", effective_date=today - timedelta(days=20), submission_key=uuid4())
assert prices(who) == "Eski fiyat var"
make(who, "Lira", "1", "TRY"); assert prices(who) == "Eksik fiyat var"  # missing comes before old
price(who, "TRY", "1"); assert prices(who) == "Eski fiyat var"
record_price(who, asset_id=gold.pk, expected_latest_id=old.price.pk, unit_price="6", effective_date=today, submission_key=uuid4())
assert prices(who) == "Fiyatlar güncel"
who = someone("large")
make(who, "Altın", "92233720368547758.07", "gold")
gold = Asset.objects.get(owner=who, kind="gold")
old = record_price(who, asset_id=gold.pk, expected_latest_id=0, unit_price="5", effective_date=today - timedelta(days=20), submission_key=uuid4())
assert "desteklenen sınırı aştığı" in dashboard(who)[0] and prices(who) == "Değer sınırı aşıyor"
record_price(who, asset_id=gold.pk, expected_latest_id=old.price.pk, unit_price="5", effective_date=today, submission_key=uuid4())
assert "desteklenen sınırı aştığı" in dashboard(who)[0] and prices(who) == "Değer sınırı aşıyor"  # old or new, a price exists; only the value is unknown
''')


def test_notification_door_counts_unread_ones_without_another_query(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
from django.db import connection
from django.test.utils import CaptureQueriesContext
from finance_tracker.django_app.services import create_recurring_flow
now = datetime.now(timezone.utc); past = now - timedelta(days=10)
acc = create_savings_account(owner, name="Ana", unit="USD", opening_balance="10", submission_key=uuid4(), clock=lambda: past).account
due = (now - timedelta(days=2)).date()
create_recurring_flow(owner, account_id=acc.pk, name="Harçlık", direction="add", amount="1.00", weekday=due.isoweekday(),
                      month_day=None, start_date=due, submission_key=uuid4(), clock=lambda: past)
with CaptureQueriesContext(connection) as queries:
    html, _ = dashboard()
assert "Bildirimler 1 okunmamış" in words(re.search(r'<ul class="doors">(.*?)</ul>', html, re.S)[1])
assert sum("django_app_notification" in q["sql"] and "COUNT" in q["sql"] for q in queries) == 1
assert sum("django_app_monthlyreport" in q["sql"] for q in queries) == 1  # the report door asks once, whether or not there is one
''')


def test_hub_shows_the_five_largest_accounts_and_the_table_all(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
for number in (3, 1, 5, 2, 4):
    make(owner, f"Hesap {number}", f"{number}.00")
def link(html):
    return re.search(r'<header>.*?<a href="/accounts/"[^>]*>(.*?)</a>', card(html, "by-account-heading"), re.S)[1]
html, _ = dashboard()
assert [text.split(" USD")[0] for text, _ in bars(html)] == [f"Hesap {n}" for n in (5, 4, 3, 2, 1)] and "Tümü" not in link(html)
make(owner, "Hesap 6", "6.00")
html, _ = dashboard()
assert [text.split(" USD")[0] for text, _ in bars(html)] == [f"Hesap {n}" for n in (6, 5, 4, 3, 2)] and "Tümü (6)" in link(html)
assert [bar[:2] for _, bar in bars(html)] == [(600, n * 100) for n in (6, 5, 4, 3, 2)]
assert len(re.findall(r'<th scope="row">', html)) == 6 and "6 kayıtlı deneme hesabı." in html
# The note counts accounts without a value, not the ones that only have no bar.
assert "hesabın değeri bilinmiyor" not in card(html, "by-account-heading")
make(owner, "Altın", "1", "gold")
assert "1 hesabın değeri bilinmiyor." in card(dashboard()[0], "by-account-heading")
# The bottom bar of a phone has this link, so the band repeats it on wide screens only.
assert 'class="button wide-only" href="/accounts/create/"' in html
''')


def test_pages_without_an_active_account(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
from finance_tracker.django_app.services import capture_snapshots, set_account_archived
CARDS = ("by-type-heading", "by-account-heading", "goal-card-heading")
html, data = dashboard()
assert data is None and [card(html, name) for name in CARDS] == [None] * 3 and '<ul class="doors">' in html
assert "Henüz kayıtlı bakiye yok" in html and 'class="button" href="/accounts/create/"' in html and "<table" not in html
days = [datetime.now(timezone.utc) - timedelta(days=n) for n in (3, 2, 1)]
only = create_savings_account(owner, name="Eski", unit="USD", opening_balance="10", submission_key=uuid4(), clock=lambda: days[0]).account
for day in days[:2]:
    capture_snapshots(owner, clock=lambda: day)
set_account_archived(owner, account_id=only.pk, expected_version=1, archived=True, clock=lambda: days[2])
html, data = dashboard()
assert data is None and [bool(card(html, name)) for name in CARDS] == [False, False, True]
assert "Henüz kayıtlı bakiye yok" in html and 'class="total' not in html and "history-chart" in html and "overview.js" not in html
''')


def test_brand_theme_and_sign_out_are_on_the_hub_once(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
make(owner, "Nakit", "10.00")
c = Client(HTTP_HOST="127.0.0.1"); c.force_login(owner)
for path in ("/", "/accounts/"):
    html = c.get(path).content.decode()
    for part in ('id="theme-toggle"', 'action="/logout/"', 'class="brand"', "<h1"):
        assert html.count(part) == 1, (path, part)
band = re.search(r'<section class="band".*?</section>', dashboard()[0], re.S)[0]
assert 'data-bs-theme="dark"' in band and 'id="theme-toggle"' in band and '<h1 class="sr-only">Ana ekran</h1>' in band
''')
