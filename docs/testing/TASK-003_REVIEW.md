# TASK-003 — PostgreSQL observations and ownership review

Status: **Implemented; independent review accepted (round 3, 2026-12-10). On 2026-12-10 the owner accepted the task and approved integration into `main` as `v0.11.0`.**

## Authorization and baseline

- Owner authorization of 2026-12-10, relayed by the orchestrating session; recorded in [DEC-042](../DECISION_LOG.md#dec-042-postgresql-driver-update-replay-rule-and-test-setup).
- Baseline `043eafe`, branch `feat/TASK-003-postgresql-observations`, worktree `/tmp/finance-tracker-task-003`. The package version is not bumped here.

## Scope

| Area | Change |
|---|---|
| Schema | Migration 0002: `UpdateBatch`; `Account.version`; observation `owner`, `batch`, `supersedes` (one-to-one), `reason`; one root per account and date; correction needs a reason; `UserSettings` accepts the known currency/scale pairs. Old SQLite rows are carried over (creation key becomes the batch). |
| PostgreSQL only | Composite FKs for same owner (account, batch) and same owner/account/date (superseded row); append-only triggers on observations and batches (UPDATE, DELETE and TRUNCATE); reporting-currency trigger that rejects change, delete, insert and owner re-assignment once an owner has an account. |
| All databases | `observation_supersedes_older` check (`supersedes < id`) stops revision loops; `set_reporting_currency` refuses to re-create a missing settings row for an owner with accounts. |
| Services | `create_savings_account` writes batch, account and opening together; new `record_balance_update`; `set_reporting_currency`; `recorded_accounts` uses the latest eligible active observation with an explicit clock. |
| Tests | `tests/postgres` (14 tests, real PostgreSQL 17, subprocess per scenario, threads on separate connections). |
| CI | Digest-pinned `postgres:17` service with health check, loopback port, no secrets, `FINANCE_TRACKER_REQUIRE_POSTGRES=1`. |
| Dependencies | psycopg 3.3.10 and psycopg-binary 3.3.10 pinned; `typing_extensions` and `tzdata` were already pinned. Settings import still loads no psycopg. |

## Rules applied

- Replay is decided after the row locks and before versions, so a concurrent loser reads the winner's result.
- A second update for a date that already has an observation is a correction and needs a reason; this is how "deliberate equal-valued updates" on the same date stay distinct revisions.
- Foreign and missing account ids give the same error. Future effective dates are rejected. Money is int minor units and Decimal only.

## Results

- Full suite with PostgreSQL 17 required (umask 022): 393 passed. SQLite-only run: 379 passed, 14 skipped (the PostgreSQL tests, each with a reason). `tests/postgres` alone: 14 passed.
- `makemigrations --check`: no changes. `git diff --check`: clean.
- TEST_PLAN subsets exercised: TC-002 (currency lock), TC-040, TC-043, TC-058 (balance observations only), TC-067. TC-032, TC-035 and TC-047 were not exercised here.

## Round 2 (Red M1–M5)

- M1: row triggers now cover UPDATE and DELETE and statement triggers cover TRUNCATE, on observations and batches; each is tested.
- M2: the currency trigger rejects DELETE, INSERT and owner changes (OLD and NEW owner) once the owner has an account; the service checks accounts before accepting a created row. Tested on PostgreSQL; the service path also on SQLite.
- M3: a model CHECK `supersedes < id` (works on SQLite and PostgreSQL); the self-loop and newer-row cases are tested on both.
- M4: the SQLite constraint test passes owner and batch, uses a fresh date for the range case and asserts which constraint fired. The round 1 claim that its assertion strength was unchanged was wrong: that test had weakened.
- M5: each new test was checked by applying one mutation. All seven were caught: recorded_accounts without the successor filter, and without the effective-date filter; account creation without the settings row lock; `set_reporting_currency` without its lock; accounts locked per row in input order; chain FK without `account_id`; no IntegrityError replay branch. Not covered: dropping only `order_by("pk")` from the lock query, which is not deterministic (PostgreSQL usually scans in the same order); the lock-order test catches per-row locking in input order.
- Round 3: `set_reporting_currency` again uses `get_or_create`, then a locked re-read, and re-checks accounts on the locked row, so concurrent first use no longer leaks an IntegrityError. A deterministic test holds an uncommitted first-account settings row; the currency change waits and raises `CurrencyLockedError` (it failed on the round 2 code). The TRUNCATE tests now assert each table's own trigger message.
- N6: `SET CONSTRAINTS ALL IMMEDIATE` was removed; a with-rows migration (five accounts, two owners) passes without it. N7: a SQLite 0001→0002 with-rows test was added.

## Existing tests changed

- `test_accounts.py`: the unsupported-currency check uses EUR/3 instead of EUR/2 (EUR/2 is now a supported pair); the missing-observation account no longer passes creation fields; the key-race test patches `UpdateBatch.objects.filter` with `submission_key` instead of the account filter (same two-lookup assertion); the key assertion reads the batch; the observation-constraint test now passes owner and batch and names the expected constraint.

## Known gaps

- "No user timezone yet": dates use the UTC date. The ARM64 job runs with `--network none`, so PostgreSQL tests skip there; psycopg-binary on aarch64 was not run.
- The development application stays on SQLite; SQLite has no composite FKs, triggers or row locks, so those guarantees are proven on PostgreSQL only.
- Account creation locks the settings row so a concurrent currency change waits; a raw account insert that bypasses services can still race a currency change.
- `ft_currency_lock` uses unqualified table names, so a data-only restore fails (pg_dump sets an empty search_path); a full pg_dump/restore worked in a review probe. For TASK-007A/B.
- Reversing migration 0002 on a database with rows fails (the forward step is irreversible by design).
- No UI for balance updates, no holdings, movements or prices.
