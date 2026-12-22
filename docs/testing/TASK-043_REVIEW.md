# TASK-043 review — In-app notifications

Status: **Accepted by the owner on 2026-12-22 in the joint review under DEC-049; independent review Approve in round 2. Merged to `main` as `ac4edfd`; tagged `v0.18.0` after the CI and ARM64 container workflows passed on `d489da1`, as recorded in [DEC-050](../DECISION_LOG.md#dec-050-temporary-audit-exception-for-pillow).**

## Scope

- Task: [TASK-043](../planning/BACKLOG.md), planned `v0.18.0`, under [DEC-041](../DECISION_LOG.md#dec-041-automatic-recurring-flows-and-notifications) and DEC-049.
- Branch `feat/TASK-043-notifications`, baseline `86a4a19` (tip of [TASK-042](TASK-042_REVIEW.md)).
- Pipeline (DEC-046): Claude orchestrator; implementer Gemini Neon High; reviewer Gemini Hydrogen High in fresh read-only runs, a different model because the work touches ownership and the balance-writing transaction.

## Change summary

| Area | Change |
|---|---|
| Schema | Migration 0009 adds `Notification`: owner, kind, one occurrence, created and read times. PostgreSQL adds a same-owner foreign key, a check that the kind matches the occurrence, and rows whose only change is `read_at`, once. |
| Creation | `resolve_due_occurrences` writes the notification in the transaction that stores the occurrence. Undo writes none; the row then shows "Geri alındı". |
| Page | `/bildirimler/` posts due flows first, then lists 50 per page, newest first, with the flow's name, amount and result as they were. Marking one or all as read uses POST. Marking all stops at the newest row the page showed, so a later one stays unread. |
| Navigation | Fourth User item with an unread count, also given as text for screen readers. The count is read only when that navigation renders, so signed-out and Admin pages never query it. A database lock hides the count instead of failing the page. |
| Tests | New `tests/django/test_notifications.py`; PostgreSQL integrity, concurrency and migration test; the Admin and shell tests cover the new routes and the fourth item. |
| Records | DATA_MODEL, CURRENT_ARCHITECTURE, BACKLOG status, TC-077, package version 0.18.0. |

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 501 passed. The first run had one failure in the new PostgreSQL test, which used an occurrence that already had a notification; fix round 1 corrected the test. |
| `makemigrations --check --dry-run` | PASSED | No changes detected. Migration 0009 reversed and reapplied on SQLite and PostgreSQL. |
| `git diff --check` | PASSED | Clean. |
| Mutations | PASSED | Orchestrator: 19. Two first survived and got tests in fix round 1; all are now caught. |
| Browser check | See TASK-008A | One end-to-end check runs on the last branch of the chain, which contains this task. |

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| Orchestrator | Claude | Four findings fixed: the PostgreSQL test fixture, a database lock on the count that failed every page, a silent busy error when marking as read, and tests for two surviving mutations. |
| 1 | Independent review (Hydrogen High, fresh run) | Verdict: **Approve** with three Low findings. Accepted: the list now sorts by insertion order so "mark all" matches the page, and tests cover the time zone, page 2, page clamping and invalid ids. Rejected: a busy message when the list query itself is locked, because every read page behaves the same way. |
| 2 | Independent review of the fixes (Hydrogen High, fresh run) | Verdict: **Approve**, no findings. |

A restart on 2026-12-22 cleared `/tmp` before the first commit. The change was rebuilt from the logged edits of the implementer runs. The first round matched the diff saved the day before, and the full suite, mutations and review round 2 ran on the rebuilt files.

## Limitations

- Occurrences stored before migration 0009 have no notification.
- Pages that do not post due flows show the last known count until a page that does is opened.
