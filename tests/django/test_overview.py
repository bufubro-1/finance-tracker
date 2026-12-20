"""TASK-040: Overview donut payload, unknown values, no shares, script scope (synthetic data only)."""

from test_accounts import SETUP

HELPERS = r'''
import json
import re
def make(user, name, amount):
    return create_savings_account(user, name=name, currency="USD", opening_balance=amount, submission_key=uuid4()).account
def dashboard(who=owner):
    c = Client(HTTP_HOST="127.0.0.1"); c.force_login(who)
    html = c.get("/").content.decode()
    match = re.search(r'<script id="overview-data" type="application/json">(.*?)</script>', html, re.S)
    return html, (json.loads(match[1]) if match else None)
def aria(html):
    return re.search(r'<canvas id="overview-chart" role="img" aria-label="([^"]*)"', html)[1]
'''


def test_payload_has_only_the_owners_known_accounts_as_exact_integers(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
other = User.objects.create_user("other@example.invalid", password)
make(other, "OTHER-OWNER-NAME", "999.00")
make(owner, "Vadesiz", "1250.50"); make(owner, "Tatil", "0.05")
html, data = dashboard()
assert data["unknown"] == 0 and sorted(data["slices"], key=lambda item: item["name"]) == [
    {"name": "Tatil", "minor": 5, "text": "USD 0.05"}, {"name": "Vadesiz", "minor": 125050, "text": "USD 1,250.50"}], data
assert all(type(item["minor"]) is int for item in data["slices"])
assert "OTHER-OWNER-NAME" not in html and "999.00" not in html
assert aria(html).startswith("Hesaba göre dağılım:") and "USD 1,250.50" in aria(html)
# Two maximum balances: exact total text, small-font class, integers stay exact in the payload.
big = User.objects.create_user("big@example.invalid", password)
make(big, "Bir", "92233720368547758.07"); make(big, "İki", "92233720368547758.07")
html, data = dashboard(big)
assert "184,467,440,737,095,516.14" in html and "total-xl" in html
assert [item["minor"] for item in data["slices"]] == [9223372036854775807] * 2
''')


def test_script_in_an_account_name_cannot_leave_the_json_block(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
make(owner, "</script><img src=x onerror=alert(1)>", "1.00")
html, data = dashboard()
assert data["slices"][0]["name"] == "</script><img src=x onerror=alert(1)>"
assert "<img src=x" not in html and "</script><img" not in html
assert "\\u003C/script\\u003E" in html and "&lt;/script&gt;&lt;img" in html
''')


def test_unknown_accounts_are_never_slices_but_stay_visible(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
make(owner, "Bilinen", "10.00")
lost = make(owner, "Fiyatsız", "5.00")
BalanceObservation.objects.filter(account=lost).delete()
html, data = dashboard()
assert [item["name"] for item in data["slices"]] == ["Bilinen"] and data["unknown"] == 1
assert "Fiyatsız" not in aria(html) and "1 hesap için değer bilinmiyor" in aria(html)
table = re.search(r"<tbody>.*?</tbody>", html, re.S)[0]
assert "Fiyatsız" in table and "değer bilinmiyor" in table
assert "Değer bilinmiyor — boyut temsilidir" in html and "Eksik" in html and "sıfır kabul edilmez" in html
# Every account unknown: no slices, the marker is still requested.
solo = User.objects.create_user("solo@example.invalid", password)
BalanceObservation.objects.filter(account=make(solo, "Hiç", "1.00")).delete()
html, data = dashboard(solo)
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
html, data = dashboard(zero)
centre = re.search(r'<div class="donut-center">(.*?)</div>', html, re.S)[1]
assert "0.00" in centre and "Bilinmiyor" not in centre
assert data["unknown"] == 0 and [i["minor"] for i in data["slices"]] == [0, 0] and "0.00" in html
''')


def test_no_share_text_and_scripts_only_on_the_overview(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
for name, amount in [("A", "10.00"), ("B", "30.00"), ("C", "60.00")]:
    make(owner, name, amount)
html, data = dashboard()
assert not re.search(r"\d\s*%|%\s*\d|Pay\b", html), re.findall(r".{20}%.{20}", html)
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
html, data = dashboard()
table = re.search(r"<tbody>.*?</tbody>", html, re.S)[0]
assert re.findall(r'swatch sw-(\d)', table) == ["1", "2", "3", "4", "5", "6", "1", "2"]
assert len(data["slices"]) == 8
''')


def test_overview_lists_unpriced_holdings_from_active_accounts_only(run_django, migrated_prototype):
    run_django(SETUP + HELPERS + r'''
from finance_tracker.django_app.services import record_account_update, set_account_archived
today = datetime.now(timezone.utc).date()
a = make(owner, "Bir", "70.00")
b = make(owner, "İki", "50.00")
c_acc = make(owner, "Arşivlik", "30.00")
record_account_update(owner, account_id=a.pk, expected_version=1, effective_date=today, submission_key=uuid4(),
                      holdings=[({"kind": "currency", "currency": "TRY"}, "100"), ({"kind": "gold", "unit": "gram"}, "1.25")])
record_account_update(owner, account_id=b.pk, expected_version=1, effective_date=today, submission_key=uuid4(),
                      holdings=[({"kind": "gold", "unit": "gram"}, "0.75")])
record_account_update(owner, account_id=c_acc.pk, expected_version=1, effective_date=today, submission_key=uuid4(),
                      holdings=[({"kind": "gold", "unit": "gram"}, "9")])
set_account_archived(owner, account_id=c_acc.pk, expected_version=2, archived=True)
html, data = dashboard()
assert "120.00" in html
assert "Fiyatı girilmemiş varlıklar: 100 TRY, 2 gr altın — fiyat girilince toplama eklenecek." in html
assert "Arşivlik" not in html and "30.00" not in html and "9 gr altın" not in html
''')
