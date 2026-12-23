"""TASK-039: Tabler shell, offline assets and User/Admin shell separation (synthetic identities only)."""

from pathlib import Path
import re

from test_admin import ADMIN_SETUP
from test_fetched_prices import FETCH_SETUP
from test_goals import WEB

STATIC = Path(__file__).resolve().parents[2] / "src/finance_tracker/django_app/static"


def test_shipped_css_has_no_remote_or_imported_resources():
    sheets = sorted(STATIC.rglob("*.css"))
    assert {p.name for p in sheets} >= {"style.css", "tabler.min.css"}
    for sheet in sheets:
        css = sheet.read_text(encoding="utf-8")
        assert "@import" not in css, sheet
        for target in re.findall(r"url\(\s*([^)]*)\)", css):
            assert target.strip("'\" ").startswith("data:"), (sheet, target)


def test_every_page_loads_only_same_origin_assets(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
import re
anonymous_client = Client(HTTP_HOST="127.0.0.1")
pages = [(anonymous_client, p) for p in ("/login/", "/password_reset/", "/missing/")] + [
    (as_member, p) for p in ("/", "/baslangic/", "/accounts/", "/accounts/create/", "/bildirimler/", "/fiyatlar/", "/profil/", "/raporlar/")] + [
    (as_admin, reverse(n)) for n in ("admin_members", "admin_invitations", "admin_health", "admin_keys")]
seen = 0
for client, path in pages:
    response = client.get(path)
    assert response.status_code in (200, 404), (path, response.status_code)
    html = response.content.decode()
    assert "tabler.min.css" in html
    references = re.findall(r'(?:src|href|action)="([^"]*)"', html)
    assert references, path
    for ref in references:
        assert ref.startswith("/") and not ref.startswith("//") or ref.startswith("#"), (path, ref)
        seen += 1
assert seen > 40
''')


def test_user_and_admin_shells_stay_separate(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
import re
def nav_links(html):
    return re.findall(r'<a href="([^"]*)"', "".join(re.findall(r"<nav.*?</nav>", html, re.S)))
def one_nav(html):
    assert html.count("<nav") == 1 and html.count('aria-current="page"') == 1, html.count("<nav")
    return nav_links(html)
USER_LINKS = ["/", "/accounts/", "/hedefler/", "/fiyatlar/", "/gecmis/", "/raporlar/", "/accounts/create/", "/bildirimler/"]
for path in USER_LINKS:
    html = as_member.get(path).content.decode()
    assert one_nav(html) == USER_LINKS, path
    names = re.findall(r"<span>([^<]*)</span>", re.search(r"<nav.*?</nav>", html, re.S)[0])
    assert names == ["Ana ekran", "Hesaplar", "Hedefler", "Fiyatlar", "Geçmiş", "Raporlar", "Hesap ekle", "Bildirimler"], path
    assert re.findall(r'<a href="([^"]*)" aria-current="page"', html) == [path], path
    assert '<nav class="app-nav" aria-label="Ana gezinme">' in html and "user-shell" in html
    assert "/yonetim/" not in html, path
    # The skip link lands behind the brand, theme and sign-out controls; on the main screen those are inside main.
    target = re.search(r'<a class="skip-link" href="#([^"]*)"', html)[1]
    assert target == ("hub-content" if path == "/" else "content"), (path, target)
    assert len(re.findall(rf'id="{target}" tabindex="-1"', html)) == 1, path
    assert html.index('action="/logout/"') < html.index(f'id="{target}"') < html.index("<h2" if path == "/" else "<h1"), path
for name in ("admin_members", "admin_invitations", "admin_health", "admin_keys"):
    html = as_admin.get(reverse(name)).content.decode()
    links = one_nav(html)
    assert links == ["/yonetim/", "/yonetim/davetler/", "/yonetim/saglik/", "/yonetim/anahtarlar/"], links
    assert '<nav class="app-nav" aria-label="Yönetim gezinmesi">' in html and "user-shell" not in html
    for financial in ('href="/"', 'href="/accounts/"', 'href="/accounts/create/"', 'href="/bildirimler/"', 'href="/fiyatlar/"'):
        assert financial not in html, (name, financial)
# No navigation without a verified Admin or a regular signed-in User.
unverified = Client(HTTP_HOST="127.0.0.1")
unverified.force_login(admin)
for client, path in [(anonymous, "/login/"), (anonymous, "/password_reset/"), (anonymous, "/missing/"),
                     (unverified, "/"), (unverified, reverse("admin_members"))]:
    response = client.get(path, follow=True)
    html = response.content.decode()
    assert "<nav" not in html and 'aria-current' not in html, (path, response.redirect_chain)
    assert "user-shell" not in html, path
    assert "/yonetim/" not in html, path
''')


def test_500_template_renders_with_an_empty_context(run_django, migrated_prototype):
    run_django(r'''
import django
django.setup()
from django.template.loader import render_to_string
html = render_to_string("500.html")
assert "Bir sorun oluştu" in html and "<nav" not in html and "logout" not in html
assert '<html lang="tr" data-bs-theme="dark">' in html
''')


BAND = r'''
from html import unescape
def band(html):
    # The section of the band, its figures in order, and its links and form targets.
    section, inside = re.search(
        r'<header class="page-band sec-([a-z]+)" data-bs-theme="dark">(.*?)</header>', html, re.S).groups()
    text = lambda part: " ".join(unescape(re.sub(r"<[^>]+>", " ", part)).split())
    figures = [(text(name), text(value)) for name, value in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", inside, re.S)]
    return section, figures, re.findall(r'(?:href|action)="([^"]*)"', inside), text(inside)
'''


def test_every_inner_page_opens_with_the_band_of_its_section(run_django, migrated_prototype):
    run_django(WEB + BAND + r'''
from django.urls import reverse
def check(path, section, title):
    html = page(path)
    assert band(html)[0] == section, path
    heading, = re.findall(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    assert unescape(heading.strip()) == title and heading in html.split("<main", 1)[1].split("</header>", 1)[0], path
    assert html.count("<nav") == 1 and html.count('aria-current="page"') <= 1 and " style=" not in html, path
check("/baslangic/", "accounts", "Başlangıç kurulumu")  # leads elsewhere once an account exists
main, euro = account(name="<b>Ana</b>"), account(name="Euro", unit="EUR", amount="10")
stored = account(name="Depo"); archive(stored)
item, done = goal(name="<i>Ev</i>").goal, goal(name="Eski").goal
close_goal(owner, goal_id=done.pk, expected_version=1)
due = TODAY + timedelta(days=1)
flow_row = create_recurring_flow(owner, account_id=main.pk, name="Maaş", direction="add", amount="5.00",
    weekday=due.isoweekday(), month_day=None, start_date=due, submission_key=uuid4()).flow
from django.utils.formats import date_format
from finance_tracker.finance_rules import previous_month
from finance_tracker.django_app.reports import generate_report
report = generate_report(owner, period_start=previous_month(TODAY)[0], expected_latest_id=0).report
report_title = f"{date_format(report.period_start, 'F Y')} raporu"
for path, section, title in (
        ("/accounts/", "accounts", "Hesaplar"), ("/accounts/create/", "accounts", "Hesap oluştur"),
        (f"/accounts/{main.pk}/", "accounts", "<b>Ana</b>"), (f"/accounts/{stored.pk}/", "accounts", "Depo"),
        (reverse("create_recurring_flow", args=[main.pk]), "accounts", "Tekrarlayan akış ekle"),
        (reverse("edit_recurring_flow", args=[main.pk, flow_row.pk]), "accounts", "Tekrarlayan akışı düzenle"),
        ("/hedefler/", "goals", "Hedefler"), (reverse("create_goal"), "goals", "Hedef oluştur"),
        (f"/hedefler/{item.pk}/", "goals", "<i>Ev</i>"), (f"/hedefler/{done.pk}/", "goals", "Eski"),
        ("/fiyatlar/", "prices", "Fiyatlar"), ("/gecmis/", "history", "Geçmiş"),
        ("/raporlar/", "reports", "Raporlar"), (f"/raporlar/{report.pk}/", "reports", report_title),
        ("/bildirimler/", "notifications", "Bildirimler"), ("/profil/", "profile", "Profil")):
    check(path, section, title)
assert band(page(f"/accounts/{main.pk}/"))[1] == [("Bakiye", "USD 1,000.00")]
section, figures, links, text = band(page(f"/accounts/{euro.pk}/"))
assert figures == [("Bakiye", "10 EUR")] and "Değer bilinmiyor (fiyat girilmedi)." in text and "/accounts/" in links
assert band(page(f"/hedefler/{item.pk}/"))[1] == [("Hedef", "USD 500.00"), ("Son tarih", "2027-06-01")]
''')


def test_goals_band_counts_active_and_reached_goals(run_django, migrated_prototype):
    run_django(WEB + BAND + r'''
def figures():
    return dict(band(page("/hedefler/"))[1])
assert figures() == {"Etkin": "0", "Ulaşılan": "0"}
cash, euro, more = account(), account(name="Euro", unit="EUR", amount="10"), account(name="Diğer")
lira, gold = account(name="Lira", unit="TRY", amount="10"), account(name="Altın", unit="gold", amount="1")
# Hesaplar marks each card with the fixed colour of its type, also without a price.
assert dict(reversed(pair) for pair in re.findall(r'asset-mark sw-(\w+)".*?<h3>([^<]*)</h3>', page("/accounts/"), re.S)) == {"Euro": "eur", cash.name: "usd", "Diğer": "usd", "Lira": "try", "Altın": "gold"}
reached, unknown, plan = goal(target="1000.00").goal, goal(name="Bilinmez", target="0.01").goal, goal(name="Yol", target="1000.01").goal
late = goal(name="Geç", target="1000.01", target_date=date(2026, 12, 19)).goal; goal(name="Bağsız")
link(reached, cash); link(unknown, euro); link(plan, more); link(late, account(name="Az"))
assert progress(late)["status"] == "overdue"
assert figures() == {"Etkin": "5", "Ulaşılan": "1"}  # neither an unknown value nor a past deadline has reached anything
close_goal(owner, goal_id=reached.pk, expected_version=2)
assert figures() == {"Etkin": "4", "Ulaşılan": "0"}
''')


def test_the_band_offers_an_action_only_when_it_can_be_used(run_django, migrated_prototype):
    run_django(FETCH_SETUP + BAND + r'''
c = signed_in(owner)
def of(path):
    return band(c.get(path).content.decode())
with provider(EUR={TODAY: "45"}), now_is(clock):
    assert "/hedefler/ekle/" not in of("/hedefler/")[2] and "/accounts/create/" in of("/accounts/")[2]
    assert of("/accounts/")[1] == [("Etkin", "0")]
    assert "/fiyatlar/guncelle/" not in c.get("/fiyatlar/").content.decode()
    stored_one = make_account(owner, "Lira", "TRY", "9"); make_account(owner, "Lira 2", "TRY", "100")
    assert "/hedefler/ekle/" in of("/hedefler/")[2]
    assert "/fiyatlar/guncelle/" not in c.get("/fiyatlar/").content.decode()  # nothing needs a price
    make_account(owner, "Euro", "EUR", "1")
    assert "/fiyatlar/guncelle/" in of("/fiyatlar/")[2]
    with override_settings(PRICE_PROVIDER=""):
        assert "/fiyatlar/guncelle/" not in c.get("/fiyatlar/").content.decode()
    set_account_archived(owner, account_id=stored_one.pk, expected_version=stored_one.version, archived=True, clock=clock)
    assert of("/accounts/")[1] == [("Etkin", "2"), ("Arşiv", "1")]

from finance_tracker.django_app.services import create_recurring_flow
def notes():
    section, figures, links, text = of("/bildirimler/")
    return figures, "/bildirimler/okundu/" in links
assert notes() == ([("Okunmamış", "0")], False)
now = datetime.now(timezone.utc); due = (now - timedelta(days=1)).date()
earlier = lambda: now - timedelta(days=5)
paid = make_account(owner, "Maaş hesabı", "TRY", "1", when=earlier)
create_recurring_flow(owner, account_id=paid.pk, name="Maaş", direction="add", amount="5.00", weekday=due.isoweekday(),
                      month_day=None, start_date=due, submission_key=uuid4(), clock=earlier)
with provider():
    assert notes() == ([("Okunmamış", "1")], True)
    page = c.get("/bildirimler/").content.decode()
    c.post("/bildirimler/okundu/", {"up_to_id": re.search(r'name="up_to_id" value="(\d+)"', page)[1]})
    assert notes() == ([("Okunmamış", "0")], False)
''')
