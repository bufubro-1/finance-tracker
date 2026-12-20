# TASK-004B — Account lifecycle and observation revision review

Status: **Implemented; independent review findings fixed (2026-12-20). Awaiting owner review at the Human Review Gate.**

## Authorization and baseline

- On 2026-12-20 the owner approved the task plan, including the orchestration.
- Owner decisions on that date:
  - Archive can be undone. An archived account leaves the list, the total and the donut, shows read-only in an **Arşiv** section, refuses updates and renames, and keeps its name reserved.
  - The revision history shows on the existing update page.
  - Assets get no rename or archive.
- Baseline: `e49559a` (local `main` equal to `origin/main`).
- Branch and worktree: `feat/TASK-004B-account-lifecycle` in `/tmp/finance-tracker-task-004b`.
- The acceptance commit sets the package version to 0.13.0.
- Decision gate: the OQ-002 defaults are accepted ([Decision Log](../DECISION_LOG.md)). The asset identity lock of [DEC-044](../DECISION_LOG.md#dec-044-holdings-scope-and-gold-karats) is the FR-004 rule.
- Implementation: Gemini (`gemini-4-hydrogen-high` through the `agy` CLI, edits only, no shell) wrote the code and tests in four rounds.
- The orchestrating Claude session wrote the briefs, ran every check and wrote this record.
- A separate Claude reviewer subagent did a read-only independent review.

## Scope

| Area | Change |
|---|---|
| Schema | Migration 0004: nullable `Account.archived_at`. No new trigger; existing account constraints still apply. |
| Services | `rename_account` and `set_account_archived` lock the row, check `expected_version` and bump `version`.<br>A mismatch where the requested state already holds (identical cleaned name, same archived flag) succeeds without writing. Any other mismatch is `stale`.<br>`record_balance_update` refuses an archived account inside the locked section (`archived`).<br>`recorded_accounts` leaves archived accounts out of cards, total and chart and lists them in `archived`.<br>`account_history` returns every balance and holding row with reason, times and a superseded flag. |
| UI | `/accounts/<id>/ad/` and `/accounts/<id>/arsiv/` (POST, CSRF, login, owner).<br>The update page adds a rename form, an archive button and a history table. An archived account shows history and **Arşivden çıkar** only.<br>Hesaplar adds the Arşiv section and an empty-state text for "every account archived".<br>The card label now comes from the shown observation, not the version. |
| Tests | `tests/django/test_lifecycle.py` (new), two PostgreSQL race tests (rename against rename, archive against balance update), new routes in `test_admin.py`. |

## Evidence

Environment: Linux x86_64, Python 3.14, synthetic data, PostgreSQL 17 (`postgres:17`, tmpfs, loopback port 55452, throwaway password).

| Check | Status | Result |
|---|---|---|
| Baseline full suite with PostgreSQL required, before the change | PASSED | 413 passed. |
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` | PASSED | 423 passed. |
| Full suite without PostgreSQL | PASSED | 402 passed, 21 skipped (the PostgreSQL tests). |
| `makemigrations --check --dry-run`, `django check` | PASSED | No changes; no issues. |
| `git diff --check` | PASSED | Clean. |
| 8 single mutations of the new guards | PASSED | All caught: archived refusal in updates, rename version check, archived filter in totals, rename replay equality, archive replay equality, archived refusal in rename, superseded flag in history, card label. The first two sweeps still deselected `test_archive_unarchive_round_trip_and_reserved_name`, the only test that catches the archive-replay mutant, so that mutant was reported as surviving; the final sweep without the deselect catches all 8. |
| Interactive browser check (in-app browser, loopback, synthetic user) | PASSED | Create an account, correct its balance with a reason, see the history (corrected row "Düzeltildi", reason shown), rename, archive (Arşiv section, list empty), open the archived page at 375 px (no page overflow, table scrolls inside, no update or rename form), unarchive (balance and name restored). |
| ui-ux-pro-max (DEC-037) | PASSED | Empty-state and table-wrapping guidance applied. Archive is reversible, so no confirmation dialog is needed. |

## Commands

```
docker run -d --rm --name finance-tracker-pg-004b -e POSTGRES_PASSWORD="$PW" -p 127.0.0.1:55452:5432 --tmpfs /var/lib/postgresql/data postgres:17
PYTHONPATH=$PWD/src FINANCE_TRACKER_REQUIRE_POSTGRES=1 FINANCE_TRACKER_TEST_POSTGRES_HOST=127.0.0.1 FINANCE_TRACKER_TEST_POSTGRES_PORT=55452 FINANCE_TRACKER_TEST_POSTGRES_USER=postgres FINANCE_TRACKER_TEST_POSTGRES_PASSWORD="$PW" python -m pytest -q -p no:cacheprovider
PYTHONPATH=$PWD/src python -m pytest -q -p no:cacheprovider
python -m django makemigrations --check --dry-run   # prototype settings with synthetic environment
git diff --check
```

## Review rounds

| Round | Source | Findings and fixes |
|---|---|---|
| 1 | Orchestrator | One test took its counts too early. Rename replay compared normalized names, so a stale case-only change reported success; it now compares the exact name. A new view wrapper was removed in favour of the existing decorator pattern. An extra query in the Hesaplar view was removed. A brittle mock test was replaced by the PostgreSQL race test. A global `section + section` CSS rule was scoped to `.page-section`. |
| 2 | Independent review (verdict: with fixes, no critical finding) | The re-render used a stale account object, which could give a 500 after a concurrent archive (now `refresh_from_db`). The card label depended on `version > 1`, so a renamed opening read "Nakit bakiyesi" (now taken from the observation). The race between archive and balance update was untested (PostgreSQL test added). Minor: the history status "Güncel" became "Etkin"; the archived page shows only non-field errors; web tests added for a duplicate rename, HTML escaping and the foreign account staying unchanged. |
| 3 | Browser check and ui-ux-pro-max | Empty-state text when only archived accounts exist; values and dates in the history no longer wrap. |

Points the independent review set aside and the orchestrator accepted:
- No audit of past account names; FR-049 covers observations.
- No snapshot coverage yet; that is TASK-010.
- The `select_for_update` no-op on SQLite is an existing pattern.

## Owner change round (2026-12-20)

After reviewing the prototype on localhost, the owner asked for three changes. Gemini `gemini-4-neon-high` implemented them, and a separate read-only Neon High session reviewed them. The orchestrating session wrote the briefs, ran the suite and read the results.

| Request | Change |
|---|---|
| One asset row; karat only when relevant | The update form starts with one "Varlık" row. "Ayar" appears only for çeyrek, yarım or tam gold; gram has no karat (DEC-044) and silver stays outside the MVP (DEC-036). Switching to a currency or gram hides and disables karat and resets it to 22. The server also drops karat values and errors for currency, gram and empty rows. |
| "Varlık ekle" | `static/prototype/holdings.js` (no inline script, no amounts) reveals the next of the five server rows and focuses it. The button hides after the last row. Rows with values or errors stay visible, and the error summary takes focus. With JS off, all five rows show as before. |
| Holdings in the total | Manual prices are TASK-008A, and BR-002 forbids an invented rate. Hesaplar and Genel Bakış keep the exact cash total and list the open holdings of active accounts, summed per asset with exact Decimal: "Fiyatı girilmemiş varlıklar: …, fiyat girilince toplama eklenecek." Archived accounts and zero quantities are left out. |

| Check | Status | Result |
|---|---|---|
| Full suite with PostgreSQL 17 required, first run | FAILED | 439 passed, 2 failed. One was a test bug: "1.25 gr altın" contains "5 gr altın". The other came from the orchestrator shell's umask; it passes on rerun. |
| Neon review, round 1 | With fixes | 1 critical (the test bug above), 2 important (an invalid karat on currency or gram rows gave a hidden error; a disabled karat came back as 14 after a failed POST), 3 minor. All fixed. |
| Full suite with PostgreSQL 17 required, after fixes | PASSED | 442 passed. |
| Neon review, round 2 | PASSED | Every finding FIXED, no regression, "Ready: Yes". The reviewer made no file changes (checked by comparing the diff before and after). |

Second owner report: adding 2321 TRY to an account that held 212 TRY showed 2321, not 2533. Root cause, checked in the prototype database: no row was deleted. The form treated every quantity as the new total for the date (BR-016), and nothing on the page said so. The owner chose a choice on each row:
- "Üstüne ekle", the default, stores the current quantity plus the entered amount. The current quantity is the active chain tip with an effective date on or before the chosen date; the server reads it after the account lock and adds with exact Decimal. The result is still stored as a total, so history is unchanged.
- "Yeni toplam" behaves as before.

Rules for "Üstüne ekle":
- It is refused when a later-dated observation exists.
- On a date that already has an observation, it supersedes that observation. When the user gives no reason, the reason is filled in automatically as "Ekleme (+amount label)".
- The fingerprint records the intent (a "+" marker on the amount), so an identical resubmission replays without adding twice. Cash-only and "Yeni toplam" fingerprints keep their shape.
- The row shows "Şu an: …", text supplied by the server through `json_script`.

| Check | Status | Result |
|---|---|---|
| Full suite with PostgreSQL 17 required | PASSED | 446 passed. This includes a PostgreSQL race between two adds on the same day: the loser gets `stale`, and on retry the total is the base plus both amounts. |
| Neon review, round 3 | PASSED | "Ready: Yes", with no critical or important findings. Three minor findings were fixed: the reason help text, `aria-live` on the hint, and a test for an invalid mode. Re-run after the fixes: 446 passed. |

Process note: the first Neon implementer run had read access to the orchestrator's scratchpad, which held the throwaway test passwords. Both were rotated afterwards. Later runs got only a narrow shared folder.

## Changed files

- `src/finance_tracker/django_app/`: `models.py`, `migrations/0004_account_archive.py` (new), `services.py`, `forms.py`, `views.py`, `urls.py`, `static/prototype/style.css`, `static/prototype/holdings.js` (new), `templates/prototype/accounts.html`, `templates/prototype/account_update.html`, `templates/prototype/dashboard.html`.
- `tests/`: `django/test_lifecycle.py` (new), `django/test_holdings_script.py` (new), `django/test_admin.py`, `django/test_holdings.py`, `django/test_overview.py`, `postgres/test_postgres.py`.
- `docs/`: `planning/BACKLOG.md`, `testing/TEST_PLAN.md`, `design/CURRENT_ARCHITECTURE.md`, this record.

## Security considerations

- Another owner's account returns 404 on the update, rename and archive routes. The services give the same `not_found` message for foreign and missing ids.
- Staff get 403 on POST and 405 on GET for the two POST-only routes.
- CSRF is enforced and the pages are `no-store`.
- Names are auto-escaped; a test renders `<b>x</b>`.
- No money passes through a float. History rows are read-only and observations stay append-only.
- Synthetic data only. The prototype database, the test password and the PostgreSQL password lived in the session scratchpad and are not in the repository.

## Remaining approvals

- **DEC-045** was approved by the owner on 2026-12-20 and recorded as [DEC-045](../DECISION_LOG.md#dec-045-account-archive-lifecycle-replay-and-holding-add-mode). Its content:
  - Archive is reversible. An archived account leaves the current list, total and chart, refuses observation updates and renames, keeps its history, and keeps its name reserved under the per-owner unique key.
  - Rename and archive are version-checked writes with no submission key. A stale request whose requested state already holds (identical cleaned name, same archived flag) succeeds without a second write; any other stale request fails.
  - Assets have no name, rename or archive; the DEC-044 identity lock is the FR-004 rule.
  - A holding row is either "Üstüne ekle" (add, the default) or "Yeni toplam" (set). Add stores the active chain tip on or before the effective date plus the entered amount as the new total. It is refused when a later observation for that asset exists. On a date that already has an observation, add supersedes it with the automatic reason "Ekleme (+amount label)" unless the user gives a reason. The fingerprint records the intent.
- Merged into `main` as `5a3adee` and tagged `v0.13.0`, after hosted CI and ARM64 passed. The owner moves the Project card by hand.

## Owner acceptance

The owner accepted TASK-004B on 2026-12-20 after checking it on the loopback prototype, and authorized the commit to the task branch. The reviewed diff was committed as `305b56e`. The owner then approved DEC-045 for the Decision Log.
- Hosted CI and ARM64 run after the push.

## Known gaps

- Archiving does not yet change comparison coverage, because there are no snapshots (TASK-010). Totals simply leave the archived account out.
- A no-op rename (same name, current version) shows the success notice without writing.
- The opening observation is not labelled separately in the history.
- History values use the reporting currency with two decimals, which is the only setting the prototype accepts.
- SQLite has no row locks; the race tests run on PostgreSQL only.
