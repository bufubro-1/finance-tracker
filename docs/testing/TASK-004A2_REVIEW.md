# TASK-004A2 — Complete balance and holding observations review

Status: **Implemented; independent review accepted (round 2, 2026-12-13). On 2026-12-17 the owner accepted the task and approved integration as `v0.12.0`.**

## Authorization and baseline

- Owner authorization of 2026-12-13, relayed by the orchestrating session; scope recorded in [DEC-044](../DECISION_LOG.md#dec-044-holdings-scope-and-gold-karats).
- Baseline `d7e1e93`, branch `feat/TASK-004A2-holdings`, worktree `/tmp/finance-tracker-task-004a2`. The acceptance commit sets the package version to 0.12.0.

## Scope

| Area | Change |
|---|---|
| Schema | Migration 0003: account kind `savings` or `investment`; `Asset`; `HoldingObservation` (one root per account, asset and date; correction needs a reason; `supersedes < id`; quantity >= 0). |
| PostgreSQL only | Composite same-owner FKs (account, asset, batch, superseded row), append-only and TRUNCATE triggers on holdings, identity lock on referenced assets. |
| Exactness | `ExactDecimalField`: `NUMERIC(38,8)` on PostgreSQL, text on SQLite, because SQLite's DECIMAL affinity stores a float. |
| Services | `record_balance_update` takes optional cash and holdings; `get_or_create_asset`; `record_account_update` creates assets and records in one transaction; account kind in the creation intent; an open holding makes the total incomplete. |
| UI | Account kind select; `/accounts/<id>/guncelle/` form (five asset rows); holdings on account cards and the dashboard table. |
| Tests | `tests/django/test_holdings.py` (new), five more PostgreSQL tests; `update_account` added to the route inventory in `test_admin.py`. |

## Rules applied

- Lock and replay order is unchanged from [DEC-042](../DECISION_LOG.md#dec-042-postgresql-driver-update-replay-rule-and-test-setup). Assets are created before the account locks, in one sorted order.
- Fingerprints of cash-only updates and `savings` openings keep their earlier shape, so stored keys still replay. Holdings are added sorted by asset id with canonical quantity text.
- One reason per submission covers every corrected item. Quantities are limited to 8 fraction digits and below 10^30.

## Evidence

Environment: Linux x86_64, Python 3.14, synthetic data, umask 022, locked requirements in a scratch virtual environment, PostgreSQL 17 (CI image digest) on loopback.

| Check | Status | Result |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` | PASSED | 410 passed. |
| Full suite without PostgreSQL | PASSED | 391 passed, 19 skipped (the PostgreSQL tests). |
| `makemigrations --check` | PASSED | No changes. |
| `git diff --check` | PASSED | Clean. |
| 13 single mutations of the new guards | PASSED | All caught (totals, zero close, latest holding, kind intent, reporting currency twice, holdings fingerprint, duplicate asset, owner filter, atomic asset creation, view ownership, identity lock, holdings TRUNCATE). |
| Manual rendering | PASSED | Headless Firefox screenshots of the form (1280 and 390 px), a validation error (390 px) and the account list; ui-ux-pro-max consulted. No interactive browser session. |

## Commands

```
# PostgreSQL 17 (CI image digest), loopback only, removed afterwards
docker run -d --rm --name ft-task004a2-pg -e POSTGRES_PASSWORD=ci-synthetic-only -p 127.0.0.1:55442:5432 postgres@sha256:87c8b42f423b45d5247e6aa8fdb2e7762fec164c68a50fe3eb07e7bfcaf4dbcf
umask 022
PYTHONPATH=$PWD/src python -m pytest -q -p no:cacheprovider
PYTHONPATH=$PWD/src FINANCE_TRACKER_REQUIRE_POSTGRES=1 FINANCE_TRACKER_TEST_POSTGRES_HOST=127.0.0.1 FINANCE_TRACKER_TEST_POSTGRES_PORT=55442 FINANCE_TRACKER_TEST_POSTGRES_USER=postgres FINANCE_TRACKER_TEST_POSTGRES_PASSWORD=ci-synthetic-only python -m pytest -q -p no:cacheprovider
python -m django makemigrations --check --dry-run   # project settings with synthetic environment
git diff --check
```

## Changed files

- `src/finance_tracker/django_app/`: `account_rules.py`, `fields.py` (new), `forms.py`, `models.py`, `services.py`, `urls.py`, `views.py`, `migrations/0003_assets_and_holdings.py` (new), `static/prototype/style.css`, `templates/prototype/` (`account_card.html`, `accounts.html`, `dashboard.html`, `account_update.html` new, `form_field.html` new).
- `tests/`: `django/test_holdings.py` (new), `django/test_admin.py`, `postgres/test_postgres.py`.
- `docs/`: `CHARTER.md`, `DECISION_LOG.md`, `README.md`, `design/CURRENT_ARCHITECTURE.md`, `planning/BACKLOG.md`, `planning/PROJECT_SCHEDULE.md`, `planning/RISK_REGISTER.md`, `planning/WBS.md`, `testing/TEST_PLAN.md`, this record. The 298 h to 304 h updates were made by the orchestrating session with owner approval.

## Security considerations

Another owner's account returns 404 and foreign or missing account and asset ids give one service error; staff get 403; the form is CSRF-protected and login-required. Quantities and money never pass through a float. Holdings are append-only on PostgreSQL. Synthetic data only.

## Remaining approvals

None. The independent review and the owner acceptance are complete; see Owner acceptance.

## Round 2

The independent review returned CHANGES REQUIRED. Its sweep applied 47 mutations: 42 were killed and 5 survived (one `never_cache` case, two asset-identity cases, one holdings prefetch case and one equivalent mutant).

| Finding | Fix |
|---|---|
| F1 | SQLite stored `str(Decimal)`, so values such as `1E-8` reached the column in exponent form. It now stores positional text; PostgreSQL is unchanged. Raw column text is tested. |
| F2 | After a stale or key-conflict error the form links to a fresh GET; version and key are not changed silently. |
| F3 | `no-store` is asserted on the update view. |
| F4 | Rejection tests for an unknown gold unit and for float and boolean karats. |
| F5 | The two invalid-choice form errors assert the Turkish message. |
| F6 | A correction recorded with an earlier clock must still win. |
| F7 | DEC-044 wording for the asset lock, the reason rule and the asset creation order. |

Re-run of the reported survivors, rebuilt from the finding descriptions (the review's mutation script was not available): removing `never_cache`, the karat type check, the gold unit check and the holdings `successor__isnull` filter are each caught now, as are reverting F1 and F2. The equivalent mutant was not re-run.

| Check | Status | Result |
|---|---|---|
| Full suite with PostgreSQL 17 required | PASSED | 413 passed. |
| Full suite without PostgreSQL | PASSED | 394 passed, 19 skipped (the PostgreSQL tests). |
| `makemigrations --check`, `git diff --check` | PASSED | No changes; clean. |

The counts in the Evidence table above are the round 1 results.

## Round 2 review result

The independent review accepted round 2. Its own sweep of 50 mutations killed 49; the survivor is the equivalent empty-form check (the service raises the same message). The four round 1 survivors and three new mutants (reverting F1, and the reopen link off and always on) are killed. Full suite with PostgreSQL 17 required: 413 passed; `makemigrations --check` and `git diff --check` clean. Negative zero is stored as positional zero text through the service.

After acceptance the orchestrating session made two small changes, re-verified below:

- The stale-version message now points to the reopen link instead of asking for a page refresh, which would re-POST.
- The package tables in the Backlog, Project Schedule and WBS carry the 6 h re-estimate (36 h to 42 h); the package total is 304 h.

Open at that point: owner acceptance, owner confirmation of the CHARTER.md baseline change, hosted CI and ARM64, and a visual check of the update form. A raw ORM create with `Decimal("-0")` fails the SQLite text CHECK while PostgreSQL stores 0; no service path reaches it.

## Owner acceptance

On 2026-12-17 the owner accepted the task, including the CHARTER.md baseline change to 304 h, and authorized the merge, push and `v0.12.0` tag. Before acceptance, `main` with Django 5.2.20 was merged into the branch because the dependency audit failed on Django 5.2.19. Hosted CI (tests, dependency audit, CodeQL) and the ARM64 container build passed at `7a74992`. The owner was told that the update form had no interactive browser check.

## Known gaps

- SQLite compares quantities as text: do not order or filter by size in SQL. SQLite has no composite FKs, triggers or row locks.
- Zero is accepted for an asset that was never held and only records a closed position.
- A raw `UPDATE` of a not-yet-referenced asset that commits between a service's asset lookup and its insert goes unnoticed (no service updates assets; same class as the raw-insert gap of TASK-003).
- Asset identity cannot change once referenced; TASK-004B renaming would need a new name column.
- Five asset rows per submission. No history view, prices, valuation, archive or rename.
- Reversing migration 0003 fails if `investment` accounts exist.
- Dates use the UTC date; no user timezone yet.
- The update form had no interactive browser check, only the screenshots listed above.
