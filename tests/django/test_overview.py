"""TASK-040 / TASK-008B: Overview donut payload, grouping, shares, unknown values, script scope (synthetic data only)."""

from test_accounts import SETUP

HELPERS = r'''
import json
import re
from finance_tracker.django_app.models import Asset, HoldingObservation
from finance_tracker.django_app.services import record_price
def make(user, name, amount, unit="USD"):
    return create_savings_account(user, name=name, unit=unit, opening_balance=amount, submission_key=uuid4()).account
HESAP = "?dagilim=hesap"
def dashboard(who=owner, query=""):
    c = Client(HTTP_HOST="127.0.0.1"); c.force_login(who)
    html = c.get("/" + query).content.decode()
    match = re.search(r'<script id="overview-data" type="application/json">(.*?)</script>', html, re.S)
    return html, (json.loads(match[1]) if match else None)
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
html, data = dashboard(query=HESAP)
assert data["unknown"] == 0 and sorted(data["slices"], key=lambda item: item["name"]) == [
    {"name": "Tatil", "minor": 5, "text": "USD 0.05", "share": "%0.0"}, {"name": "Vadesiz", "minor": 125050, "text": "USD 1,250.50", "share": "%100.0"}], data
assert all(type(item["minor"]) is int for item in data["slices"])
assert "OTHER-OWNER-NAME" not in html and "999.00" not in html
assert aria(html).startswith("Hesaba göre dağılım:") and "USD 1,250.50" in aria(html)
# Maximum in-range total: exact total text, small-font class, integers stay exact in the payload.
big = User.objects.create_user("big@example.invalid", password)
make(big, "Bir", "46116860184273879.03"); make(big, "İki", "46116860184273879.04")
html, data = dashboard(big, HESAP)
assert "92,233,720,368,547,758.07" in html and "total-xl" in html
assert [item["minor"] for item in data["slices"]] == [4611686018427387903, 4611686018427387904]
# Two maximum balances overflow signed-64-bit total (BR-011): total unknown, individual slices stay exact.
huge = User.objects.create_user("huge@example.invalid", password)
make(huge, "Bir", "92233720368547758.07"); make(huge, "İki", "92233720368547758.07")
html, data = dashboard(huge, HESAP)
assert "desteklenen sınırı aşıyor" in html and "Bilinmiyor" in html
assert [item["minor"] for item in data["slices"]] == [9223372036854775807] * 2
''')


def test_script_in_an_account_name_cannot_leave_the_json_block(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
make(owner, "</script><img src=x onerror=alert(1)>", "1.00")
html, data = dashboard(query=HESAP)
assert data["slices"][0]["name"] == "</script><img src=x onerror=alert(1)>"
assert "<img src=x" not in html and "</script><img" not in html
assert "\\u003C/script\\u003E" in html and "&lt;/script&gt;&lt;img" in html
''')


def test_unknown_accounts_are_never_slices_but_stay_visible(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
make(owner, "Bilinen", "10.00")
lost = make(owner, "Fiyatsız", "5.00")
BalanceObservation.objects.filter(account=lost).delete()
html, data = dashboard(query=HESAP)
assert [item["name"] for item in data["slices"]] == ["Bilinen"] and data["unknown"] == 1
assert "Fiyatsız" not in aria(html) and "1 hesap için değer bilinmiyor" in aria(html)
table = re.search(r"<tbody>.*?</tbody>", html, re.S)[0]
assert "Fiyatsız" in table and "değer bilinmiyor" in table
assert "Değer bilinmiyor — boyut temsilidir" in html and "Eksik" in html and "sıfır kabul edilmez" in html
# Every account unknown: no slices, the marker is still requested.
solo = User.objects.create_user("solo@example.invalid", password)
BalanceObservation.objects.filter(account=make(solo, "Hiç", "1.00")).delete()
html, data = dashboard(solo, HESAP)
assert data == {"slices": [], "unknown": 1} and "1 hesap için değer bilinmiyor" in aria(html)
centre = re.search(r'<div class="donut-center">(.*?)</div>', html, re.S)[1]
assert "Bilinmiyor" in centre and "0.00" not in centre and "USD" not in centre  # never a known-looking zero
# Nothing recorded: empty state, no chart payload and no chart scripts.
empty = User.objects.create_user("empty@example.invalid", password)
html, data = dashboard(empty)
assert data is None and "Henüz kayıtlı bakiye yok" in html and "chart.umd" not in html and "overview.js" not in html
# All zero: the total is still shown and nothing is marked unknown.
zero = User.objects.create_user("zero@example.invalid", password)
make(zero, "A", "0.00"); make(zero, "B", "0")
html, data = dashboard(zero, HESAP)
centre = re.search(r'<div class="donut-center">(.*?)</div>', html, re.S)[1]
assert "0.00" in centre and "Bilinmiyor" not in centre
assert data["unknown"] == 0 and [i["minor"] for i in data["slices"]] == [0, 0] and "0.00" in html
''')


def test_exact_share_text_and_scripts_only_on_the_overview(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
for name, amount in [("A", "10.00"), ("B", "30.00"), ("C", "60.00")]:
    make(owner, name, amount)
html, data = dashboard(query=HESAP)
assert re.findall(r"%[\d.]+", html.split("<script id=")[0]) == ["%10.0", "%30.0", "%60.0"]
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


def test_table_swatches_cycle_through_six_colours_in_slice_order(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
for number in range(1, 9):
    make(owner, f"Hesap {number}", f"{number}.00")
html, data = dashboard(query=HESAP)
table = re.search(r"<tbody>.*?</tbody>", html, re.S)[0]
assert re.findall(r'swatch sw-(\d)', table) == ["1", "2", "3", "4", "5", "6", "1", "2"]
assert len(data["slices"]) == 8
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
assert view["group"] == "type" and view["total_balance"] == "400.01" and not view["total_complete"]
assert view["chart"] == {"slices": [
    {"name": "TL", "minor": 30000, "text": "TRY 300.00", "share": "%75.0"},
    {"name": "Gram altın", "minor": 10001, "text": "TRY 100.01", "share": "%25.0"}], "unknown": 1}
by_account = recorded_accounts(owner, group="account")
assert [item["name"] for item in by_account["chart"]["slices"]] == [
    card["name"] for card in by_account["accounts"] if card["minor"] is not None]
for result in (view, by_account):
    assert sum(item["minor"] for item in result["chart"]["slices"]) == 40001
    assert result["chart"]["unknown"] == 1
same = lambda result: {key: value for key, value in result.items() if key not in ("chart", "chart_summary", "group", "accounts")}
assert same(view) == same(by_account)
for bad in ("hesap", "", None, [], 1):
    try: recorded_accounts(owner, group=bad)
    except ValueError: pass
    else: raise AssertionError(bad)

html, data = dashboard()
assert data == view["chart"] and "YABANCI" not in html and "123,456" not in html
assert aria(html) == ("Varlık türüne göre dağılım: TL TRY 300.00; Gram altın TRY 100.01; "
                      "1 hesap için değer bilinmiyor (dış kesikli yay, pay değil)")
assert legend(html) == [("sw-1", "TL TRY 300.00 %75.0"), ("sw-2", "Gram altın TRY 100.01 %25.0"),
                        ("sw-unknown", "1 hesapta değeri bilinmeyen kısım var; o kısım dağılıma dahil değil")]
colours = {card["name"]: card["swatch"] for card in view["accounts"]}
assert colours == {"Altın Hesabı": 2, "Birinci": 1, "İkinci": 1, "Kayıp": None}
assert account_swatches(html) == [f"sw-{colours[card['name']] or 'unknown'}" for card in view["accounts"]]
html, data = dashboard(query=HESAP)
assert data == by_account["chart"] and aria(html).startswith("Hesaba göre dağılım: ")
assert [text for _, text in legend(html)][:-1] == [f"{i['name']} {i['text']} {i['share']}" for i in data["slices"]]
assert account_swatches(html)[:len(legend(html))].count("sw-unknown") == 1
''')


def test_segmented_control_follows_the_address_and_nothing_is_stored(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
make(owner, "Tatil", "5.00")
def control(html):
    return re.findall(r'<a href="([^"]*)"( aria-current="true")?>([^<]*)</a>', re.search(r'<div class="segmented".*?</div>', html, re.S)[0])
def expected(active):
    return [("/", ' aria-current="true"' if active == "type" else "", "Varlık türü"),
            ("/?dagilim=hesap", ' aria-current="true"' if active == "account" else "", "Hesap")]
assert control(dashboard(query=HESAP)[0]) == expected("account")
for query in ("", "?dagilim=", "?dagilim=tur", "?dagilim=HESAP", "?dagilim=account", "?dagilim=%3Cscript%3E", "?dagilim=hesap&dagilim=x"):
    html, data = dashboard(query=query)
    assert control(html) == expected("type") and [item["name"] for item in data["slices"]] == ["USD"], query
    assert "%3Cscript" not in html and "&lt;script&gt;" not in html
''')


def test_no_invented_shares_for_zero_or_unknown_portfolios(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
def no_shares(html):
    return not re.search(r"\d\s*%|%\s*\d|Pay\b", html)
zero = User.objects.create_user("zero@example.invalid", password)
make(zero, "A", "0.00"); make(zero, "B", "0"); make(zero, "C", "0", "gold")
for query, names in (("", ["USD", "Gram altın"]), (HESAP, ["A", "B", "C"])):
    html, data = dashboard(zero, query)
    assert [(i["name"], i["minor"], i["share"]) for i in data["slices"]] == [(name, 0, None) for name in names]
    assert [text for _, text in legend(html)] == [f"{name} USD 0.00" for name in names]
    assert no_shares(html) and html.count("Bilinen değerlerin hepsi sıfır olduğu için pay gösterilmiyor.") == 1
unknown = User.objects.create_user("unknown@example.invalid", password)
make(unknown, "Fiyatsız", "3", "gold")
for query, start in (("", "Varlık türüne"), (HESAP, "Hesaba")):
    html, data = dashboard(unknown, query)
    assert data == {"slices": [], "unknown": 1}
    assert aria(html).startswith(start + " göre dağılım: Bilinen bakiye yok; 1 hesap için değer bilinmiyor")
    assert legend(html) == [("sw-unknown", "1 hesapta değeri bilinmeyen kısım var; o kısım dağılıma dahil değil")]
    assert no_shares(html) and html.count("Bilinen değer olmadığı için pay gösterilmiyor.") == 1
    assert "girilince dağılım burada görünür" in html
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
assert {card["name"]: card["swatch"] for card in view["accounts"]} == {"Bir": 1, "İki": 1, "Üç": 2}
html, data = dashboard(huge)
assert aria(html) == "Varlık türüne göre dağılım: Toplam desteklenen sınırı aşıyor"
assert legend(html) == [] and "92,233,720,368,547,758.08" not in html
centre = re.search(r'<div class="donut-center">(.*?)</div>', html, re.S)[1]
assert "Bilinmiyor" in centre and "sw-unknown" not in html
# The types fit one by one but not together: exact amounts stay, shares do not.
split = User.objects.create_user("split@example.invalid", password)
make(split, "Bir", top); make(split, "İki", "1", "gold"); price(split, "gold", "1")
for who, query, names in ((split, "", ["USD", "Gram altın"]), (split, HESAP, ["Bir", "İki"]), (huge, HESAP, ["Bir", "Üç", "İki"])):
    html, data = dashboard(who, query)
    assert sorted(i["name"] for i in data["slices"]) == sorted(names) and {i["share"] for i in data["slices"]} == {None}
    assert len(legend(html)) == len(names) and not re.search(r"%\d", html)
for query in ("", HESAP):
    html, _ = dashboard(huge, query)
    assert "Toplam tutar desteklenen sınırı aşıyor" in html
    assert html.count("Toplam desteklenen sınırı aştığı için pay gösterilmiyor.") == 1
    assert "olmadığı için pay" not in html and "sıfır olduğu için" not in html
''')


def test_warnings_are_the_same_in_both_groupings(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
old = datetime.now(timezone.utc) - timedelta(days=20)
make(owner, "Nakit", "10.00"); make(owner, "Altın", "2", "gold"); make(owner, "Euro", "3", "EUR"); make(owner, "TL", "92233720368547758.07", "TRY")
gold = Asset.objects.get(owner=owner, kind="gold")
record_price(owner, asset_id=gold.pk, expected_latest_id=0, unit_price="5", effective_date=old.date(), submission_key=uuid4())
price(owner, "TRY", "2")
BalanceObservation.objects.filter(account=make(owner, "Eksik", "1.00")).delete()
notes = [re.findall(r'<p[^>]*role="status"[^>]*>.*?</p>|<p class="unknown-note">.*?</p>|<h2 id="balance-heading">.*?</h2>', dashboard(query=q)[0], re.S) for q in ("", HESAP)]
assert notes[0] == notes[1]
text = " ".join(notes[0])
for part in ("Eski fiyat", "Fiyatı girilmemiş varlıklar: 3 EUR", "sınırı aştığı için bilinmiyor", "Bazı nakit bilgileri eksik", "Değer bilinmiyor — boyut", "Bilinen kayıtlı ara toplam · Eksik"):
    assert part in text, part
''')
