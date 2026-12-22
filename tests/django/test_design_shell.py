"""TASK-039: Tabler shell, offline assets and User/Admin shell separation (synthetic identities only)."""

from pathlib import Path
import re

from test_admin import ADMIN_SETUP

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
    (as_member, p) for p in ("/", "/baslangic/", "/accounts/", "/accounts/create/", "/bildirimler/", "/fiyatlar/")] + [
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
USER_LINKS = ["/", "/accounts/", "/hedefler/", "/fiyatlar/", "/gecmis/", "/accounts/create/", "/bildirimler/"]
for path in USER_LINKS:
    html = as_member.get(path).content.decode()
    assert one_nav(html) == USER_LINKS, path
    names = re.findall(r"<span>([^<]*)</span>", re.search(r"<nav.*?</nav>", html, re.S)[0])
    assert names == ["Ana ekran", "Hesaplar", "Hedefler", "Fiyatlar", "Geçmiş", "Hesap ekle", "Bildirimler"], path
    assert re.findall(r'<a href="([^"]*)" aria-current="page"', html) == [path], path
    assert '<nav class="app-nav" aria-label="Ana gezinme">' in html and "user-shell" in html
    assert "/yonetim/" not in html, path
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
