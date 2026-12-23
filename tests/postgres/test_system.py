"""TASK-019: PostgreSQL system checks that no other test makes (TC-040/043/054/055/057/058/059/060/061/068)."""

from test_postgres import PRELUDE, RACE
from test_recovery import RECOVERY

DUMP = r'''
def dump():
    """Every public table with its sorted row texts, read through the test's own connection; sessions change on every request."""
    with connection.cursor() as c:
        c.execute("select tablename from pg_tables where schemaname='public' and tablename <> 'django_session'")
        names, rows = [r[0] for r in c.fetchall()], {}
        for name in names:
            c.execute(f'select (x.*)::text from public."{name}" x')
            rows[name] = sorted(r[0] for r in c.fetchall())
    return rows
'''


def test_money_flow_undo_and_classified_update_are_all_or_nothing(migrated, run_pg):
    run_pg(migrated, PRELUDE + DUMP + r'''
from finance_tracker.django_app.models import Asset, HoldingObservation, RecurringOccurrence, SavingsMovement
from finance_tracker.django_app.services import (HoldingChange, MovementChange, create_recurring_flow, record_money_flow,
    resolve_due_occurrences, undo_money_flow)
def all_or_nothing(call, *points):
    """Fail at each point, always after a first write; then the same key works once and replays."""
    before = dump()
    for model, method in points:
        partial = []
        def fail(*args, **kwargs):
            partial.append(dump() != before)
            raise RuntimeError("injected")
        target = model if method == "save" else model.objects
        with patch.object(target, method, fail):
            rejects(call, RuntimeError, "injected")
        assert partial == [True], (model, method, partial)
        assert dump() == before, (model, method)
    assert call().created and dump() != before and not call().created
def version(acc): return Account.objects.get(pk=acc.pk).version
def movement(acc): return SavingsMovement.objects.filter(account=acc).latest("pk")

a = user("a")
cash, other, gold = account(a, "X"), account(a, "Y"), account(a, "G", unit="gold")
asset = Asset.objects.get(owner=a, kind="gold")
for acc, observation in ((cash, BalanceObservation), (gold, HoldingObservation)):
    key, undo_key, seen = uuid4(), uuid4(), version(acc)
    all_or_nothing(lambda: record_money_flow(a, account_id=acc.pk, expected_version=seen, direction="add", amount="5.00",
                                             submission_key=key, clock=clock),
                   (observation, "create"), (SavingsMovement, "create"), (Account, "save"))
    added = movement(acc).pk
    all_or_nothing(lambda: undo_money_flow(a, movement_id=added, expected_version=seen + 1, submission_key=undo_key, clock=clock),
                   (UpdateBatch, "create"), (observation, "create"), (Account, "save"))
    assert version(acc) == seen + 2

# A flow the schedule posted: its undo also changes the occurrence.
create_recurring_flow(a, account_id=other.pk, name="F", direction="add", amount="1.00", weekday=5, month_day=None,
                      start_date=TODAY, submission_key=uuid4(), clock=clock)
friday = lambda: datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
(posted,) = resolve_due_occurrences(a, clock=friday)
key, seen, added = uuid4(), version(other), movement(other).pk
all_or_nothing(lambda: undo_money_flow(a, movement_id=added, expected_version=seen, submission_key=key, clock=friday),
               (BalanceObservation, "create"), (RecurringOccurrence, "save"), (Account, "save"))
assert RecurringOccurrence.objects.get().status == "undone"

# Classified updates: a withdrawal, then its correction as a transfer to the other account, which withdraws the first movement.
day, key = date(2026, 12, 9), uuid4()
def classified(kind, counter, reason):
    return [BalanceChange(cash.pk, seen, "4.00", day, reason, movement=MovementChange(kind, "6.00", counter))]
seen = version(cash)
all_or_nothing(lambda: record_balance_update(a, changes=classified("withdrawal", None, ""), submission_key=key, clock=clock),
               (BalanceObservation, "create"), (SavingsMovement, "create"), (Account, "save"))
first, key, seen = movement(cash), uuid4(), version(cash)
all_or_nothing(lambda: record_balance_update(a, changes=classified("internal_out", other.pk, "fix"), submission_key=key, clock=clock),
               (BalanceObservation, "create"), (SavingsMovement, "create"), (Account, "save"))
first.refresh_from_db()
assert first.withdrawn_at == NOW and movement(cash).counter_account_id == other.pk
key, seen = uuid4(), version(gold)
all_or_nothing(lambda: record_balance_update(a, changes=[BalanceChange(
    gold.pk, seen, None, day, holdings=(HoldingChange(asset.pk, "12"),), movement=MovementChange("contribution", "2"))],
    submission_key=key, clock=clock), (HoldingObservation, "create"), (SavingsMovement, "create"), (Account, "save"))
''')


ACCESS_RACE = RACE + r'''
from django.contrib.auth.tokens import default_token_generator
from django.test import Client
from django.test.utils import setup_test_environment
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
setup_test_environment()
from finance_tracker.django_app.identity import services as identity
from finance_tracker.django_app.identity.models import AuthThrottle, Invitation
passwords = [secrets.token_urlsafe(24) for _ in range(2)]
def client(): return Client(HTTP_HOST="127.0.0.1")
def signs_in(email, password): return client().login(username=email, password=password)
'''


def test_one_invitation_makes_one_user_under_two_parallel_acceptances(migrated, run_pg):
    run_pg(migrated, ACCESS_RACE + r'''
for number in range(3):
    email = f"new{number}@example.invalid"
    token = identity.issue_invitation(email)
    path = f"/invite/{token}/"
    out = race([lambda p=p: client().post(path, {"email": email, "new_password1": p, "new_password2": p}) for p in passwords])
    assert sorted(getattr(r, "status_code", r) for r in out) == [200, 302], out
    winner = [r.status_code for r in out].index(302)
    assert identity.INVALID_INVITATION in out[1 - winner].content.decode()
    member = User.objects.get(email=email)
    assert Invitation.objects.get(email=email).accepted_user == member
    assert [signs_in(email, p) for p in passwords] == [n == winner for n in range(2)]
assert User.objects.count() == 3
''')


RESET = ACCESS_RACE + r'''
from finance_tracker.django_app.views import VerifiedPasswordResetConfirmView
real_form_valid = VerifiedPasswordResetConfirmView.form_valid
def reset_page(member):
    """A browser that has opened the emailed link and sees the form."""
    c = client()
    uid = urlsafe_base64_encode(force_bytes(member.pk))
    response = c.get(f"/reset/{uid}/{default_token_generator.make_token(member)}/")
    assert response.status_code == 302 and response.url.endswith("/set-password/")
    return lambda password: c.post(response.url, {"new_password1": password, "new_password2": password})
def after_the_link_check(action):
    """Run action when a request has found its link valid and is about to save the password."""
    def form_valid(self, form):
        action()
        return real_form_valid(self, form)
    return patch.object(VerifiedPasswordResetConfirmView, "form_valid", form_valid)
def member(name): return User.objects.create_user(name + "@example.invalid", secrets.token_urlsafe(24), email_verified=True)
'''


def test_one_reset_link_changes_the_password_once_under_two_parallel_uses(migrated, run_pg):
    run_pg(migrated, RESET + r'''
who = member("reset")
pages = [reset_page(who), reset_page(who)]
both = threading.Barrier(2)
with after_the_link_check(lambda: both.wait(15)):
    out = race([lambda n=n: pages[n](passwords[n]) for n in range(2)])
assert sorted(getattr(r, "status_code", r) for r in out) == [200, 302], out
winner = [r.status_code for r in out].index(302)
assert not out[1 - winner].context["validlink"] and out[1 - winner].context["form"] is None
assert [signs_in(who.email, p) for p in passwords] == [n == winner for n in range(2)]
''')


def test_a_password_reset_does_not_undo_a_suspension(migrated, run_pg):
    run_pg(migrated, RESET + r'''
who = member("suspended")
old_hash, submit = who.password, reset_page(who)
with after_the_link_check(lambda: identity.suspend_user(who.email)):
    response = submit(passwords[0])
who.refresh_from_db()
assert not who.is_active, "the reset wrote the old membership state back"
assert response.status_code == 200 and not response.context["validlink"] and who.password == old_hash
''')


def test_parallel_failed_logins_never_pass_the_limit(migrated, run_pg):
    run_pg(migrated, ACCESS_RACE + r'''
who = User.objects.create_user("login@example.invalid", passwords[0], email_verified=True)
limit, attempts = identity.THROTTLE_LIMITS["login-email"], 12
from django.contrib.auth.backends import ModelBackend
real, checked = ModelBackend.authenticate, []
def authenticate(self, request, **kwargs):
    checked.append(1)
    return real(self, request, **kwargs)
with patch.object(ModelBackend, "authenticate", authenticate):
    out = race([lambda n=n: client().post("/login/", {"username": who.email, "password": f"wrong-{n}"}) for n in range(attempts)])
assert [getattr(r, "status_code", r) for r in out] == [200] * attempts, out
assert len(checked) == limit
assert sorted(AuthThrottle.objects.values_list("count", flat=True)) == [attempts, attempts]  # address and email
assert client().post("/login/", {"username": who.email, "password": passwords[0]}).status_code == 200  # refused: no redirect
''')


WEB = RECOVERY + DUMP + r'''
import re, zipfile
from django.test import Client, override_settings
from django.test.utils import setup_test_environment
from django.urls import get_resolver, reverse
from finance_tracker.django_app import services
setup_test_environment()
def freeze(when):
    """One clock for everything: views and services name utc_now in many places, also as a default argument."""
    services.TEST_NOW = when
    services.utc_now.__code__ = (lambda: TEST_NOW).__code__
def signed_in(who):
    c = Client(HTTP_HOST="127.0.0.1")
    c.force_login(who)
    return c
def text(response):
    """The page without the parts that are random on every request."""
    return re.sub(r'name="csrfmiddlewaretoken" value="[^"]+"|[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}', "*", response.content.decode())
'''


def test_every_route_with_an_id_treats_a_foreign_record_like_a_missing_one(migrated, run_pg):
    run_pg(migrated, WEB + r'''
from finance_tracker.django_app.models import Goal, RecurringFlow
mine, theirs = seed()
freeze(T1)
admin = User.objects.get(is_staff=True)
key = AdminCredential.objects.get()
as_me, as_them, as_admin, nobody = signed_in(mine), signed_in(theirs), signed_in(admin), Client(HTTP_HOST="127.0.0.1")
session = as_admin.session
session.update({"mfa_credential": key.pk, "mfa_at": T1.timestamp()})
session.save()
assert as_admin.get("/yonetim/").status_code == 200
invitation = Invitation.objects.create(email="open@example.invalid", token_hash="0" * 64, created_at=T1, expires_at=T1 + timedelta(days=1))
MISSING = 999999
def ids(who):
    cash = Account.objects.get(owner=who, unit="USD")
    # The movement of the posted recurring flow is the newest one of each owner.
    return {"cash": cash, "gold": Asset.objects.get(owner=who, kind="gold"), "goal": Goal.objects.get(owner=who),
            "flow": RecurringFlow.objects.filter(owner=who).earliest("pk"), "note": Notification.objects.get(owner=who),
            "report": MonthlyReport.objects.get(owner=who), "movement": SavingsMovement.objects.filter(owner=who, withdrawn_at=None).latest("pk"),
            "price": PriceObservation.objects.filter(owner=who).latest("pk")}
def new(): return str(uuid4())
FLOW = {"name": "Yeni", "direction": "add", "amount": "3.00", "schedule": "m5", "start_date": "2027-01-05"}
# Route -> (its ids, a POST its owner may make; None for a page that only shows). The last case archives the account.
OWNED = {
    "account_detail": (lambda r: {"pk": r["cash"].pk}, lambda r: {
        "direction": "add", "amount": "1.00", "expected_version": r["cash"].version, "submission_key": new()}),
    "undo_money_flow": (lambda r: {"pk": r["cash"].pk}, lambda r: {
        "movement_id": r["movement"].pk, "expected_version": r["cash"].version, "submission_key": new()}),
    "rename_account": (lambda r: {"pk": r["cash"].pk}, lambda r: {"name": "Yeni ad", "expected_version": r["cash"].version}),
    "create_recurring_flow": (lambda r: {"pk": r["cash"].pk}, lambda r: FLOW | {"submission_key": new()}),
    "edit_recurring_flow": (lambda r: {"pk": r["cash"].pk, "flow_pk": r["flow"].pk}, lambda r: FLOW | {"expected_version": r["flow"].version}),
    "stop_recurring_flow": (lambda r: {"pk": r["cash"].pk, "flow_pk": r["flow"].pk}, lambda r: {"expected_version": r["flow"].version}),
    "mark_notification_read": (lambda r: {"pk": r["note"].pk}, lambda r: {}),
    "record_price": (lambda r: {"asset_pk": r["gold"].pk}, lambda r: {
        "unit_price": "151.00", "effective_date": "2026-12-21", "expected_latest_id": r["price"].pk, "submission_key": new()}),
    "report_detail": (lambda r: {"pk": r["report"].pk}, None),
    "goal_detail": (lambda r: {"pk": r["goal"].pk}, lambda r: {
        "name": "Yeni hedef", "target": "600.00", "target_date": "2027-07-01", "expected_version": r["goal"].version}),
    "set_goal_accounts": (lambda r: {"pk": r["goal"].pk}, lambda r: {"accounts": [], "expected_version": r["goal"].version}),
    "close_goal": (lambda r: {"pk": r["goal"].pk}, lambda r: {"expected_version": r["goal"].version}),
    "archive_account": (lambda r: {"pk": r["cash"].pk}, lambda r: {"archived": "1", "expected_version": r["cash"].version}),
}
FOR_ADMIN = {"admin_suspend": theirs.pk, "admin_reactivate": User.objects.get(email="suspended@example.invalid").pk,
             "admin_revoke": invitation.pk, "admin_remove_key": key.pk}
TOKENS = {"accept_invitation", "password_reset_confirm"}  # no id of a record; TC-054 and TC-055
with_id = {p.name for p in get_resolver().url_patterns if p.pattern.converters}
assert with_id == set(OWNED) | set(FOR_ADMIN) | TOKENS, with_id ^ (set(OWNED) | set(FOR_ADMIN) | TOKENS)

def answers(client, path, payload):
    found = []
    for response in (client.get(path), client.post(path, payload or {})):
        found.append((response.status_code, response.get("Location"), text(response)))
    return found
def refused_alike(client, name, foreign, missing, payload, expected):
    before = dump()
    seen = [answers(client, reverse(name, kwargs=kwargs), payload) for kwargs in (foreign, missing)]
    assert dump() == before, name
    assert {status for status, *_ in seen[0]} <= expected, (name, [status for status, *_ in seen[0]])
    if client is not nobody:  # the redirect to the login page names the address that was asked for
        assert seen[0] == seen[1], name
as_me.get("/"); as_them.get("/")  # what a visit saves by itself is saved before the comparison starts
for name, (kwargs, payload) in OWNED.items():
    r, own = ids(theirs), ids(mine)
    foreign, body = kwargs(r), payload and payload(r)
    missing = {part: MISSING for part in foreign}
    refused_alike(as_me, name, foreign, missing, body, {404, 405})
    refused_alike(nobody, name, foreign, missing, body, {302, 405})
    refused_alike(as_admin, name, foreign, missing, body, {403, 405})
    if "flow_pk" in foreign:  # one of the two ids is the visitor's own
        refused_alike(as_me, name, foreign | {"pk": own["cash"].pk}, missing | {"pk": own["cash"].pk}, body, {404, 405})
        refused_alike(as_me, name, foreign | {"flow_pk": own["flow"].pk}, missing | {"flow_pk": own["flow"].pk}, body, {404, 405})
    # The same request is a good one: it works for the owner. Without this the refusals above prove nothing.
    path, before = reverse(name, kwargs=foreign), dump()
    if payload is None:
        assert as_them.get(path).status_code == 200, name
    else:
        response = as_them.post(path, body)
        assert response.status_code == 302 and dump() != before, (name, response.status_code)
for name, pk in FOR_ADMIN.items():
    refused_alike(as_me, name, {"pk": pk}, {"pk": MISSING}, {}, {403})
    refused_alike(nobody, name, {"pk": pk}, {"pk": MISSING}, {}, {302, 405})
''')


def test_an_id_inside_a_form_or_address_reaches_only_the_owners_records(migrated, run_pg):
    run_pg(migrated, WEB + r'''
from finance_tracker.django_app.models import Goal
mine, theirs = seed()
freeze(T1)
web = signed_in(mine)
web.get("/")
MISSING = 999999
def one(model, who, **kw): return model.objects.filter(owner=who, **kw).latest("pk").pk
cash, goal = Account.objects.get(owner=mine, unit="USD"), Goal.objects.get(owner=mine)
gold = one(Asset, mine, kind="gold")
cases = [
    (f"/accounts/{cash.pk}/geri-al/", "movement_id", one(SavingsMovement, theirs), {"expected_version": cash.version, "submission_key": str(uuid4())}, 404),
    (f"/hedefler/{goal.pk}/hesaplar/", "accounts", one(Account, theirs, unit="USD"), {"expected_version": goal.version}, 200),
    (f"/fiyatlar/{gold}/", "expected_latest_id", one(PriceObservation, theirs),
     {"unit_price": "9.00", "effective_date": "2026-12-20", "submission_key": str(uuid4())}, 200),
    ("/raporlar/olustur/", "expected_latest_id", one(MonthlyReport, theirs), {"period_start": "2026-11-01"}, 302),
]
before = dump()
for path, field, foreign, rest, status in cases:
    seen = [web.post(path, rest | {field: value}) for value in (foreign, MISSING)]
    assert [r.status_code for r in seen] == [status] * 2, (path, seen)
    # A refused form shows the visitor's own input again.
    shown = [text(r).replace(f'name="{field}" value="{value}"', "") for r, value in zip(seen, (foreign, MISSING))]
    assert shown[0] == shown[1] and seen[0].get("Location") == seen[1].get("Location"), path
    assert dump() == before, path
for path in ("/accounts/?saved=", "/accounts/?archived=", "/fiyatlar/?saved="):
    foreign = one(Asset if "fiyat" in path else Account, theirs)
    assert text(web.get(f"{path}{foreign}")) == text(web.get(f"{path}{MISSING}")), path
# "Mark everything up to this id": the newest id is the other owner's and stays unread.
newest = one(Notification, theirs)
assert newest > one(Notification, mine)
assert web.post("/bildirimler/okundu/", {"up_to_id": newest}).status_code == 302
assert [Notification.objects.get(owner=o).read_at for o in (mine, theirs)] == [T1, None]
''')


def test_no_page_or_export_of_a_user_changes_with_another_users_records(migrated, run_pg):
    run_pg(migrated, WEB + r'''
mine, theirs = seed()
freeze(T1)
as_me, as_them = signed_in(mine), signed_in(theirs)
pages = [p.name for p in get_resolver().url_patterns if not p.pattern.converters
         and p.name not in ("login", "logout") and not p.name.startswith(("password_reset", "mfa_", "admin_"))]
def seen(client):
    found = {}
    for name in pages:
        response = client.get(reverse(name))
        if response.get("Content-Type") == "application/zip":
            with zipfile.ZipFile(io.BytesIO(response.content)) as bundle:
                found[name] = {part: bundle.read(part).decode() for part in bundle.namelist()}
        else:
            found[name] = response.status_code, text(response)
    return found
def report_page(client): return client.get("/raporlar/").content.decode()
with override_settings(REMINDER_EMAIL_FROM="x@sender.invalid"):
    seen(as_me)  # what a visit saves by itself
    before, their_page = seen(as_me), report_page(as_them)
    assert {name for name in pages if "<main" in str(before[name])} == {
        "dashboard", "accounts", "create_account", "prices", "history", "reports", "goals", "create_goal", "profile", "notifications"}
    assert "hesaplar.csv" in before["export_data"]
    # Everything of the other owner changes, also the schedule, a failed month and an unclear reminder.
    cash = Account.objects.get(owner=theirs, unit="USD")
    record_money_flow(theirs, account_id=cash.pk, expected_version=cash.version, direction="add", amount="77777.77", submission_key=uuid4())
    create_savings_account(theirs, name="YABANCI hesap", unit="EUR", opening_balance="88888.88", submission_key=uuid4())
    create_goal(theirs, name="YABANCI hedef", target="99999.99", target_date=date(2028, 1, 1), submission_key=uuid4())
    save_profile(theirs, expected_version=1, income="66666.66", expenses="1.00")
    schedule = ReportSchedule.objects.get(owner=theirs)
    save_schedule(theirs, expected_version=schedule.version, enabled=True, month_day=17, at=time(4, 44))
    User.objects.filter(pk=theirs.pk).update(email_verified=True)
    JobOccurrence.objects.create(owner=theirs, kind="report", period_start=date(2026, 12, 1), due_at=T1, status="failed", resolved_at=T1)
    for month in (date(2026, 12, 1), date(2027, 1, 1)):  # the next report of the visitor and of the other owner
        JobOccurrence.objects.create(owner=theirs, kind="reminder", period_start=month, due_at=T1, status="uncertain", attempts=1, claimed_at=T1, resolved_at=T1)
    after, changed = seen(as_me), seen(as_them)
    assert [name for name in pages if after[name] != before[name]] == []
    page = report_page(as_them)
    for shown in ("04:44", "Aralık 2026 raporu otomatik olarak oluşturulamadı", "ulaşmamış olabilir"):  # the other owner does see it, so its absence above means something
        assert shown in page and shown not in their_page, shown
    everything = str(changed)
    for private in ("YABANCI hesap", "YABANCI hedef", "77777.77", "88888.88", "99999.99", "66666.66", "uncertain", theirs.email):
        assert (private in everything) is (private != theirs.email), private
        assert private not in str(after), private
    # The pause of a restore is the owner's own state too.
    ReportSchedule.objects.filter(owner=theirs).update(paused_at=T1)
    assert seen(as_me) == before and report_page(as_them) != page
''')


def test_figures_worked_out_by_hand_hold_from_the_opening_to_the_report(migrated, run_pg):
    """The transfer and the unclassified balance go through the service: no page records them (DEC-048)."""
    run_pg(migrated, WEB + r'''
from finance_tracker.django_app.models import HoldingObservation
from finance_tracker.django_app.services import MovementChange
owner = user("story")
web = signed_in(owner)
def day(number, month=11): freeze(datetime(2026, month, number, 9, 0, tzinfo=timezone.utc))
def post(path, **data):
    response = web.post(path, {"submission_key": str(uuid4()), **data})
    assert response.status_code == 302, (path, text(response))
    return response
def total():
    """The total of the main screen, complete and also written on the page."""
    page = web.get("/")
    assert page.context["total_complete"] and page.context["total_balance"] in text(page)
    return page.context["total_balance"]
def opened(name, unit, amount):
    post("/accounts/create/", name=name, kind="savings", unit=unit, opening_balance=amount)
    return Account.objects.get(owner=owner, name=name)
def price(amount, on):
    (card,) = web.get("/fiyatlar/").context["cards"]
    post(f"/fiyatlar/{gold.pk}/", unit_price=amount, effective_date=on, expected_latest_id=card["latest_id"])
def balances(*rows):
    record_balance_update(owner, submission_key=uuid4(), changes=[
        BalanceChange(acc.pk, Account.objects.get(pk=acc.pk).version, amount, services.utc_now().date(), movement=movement)
        for acc, amount, movement in rows])

day(10)
cash, safe, bars = opened("Nakit", "USD", "1000.00"), opened("Kasa", "USD", "200.10"), opened("Altın", "gold", "3.12345678")
gold = Asset.objects.get(owner=owner)
assert not web.get("/").context["total_complete"]  # gold without a price is unknown and not zero
price("100.005", "2026-11-10")
assert HoldingObservation.objects.get().quantity == Decimal("3.12345678")
# 3.12345678 x 100.005 = 312.3612952839 -> 312.36; 1000.00 + 200.10 + 312.36
assert total() == "1,512.46"

day(11)
post(f"/accounts/{cash.pk}/", direction="add", amount="250.25", expected_version=cash.version)
assert total() == "1,762.71"

day(12)
balances((cash, "1200.15", MovementChange("internal_out", "50.10", safe.pk)), (safe, "250.20", MovementChange("internal_in", "50.10", cash.pk)))
assert total() == "1,762.71"  # a transfer adds nothing

day(13)
balances((safe, "260.45", None))  # 10.25 more, and nobody says why
assert total() == "1,772.96"
price("101.50", "2026-11-13")
# 3.12345678 x 101.50 = 317.03086317 -> 317.03; 1200.15 + 260.45 + 317.03
assert total() == "1,777.63"
post("/hedefler/ekle/", name="Hedef", target="5000.00", target_date="2027-11-01")
goal = web.get("/hedefler/").context["goals"]["active"][0]
post(f"/hedefler/{goal['id']}/hesaplar/", expected_version=goal["version"], accounts=[cash.pk, bars.pk])
assert total() == "1,777.63"  # a goal link adds nothing
# 1200.15 + 317.03 = 1517.18; / 5000.00 = 30.34 %
progress = web.get("/hedefler/").context["goals"]["active"][0]["progress"]
assert (progress["known"], progress["remaining"], progress["percent"]) == ("1,517.18", "3,482.82", "%30.3"), progress

# From the 10th to the 13th: 1777.63 - 1512.46 = 265.17, of which 250.25 were paid in; 10.25 + (317.03 - 312.36) = 14.92 remain.
query = {"baslangic": "2026-11-10", "bitis": "2026-11-13"}
page = web.get("/gecmis/", query)
shown = page.context["comparison"]
assert (shown["change"], shown["net"], shown["residual"], shown["reasons"]) == (
    "+265.17", "+250.25", None, [services.UNKNOWN_REASONS["unconfirmed"]])
assert "+14.92" not in text(page) and "Bilinmiyor" in text(page)
assert [(r["date"].day, r["subtotal"], r["unknown_count"]) for r in page.context["points"]["rows"]] == [
    (13, "1,777.63", 0), (12, "1,762.71", 0), (11, "1,762.71", 0), (10, "1,512.46", 0)]
post("/gecmis/onay/", digest=shown["digest"], **query)
page = web.get("/gecmis/", query)
assert (page.context["comparison"]["residual"], page.context["comparison"]["reasons"]) == ("+14.92", []) and "+14.92" in text(page)

day(3, month=12)
page = web.get(post("/raporlar/olustur/", period_start="2026-11-01", expected_latest_id=0).url)
report = page.context
assert (report["subtotal"], report["inflow"], report["outflow"], report["net"], report["is_complete"]) == (
    "1,777.63", "250.25", "0.00", "+250.25", True)
assert [(line["account"], line["value"]) for line in report["lines"]] == [("Nakit", "1,200.15"), ("Kasa", "260.45"), ("Altın", "317.03")]
assert [(m["account"], m["amount"], m["value"], m["is_internal"]) for m in report["movements"]] == [
    ("Nakit", "250.25", "+250.25", False), ("Nakit", "50.1", "0.00", True), ("Kasa", "50.1", "0.00", True)], report["movements"]
assert report["warnings"] == ["7 günden eski fiyatla hesaplanan hesaplar: Altın (2026-11-13)."], report["warnings"]
assert "1,777.63" in text(page)
''')


HARD = WEB + r'''
from collections import Counter
from finance_tracker.django_app import reports
from finance_tracker.django_app.services import HoldingChange, set_account_archived, undo_money_flow
def day(number, month=11): freeze(datetime(2026, month, number, 9, 0, tzinfo=timezone.utc))
def hard_owner(name):
    """Every case in which the newest row is easy to miss: each account below names its own."""
    who = user(name)
    def opened(name, unit, amount):
        return create_savings_account(who, name=name, unit=unit, opening_balance=amount, submission_key=uuid4()).account
    def version(acc): return Account.objects.get(pk=acc.pk).version
    def typed(acc, amount, on, reason=""):
        if acc.unit == "USD":
            changed = BalanceChange(acc.pk, version(acc), amount, on, reason)
        else:
            asset = Asset.objects.filter(observations__account=acc).first()
            changed = BalanceChange(acc.pk, version(acc), None, on, reason, (HoldingChange(asset.pk, amount),))
        record_balance_update(who, submission_key=uuid4(), changes=[changed])
    def flow(acc, direction, amount):
        return record_money_flow(who, account_id=acc.pk, expected_version=version(acc), direction=direction, amount=amount,
                                 submission_key=uuid4()).movement
    def priced(acc, amount, on):
        asset = Asset.objects.filter(observations__account=acc).first()
        latest = PriceObservation.objects.filter(asset=asset).order_by("-pk").values_list("pk", flat=True).first() or 0
        record_price(who, asset_id=asset.pk, expected_latest_id=latest, unit_price=amount, effective_date=on, submission_key=uuid4())
    day(10)
    cash, undone, automatic = opened("Düzeltilen", "USD", "1000.00"), opened("Geri alınan", "USD", "10.00"), opened("Otomatik", "USD", "5.00")
    lira, euro, gold = opened("Fiyatsız", "TRY", "300.00"), opened("Eski fiyat", "EUR", "20.00"), opened("Altın", "gold", "3.12345678")
    closed, archived = opened("Boşaltılan", "EUR", "7.00"), opened("Arşiv", "USD", "50.00")
    Account.objects.create(owner=who, name="Kayıtsız", normalized_name="kayıtsız", kind="savings", unit="USD", created_at=services.utc_now())
    priced(euro, "1.10", date(2026, 11, 10)); priced(gold, "100.005", date(2026, 11, 10))
    create_recurring_flow(who, account_id=automatic.pk, name="Haftalık", direction="add", amount="1.00", weekday=4, month_day=None,
                          start_date=date(2026, 11, 10), submission_key=uuid4())
    day(12); typed(cash, "1200.00", date(2026, 11, 12)); typed(gold, "4", date(2026, 11, 12))
    day(13); movement = flow(undone, "add", "2.50"); flow(closed, "withdraw", "7.00")
    day(14)
    typed(cash, "1250.00", date(2026, 11, 12), "düzeltme"); typed(cash, "1260.00", date(2026, 11, 12), "ikinci düzeltme")
    typed(cash, "900.00", date(2026, 11, 11))  # recorded last, but for an earlier date
    typed(gold, "2.5", date(2026, 11, 11))
    day(15); undo_money_flow(who, movement_id=movement.pk, expected_version=version(undone), submission_key=uuid4())
    day(16); typed(gold, "4.5", date(2026, 11, 12), "düzeltme")
    day(20); set_account_archived(who, account_id=archived.pk, expected_version=version(archived), archived=True)
    day(28); priced(gold, "101.50", date(2026, 11, 28)); priced(gold, "102.50", date(2026, 11, 28)); priced(gold, "99", date(2026, 11, 20))
    day(29); goal = create_goal(who, name="Hedef", target="5000.00", target_date=date(2027, 11, 1), submission_key=uuid4()).goal
    set_goal_accounts(who, goal_id=goal.pk, expected_version=1, account_ids=[cash.pk, gold.pk])
    day(3, 12)  # after the month of the report
    typed(cash, "77.00", date(2026, 12, 3)); flow(gold, "add", "1"); priced(gold, "200", date(2026, 12, 3)); flow(euro, "withdraw", "20.00")
    return who
def report(who, latest=0):
    day(4, 12)
    result = reports.generate_report(who, period_start=date(2026, 11, 1), expected_latest_id=latest)
    assert result.created
    return result.report
def overviews(who):
    """As the pages of these days saw them: rows of later dates are in the table already."""
    settings_row = UserSettings.objects.get(owner=who)
    return {str(on): services._account_overview(who, settings_row, on) for on in (
        date(2026, 11, 9), date(2026, 11, 10), date(2026, 11, 11), date(2026, 11, 12), date(2026, 11, 13), date(2026, 11, 15),
        date(2026, 11, 19), date(2026, 11, 30), date(2026, 12, 4))}
'''


def test_newest_rows_alone_give_the_figures_of_the_full_history(migrated, run_pg):
    run_pg(migrated, HARD + r'''
who = hard_owner("hard")
narrow = overviews(who)
first = report(who)
with patch.object(services, "_newest_rows", lambda rows, *keys: rows.order_by(*services._NEWEST_FIRST)):  # every row
    full = overviews(who)
    second = report(who, latest=first.pk)
assert narrow == full and first.payload == second.payload
# 1260 (second correction) + 10 (undone) + 8 (three flows) + 20 x 1.10 + 4.5 x 102.50 = 1761.25; at the end of November
assert narrow["2026-11-30"]["total_balance"] == "1,761.25" and first.payload["wealth"]["subtotal_minor"] == 176125
# 77 + 10 + 9 + 5.5 x 200 = 1196; the figures of December are not in the report of November
assert narrow["2026-12-04"]["total_balance"] == "1,196.00"
assert (first.payload["wealth"]["unknown_count"], first.payload["wealth"]["stale_count"]) == (2, 1)
assert first.payload["warnings"] == [
    "Ay sonu bakiyesi bilinmeyen hesaplar: Kayıtsız.", "Ay sonu fiyatı bilinmeyen hesaplar: Fiyatsız.",
    "7 günden eski fiyatla hesaplanan hesaplar: Eski fiyat (2026-11-10)."]
cards = {card["name"]: card for card in narrow["2026-12-04"]["accounts"]}
assert "Arşiv" not in cards and (cards["Boşaltılan"]["value"], cards["Fiyatsız"]["value"]) == ("0.00", None)
# The date of the last review leaves automatic rows out.
assert (cards["Otomatik"]["effective_date"], cards["Otomatik"]["automatic_date"]) == (date(2026, 11, 10), date(2026, 12, 3))
''')


def test_old_rows_are_not_loaded_again_for_an_overview_or_a_report(migrated, run_pg):
    """NFR-007: the time of a page is the number of rows made into objects, so this pins the number and no time."""
    run_pg(migrated, HARD + r'''
from django.db.models.signals import post_init
from finance_tracker.django_app.models import HoldingObservation
who = hard_owner("hard")
report(who)  # saves the point of today, so that nothing below writes one
backdated = BalanceObservation.objects.get(account__name="Düzeltilen", effective_date=date(2026, 11, 11)).pk
old_price = PriceObservation.objects.get(effective_date=date(2026, 11, 20)).pk
loaded = Counter()
def count(sender, instance, **kwargs):
    if instance.pk is not None: loaded[sender, instance.pk] += 1
for model in (BalanceObservation, HoldingObservation, PriceObservation):
    post_init.connect(count, sender=model)
services._account_overview(who, UserSettings.objects.get(owner=who), date(2026, 12, 4))
per_model = Counter(model.__name__ for model, _ in loaded.elements())
# 4 USD accounts, of which "Kayıtsız" has no row, and 4 others, each once as the balance and once as the review; 2 priced assets
assert per_model == {"BalanceObservation": 6, "HoldingObservation": 8, "PriceObservation": 2}, per_model
loaded.clear()
report(who, latest=MonthlyReport.objects.latest("pk").pk)
# The capture reads the whole history once, and the movements need the prices of their own dates.
assert (loaded[BalanceObservation, backdated], loaded[PriceObservation, old_price]) == (1, 2), loaded
''')


def test_the_database_refuses_nonfinite_and_negative_numbers_in_every_numeric_column(migrated, run_pg):
    """TC-043. The columns come from the catalog, so a new one without a check fails here."""
    run_pg(migrated, HARD + r'''
from django.core.management import call_command
from django.db import DataError
report(hard_owner("hard"))
def rows(sql, *params):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()
COLUMNS = rows("""SELECT table_name, column_name FROM information_schema.columns
    WHERE table_schema = 'public' AND data_type IN ('numeric', 'real', 'double precision') ORDER BY 1, 2""")
def refused(table, column, value):
    """The checks alone: the append-only triggers are off inside a transaction that is rolled back."""
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(f"ALTER TABLE {table} DISABLE TRIGGER USER")
        try:
            with transaction.atomic():
                cursor.execute(f"UPDATE {table} SET {column} = %s WHERE {column} IS NOT NULL", [value])
                assert cursor.rowcount, (table, column, "no row to try it on")
        except (IntegrityError, DataError):
            return True
        finally:
            transaction.set_rollback(True)
    return False
def accepted():
    return {(table.removeprefix("django_app_"), column, value) for table, column in COLUMNS
            for value in ("NaN", "Infinity", "-Infinity", "-1") if not refused(table, column, value)}
assert len(COLUMNS) >= 7 and not accepted(), accepted()
# Unknown stays NULL in a snapshot line.
assert SnapshotLine.objects.filter(quantity=None).exists() and SnapshotLine.objects.filter(unit_price=None, issue="missing_price").exists()
call_command("migrate", "django_app", "0018", interactive=False, verbosity=0)
assert ("snapshotline", "quantity", "-1") in accepted() and {c for _, c, v in accepted() if v == "NaN"} == {"amount", "quantity", "unit_price"}
call_command("migrate", interactive=False, verbosity=0)
assert not accepted()
''')
