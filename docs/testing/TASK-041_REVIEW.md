# TASK-041 review — Account page and money flow

Status: **Accepted by the owner on 2026-12-20; independent review Ready in round 2. Feature commit `f30225e`, merged to `main` as `c92afbe`; CI and ARM64 container workflows passed; tagged `v0.16.0`.**

## Scope

- Task: [TASK-041](../planning/BACKLOG.md), planned `v0.16.0`, under [DEC-040](../DECISION_LOG.md#dec-040-account-money-flow-and-recurring-flows), [DEC-047](../DECISION_LOG.md#dec-047-movement-annotations-money-flow-correction-and-owner-timezone) (Geri al, owner timezone) and [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup).
- Branch `feat/TASK-041-account-money-flow`, baseline `a5f5d90` (`v0.15.0`).
- Pipeline (DEC-046): Claude orchestrator; implementer Gemini Neon High; reviewer Gemini Hydrogen High in fresh read-only runs, a different model because the work writes balances.
- Estimate: the moved scope (rename, archive, history, timezone) fitted the 8 h task; no re-estimate was needed.

## Change summary

| Area | Change |
|---|---|
| Schema | Migration 0007 adds `UserSettings.timezone`, default and database default `Europe/Istanbul`; no picker. |
| Dates | `owner_today` gives the owner's local date through `finance_rules.local_date`; it now sets the opening date, the future-date check of balance updates, Overview eligibility and money-flow dates instead of the UTC date. |
| Money flow | `record_money_flow` adds or withdraws in the account's unit (2 decimals for currencies, 8 for gold): one batch, one observation of the new value effective on the local date, and one contribution or withdrawal movement, after the account lock, replay check, archive check and version check. Unknown values, future-dated observations, negative or out-of-range results are rejected without writing. A same-date entry supersedes the day's value without withdrawing earlier movements. |
| Undo | `undo_money_flow` (Geri al) withdraws an active contribution or withdrawal once and saves the value without its amount, effective today; version-checked, replayable by key, refused when negative or already undone. |
| UI | `/accounts/<pk>/` account page: unit and current value, one amount field with **Para ekle** and **Para çek**, the Akış list newest first with one row per value and movement (Açılış, Para eklendi, Para çekildi, Geri alındı) and **Geri al** on active entries, plus rename and archive. `/accounts/<pk>/guncelle/` is removed; Hesaplar, Overview and post-create links point to the new page. |
| Tests | New `tests/django/test_money_flow.py`; PostgreSQL concurrency and migration tests; existing tests adapted to the new URL. |
| Records | BACKLOG status, TC-075, package version 0.16.0. |

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 460 passed; 461 after the orchestrator fix round; 464 after review round 1. |
| Full suite without PostgreSQL | PASSED | 435 passed, 25 skipped; 436 after the fix round; 439 passed, 25 skipped after review round 1. |
| `git diff --check` | PASSED | Clean. |
| Mutations | PASSED | Implementer 6 (negative result, unknown value, version, same-date movements kept, local date, undo once); orchestrator 8 (archive, movement kind, owner scope, undo kind, undo negative, undo version, undo direction, holding withdraw). The holding-withdraw mutation first survived; the fix round added its test, which now fails it. |
| Browser check (in-app browser, loopback, synthetic user) | PASSED | USD 1000.00 + 200.00 − 50.00 = 1,150.00 with entries newest first; a 3 g withdrawal from 2.5 g gold was refused with the input kept; adding 0.12345678 g and Geri al returned to 2.5 g and marked the entry undone; Hesaplar links open `/accounts/<pk>/`; the amount field has its label and help text. |

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| Orchestrator | Claude | Two findings fixed by the implementer: the holding-withdraw branch had no test; the Akış list showed "Düzeltildi" on values replaced the same day by a money-flow or undo entry. The Neden and Durum columns were removed; real corrections keep "Düzeltildi" in the service data. |
| 1 | Independent review (Hydrogen High, fresh run; the first attempt aborted without output and was rerun with stricter command limits) | Verdict: **Ready**, one Low finding accepted: undo on an archived account, undo on a later local day and the web undo error and stale paths had no tests. The implementer added three tests, showed each fails when its guard is broken, and changed no production code. |
| 2 | Independent review of the added tests (Hydrogen High, fresh run) | Verdict: **Ready**, no findings. The three tests guard their branches; no production code changed. |

## Limitations

- The timezone has no picker yet; every owner uses `Europe/Istanbul`.
- Revision with a typed reason has no screen any more (DEC-048); corrections use Geri al and a new entry.
- Recurring flows are TASK-042.
