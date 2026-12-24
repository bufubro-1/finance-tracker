"""TC-042 / NFR-007: response times with 10 Users and 3 parallel sessions. A script, not a pytest test:

    python tests/postgres/measure_workload.py

It reads the FINANCE_TRACKER_TEST_POSTGRES_* variables of the tests, accepts only a loopback server that holds nothing but
test databases, and makes and drops its own database. The numbers of a development computer are no evidence for the Pi.
"""

from collections import Counter
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
import math
import os
from pathlib import Path
import platform
import sys
import threading
from time import perf_counter
from uuid import uuid4

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]

from conftest import NAMES, _connect  # noqa: E402

PREFIX = "ft_workload_"
USERS, SESSIONS, ROUNDS = 10, 3, 30
# Per User: 200 holdings, 20 goals and 10,000 observations (45 x 210 balances and quantities, 550 prices).
# An account has one unit (DEC-048), so 200 holdings are 200 accounts; 10 more hold the reporting currency.
HOLDING_ACCOUNTS, CASH_ACCOUNTS, RECORDS, PRICES, GOALS = 200, 10, 45, 550, 20
STEP_DAYS = 4  # between two records of one account
READ_LIMIT, WRITE_LIMIT = 2.0, 1.0  # seconds, DEC-056


def refuse(reason):
    sys.exit("Refused: " + reason)


def check_server():
    if any(not os.environ.get("FINANCE_TRACKER_TEST_POSTGRES_" + name) for name in NAMES):
        refuse("FINANCE_TRACKER_TEST_POSTGRES_{HOST,PORT,USER,PASSWORD} are needed.")
    if os.environ["FINANCE_TRACKER_TEST_POSTGRES_HOST"] not in ("127.0.0.1", "::1", "localhost"):
        refuse("the server is not on loopback.")
    maintenance = os.environ.get("FINANCE_TRACKER_TEST_POSTGRES_DATABASE", "postgres")
    with _connect(maintenance) as connection:
        names = {row[0] for row in connection.execute("SELECT datname FROM pg_database WHERE NOT datistemplate")}
    if any(name != "postgres" and not name.startswith("ft_") for name in names):
        refuse("the server holds a database that is not a test database.")
    return maintenance


def build(number, today):
    """One User with rows that satisfy every constraint and trigger, as the services would have written them."""
    from django.contrib.auth import get_user_model
    from finance_tracker.django_app.models import (
        Account, Asset, BalanceObservation, Goal, GoalAccountLink, HoldingObservation, PriceObservation, SavingsMovement,
        UpdateBatch, UserSettings)
    from finance_tracker.django_app.services import account_asset_spec

    def noon(day):
        return datetime.combine(day, time(12), timezone.utc)

    def batches(days):
        return UpdateBatch.objects.bulk_create([
            UpdateBatch(owner=owner, submission_key=uuid4(), fingerprint="0" * 64, recorded_at=noon(day)) for day in days
        ], batch_size=5000)

    owner = get_user_model().objects.create_user(f"load{number}@example.invalid", email_verified=True)
    UserSettings.objects.create(owner=owner, reporting_currency="USD", minor_unit_scale=2)
    days = [today - timedelta(days=STEP_DAYS * (RECORDS - n)) for n in range(RECORDS)]
    units = ["USD"] * CASH_ACCOUNTS + [("TRY", "EUR", "gold")[n % 3] for n in range(HOLDING_ACCOUNTS)]
    accounts = Account.objects.bulk_create([
        Account(owner=owner, name=f"Hesap {n:03}", normalized_name=f"hesap {n:03}", unit=unit, created_at=noon(days[0]),
                kind="savings" if n % 2 else "investment", version=RECORDS) for n, unit in enumerate(units)])
    assets = {unit: Asset.objects.create(owner=owner, **account_asset_spec(unit)) for unit in ("TRY", "EUR", "gold")}
    made = iter(batches([day for day in days for _ in accounts]))
    cash, held, movements = [], [], []
    for n, day in enumerate(days):
        for account in accounts:
            flow = n % 9 == 8  # every ninth record is a contribution of 10, the others are typed balances
            row = {"owner": owner, "account": account, "batch": next(made), "effective_date": day, "recorded_at": noon(day),
                   "origin": "derived" if flow else "owner"}
            if account.unit == "USD":
                cash.append(BalanceObservation(cash_minor=100_000 + n * 1000, **row))
            else:
                held.append(HoldingObservation(asset=assets[account.unit], quantity=Decimal(100 + n * 10), **row))
            if flow:
                movements.append(SavingsMovement(owner=owner, account=account, batch=row["batch"], kind="contribution",
                                                 amount=Decimal(10), effective_date=day, recorded_at=noon(day)))
    BalanceObservation.objects.bulk_create(cash, batch_size=5000)
    HoldingObservation.objects.bulk_create(held, batch_size=5000)
    SavingsMovement.objects.bulk_create(movements, batch_size=5000)
    priced = [(asset, today - timedelta(days=n // 3)) for n, asset in zip(range(PRICES), list(assets.values()) * PRICES)][::-1]
    PriceObservation.objects.bulk_create([
        PriceObservation(owner=owner, asset=asset, batch=batch, unit_price=Decimal("1.23456789") + day.day, effective_date=day,
                         recorded_at=noon(day)) for (asset, day), batch in zip(priced, batches([day for _, day in priced]))])
    goals = Goal.objects.bulk_create([
        Goal(owner=owner, name=f"Hedef {n:02}", target_minor=5_000_000 + n, target_date=today + timedelta(days=200 + n),
             created_at=noon(days[0]), submission_key=uuid4(), fingerprint="0" * 64) for n in range(GOALS)])
    GoalAccountLink.objects.bulk_create([
        GoalAccountLink(owner=owner, goal=goals[n % GOALS], account=account, created_at=noon(days[0]))
        for n, account in enumerate(accounts[CASH_ACCOUNTS:])])
    return owner, noon(days[0])


def session(owner, today, samples, barrier):
    """One signed-in browser: every read, then every write, again and again. Only the named request is timed."""
    from django.test import Client
    from finance_tracker.django_app.models import Account, MonthlyReport
    from finance_tracker.django_app.services import BalanceChange, record_balance_update

    client = Client(HTTP_HOST="127.0.0.1")
    client.force_login(owner)
    cash = Account.objects.filter(owner=owner, unit="USD").first()
    foreign = Account.objects.filter(owner=owner, unit="EUR").first()
    month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)

    def latest():
        return MonthlyReport.objects.filter(owner=owner).latest("pk").pk

    def version(account):
        return Account.objects.values_list("version", flat=True).get(pk=account.pk)

    def timed(kind, name, call, status):
        start = perf_counter()
        response = call()
        samples.append((kind, name, perf_counter() - start))
        assert status is None or response.status_code == status, (name, response.status_code)

    barrier.wait()
    for number in range(ROUNDS):
        for name, path in (("Ana ekran", "/"), ("Hesap", f"/accounts/{foreign.pk}/"), ("Geçmiş", "/gecmis/"),
                           ("Raporlar", "/raporlar/"), ("Rapor", f"/raporlar/{latest()}/")):
            timed("read", name, lambda: client.get(path), 200)
        # No page records a typed balance any more (DEC-048), so this one is the service alone.
        change = BalanceChange(cash.pk, version(cash), f"{2000 + number}.00", today, "ölçüm")
        timed("write", "Bakiye güncelleme (servis)",
              lambda: record_balance_update(owner, changes=[change], submission_key=uuid4()), None)
        flow = {"direction": "add", "amount": "1.00", "expected_version": version(foreign), "submission_key": uuid4()}
        timed("write", "Para ekle", lambda: client.post(f"/accounts/{foreign.pk}/", flow), 302)
        report = {"period_start": month, "expected_latest_id": latest()}
        timed("write", "Rapor oluşturma", lambda: client.post("/raporlar/olustur/", report), 302)
        assert latest() != report["expected_latest_id"]


def line(name, values):
    values = sorted(values)

    def rank(share):
        return values[math.ceil(share * len(values)) - 1]
    print(f"{name:32}{len(values):>6}{rank(.5):>9.3f}{rank(.95):>9.3f}{values[-1]:>9.3f}")
    return rank(.95)


def measure():
    import django
    django.setup()
    from django.apps import apps
    from django.db import connection, connections
    from django.test import Client
    from finance_tracker.django_app.reports import generate_report
    from finance_tracker.django_app.services import capture_snapshots, owner_today, utc_now

    assert connection.settings_dict["NAME"].startswith(PREFIX)
    from django.core.management import call_command
    call_command("migrate", interactive=False, verbosity=0)
    today = owner_today(None, utc_now())
    start = perf_counter()
    owners = []
    for number in range(USERS):
        owner, first = build(number, today)
        capture_snapshots(owner, clock=lambda: first)  # the first visit; the next one saves the points since then
        owners.append(owner)
    with connection.cursor() as cursor:
        cursor.execute("VACUUM ANALYZE")
        cursor.execute("SHOW server_version")
        server = cursor.fetchone()[0]
    print(f"Fixture built in {perf_counter() - start:.0f} s")

    month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    cold = []
    for owner in owners:
        client = Client(HTTP_HOST="127.0.0.1")
        client.force_login(owner)
        start = perf_counter()
        assert client.get("/").status_code == 200
        cold.append(perf_counter() - start)
        generate_report(owner, period_start=month, expected_latest_id=0)
    with connection.cursor() as cursor:
        cursor.execute("VACUUM ANALYZE")
    models = {model.__name__: model for model in apps.get_app_config("django_app").get_models()}
    per_user = Counter({name: model.objects.filter(owner=owners[0]).count() for name, model in models.items()})
    observations = sum(per_user[name] for name in ("BalanceObservation", "HoldingObservation", "PriceObservation"))
    assert (observations, per_user["Goal"]) == (10_000, 20)
    print(f"Rows per User: {observations} observations; " + ", ".join(f"{name} {n}" for name, n in per_user.items() if n))
    print(f"All rows: {sum(model.objects.count() for model in models.values())} for {USERS} Users")

    samples, errors, barrier = [], [], threading.Barrier(SESSIONS)

    def run(owner):
        try:
            session(owner, today, samples, barrier)
        except Exception as error:  # noqa: BLE001
            errors.append(error)
            barrier.abort()
        finally:
            connections.close_all()
    threads = [threading.Thread(target=run, args=(owner,)) for owner in owners[:SESSIONS]]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if errors:
        raise errors[0]
    cpu = next((row.split(":")[1].strip() for row in Path("/proc/cpuinfo").read_text().splitlines()
                if row.startswith("model name")), platform.machine())
    print(f"Machine: {cpu}, {os.cpu_count()} threads; Python {platform.python_version()}, PostgreSQL {server}, {platform.system()}")
    print(f"{SESSIONS} parallel sessions of different Users, {ROUNDS} rounds, Django test client in one process: "
          "threads share one interpreter, no network and no browser")
    print(f"\n{'seconds':32}{'n':>6}{'p50':>9}{'p95':>9}{'max':>9}")
    for name in dict.fromkeys(name for _, name, _ in samples):
        line(name, [value for _, other, value in samples if other == name])
    reads, writes = (line(f"All {kind}s", [value for other, _, value in samples if other == kind]) for kind in ("read", "write"))
    line("First visit, saves old points", cold)
    passed = reads <= READ_LIMIT and writes <= WRITE_LIMIT
    print(f"\nRead p95 {reads:.3f} s (limit {READ_LIMIT}), write p95 {writes:.3f} s (limit {WRITE_LIMIT}): "
          + ("within the limits" if passed else "ABOVE A LIMIT"))
    return passed


def main():
    maintenance = check_server()
    name = PREFIX + uuid4().hex[:12]
    os.environ.update(FT_PG_DB=name, DJANGO_SETTINGS_MODULE="pg_settings")
    with _connect(maintenance) as connection:
        connection.execute(f'CREATE DATABASE "{name}"')
    try:
        passed = measure()
    finally:
        with _connect(maintenance) as connection:
            connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    sys.exit(not passed)


if __name__ == "__main__":
    main()
