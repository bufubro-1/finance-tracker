# TASK-042 review — Automatic recurring flows

Status: **Accepted by the owner on 2026-12-22 in the joint review under DEC-049; independent review Approve in round 2. Merged to `main` as `b81b499`; tagged `v0.17.0` after the CI and ARM64 container workflows passed on `d489da1`, as recorded in [DEC-050](../DECISION_LOG.md#dec-050-temporary-audit-exception-for-pillow).**

## Scope

- Task: [TASK-042](../planning/BACKLOG.md), planned `v0.17.0`, under [DEC-041](../DECISION_LOG.md#dec-041-automatic-recurring-flows-and-notifications), [DEC-047](../DECISION_LOG.md#dec-047-movement-annotations-money-flow-correction-and-owner-timezone), [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup) and DEC-049.
- Branch `feat/TASK-042-recurring-flows`, baseline `1979868` (`v0.16.0`).
- Pipeline (DEC-046): Claude orchestrator; implementer Gemini Neon High; reviewer Gemini Hydrogen High in fresh read-only runs, a different model because the work writes balances.

## Change summary

| Area | Change |
|---|---|
| Schema | Migration 0008 adds `origin` (owner, derived, automatic) to balance and holding observations, `RecurringFlow` and `RecurringOccurrence`. PostgreSQL adds same-owner foreign keys, a schedule and movement check on insert, and one-way posted-to-undone rows that cannot be deleted. |
| Dates | `finance_rules.recurring_due_dates` lists weekly or monthly (day 1 to 28) dates in an open-closed range. |
| Posting | `resolve_due_occurrences` runs before balances, history, contributions and every balance write. It locks the account, reads the state again and posts each due date once, oldest first and additions before withdrawals. Each posting is one batch with the observation, movement and occurrence. |
| Failures | Unknown value, an owner balance on or after the due date, a later record, too large a withdrawal, overflow and a key conflict are stored as failed without any balance change and are not retried. A database lock is never stored as a failure. |
| Undo | Geri al also marks the occurrence undone. When the owner recorded a later balance, only the movement is withdrawn. |
| UI | The account page lists, adds, edits and stops flows, marks automatic entries and shows the ones that failed with a reason. Cards keep the date of the owner's last own entry and show the automatic date separately. |
| Tests | New `tests/django/test_recurring.py`; PostgreSQL concurrency, archive race, integrity and migration tests; `tests/django/test_admin.py` covers the new routes. |
| Records | DEC-049, DATA_MODEL, CURRENT_ARCHITECTURE, MVP content, BACKLOG status, TC-076, package version 0.17.0. |

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 495 passed. The first run had one failure: the insert trigger spoke before the same-owner batch foreign key. Fix round 1 corrected it. |
| `makemigrations --check --dry-run` | PASSED | No changes detected (implementer run). Migration 0008 reversed and reapplied on SQLite and PostgreSQL. |
| `git diff --check` | PASSED | Clean. |
| Mutations | PASSED | Orchestrator: 19. Three first survived and got tests in fix round 2; all are now caught. Implementer: 27 more, all caught. |
| Browser check | See TASK-008A | One end-to-end check runs on the last branch of the chain, which contains this task. |

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| Orchestrator 1 | Claude | Four findings fixed: the PostgreSQL trigger order, the error order of manual money flow, one failure type shared by posting and undo, and one name rule and weekday list. |
| Orchestrator 2 | Claude | Three surviving mutations got tests: undo resolving due dates first, an earlier-dated owner balance not blocking undo, and history as the first read. |
| 1 | Independent review (Hydrogen High, fresh run) | Verdict: **Approve**, no defects in production code. Seven test gaps accepted and filled; production code unchanged. Two earlier attempts ended without a report because `git` cannot reach the main repository from the reviewer sandbox; the diff was then supplied as a file. |
| 2 | Independent review of the added tests (Hydrogen High, fresh run) | Verdict: **Approve**, no findings. |

## Limitations

- The snapshot step of TC-076 waits for TASK-010.
- If the owner corrects a balance on the due date itself, the correction withdraws the automatic movement as DEC-047 requires, while the occurrence still reads posted. No screen offers that correction today.
- Dates are resolved when the owner opens the application; nothing runs in the background (DEC-041).
