# TASK-029 review — Account-linked goal progress

Status: **Accepted by the owner on 2026-12-23 in the joint review under [DEC-053](../DECISION_LOG.md#dec-053-goal-placement-archived-links-and-joint-review); independent technical review Approve in round 1. Merged to `main` as `95b802f`; tagged `v0.24.0` after the CI and ARM64 container workflows passed on `c3826ac`, the last of the merges, which were pushed together.**

## Scope

- Task: [TASK-029](../planning/BACKLOG.md), planned `v0.24.0`, FR-018, FR-048 and NFR-008.
- Branch `feat/TASK-029-goal-progress`, baseline `32c7295`, on top of [TASK-011](TASK-011_REVIEW.md).
- Pipeline under DEC-053: Claude orchestrator; implementer Claude Opus subagent; reviewer a fresh read-only Claude Sonnet subagent.

## Change summary

| Area | Change |
|---|---|
| Links | A goal page lists the accounts with their values. Saving puts exactly the ticked set in place in one transaction. An account belongs to at most one active goal; one that is taken cannot be ticked and names the other goal. |
| Progress | Bar, percentage with one decimal, linked amount and remaining amount; an amount above the target has its own line. The percentage is cut, so 100.0 appears only when the target is reached. |
| Unknown and old values | A missing value is never counted as zero: the page says **Bilinen değerlerle**, or that the progress is unknown when nothing is known. Old prices show **Eski fiyat**. A sum above the supported limit gives no progress and no error page. |
| Archive | A linked account in the archive keeps its link, is listed as not counted and counts again after leaving the archive. It cannot be newly linked. |
| Closing | Closing a goal releases its accounts in the same transaction. |
| No effect on wealth | Totals, distribution, saved history points and account versions stay the same. Withdrawals are never blocked. |
| Schema | Migration 0014: table `GoalAccountLink` with one active link per account. On PostgreSQL composite foreign keys keep one owner, and rows are append-only except setting `released_at` once. |
| Records | DATA_MODEL, CURRENT_ARCHITECTURE, TC-016, TC-018, TC-071, BACKLOG, package version 0.24.0. |

No new dependency.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 755 passed. An earlier run had one failure in a TASK-007A recovery test, see Limitations. |
| Migration check, `git diff --check` | PASSED | The suite runs the migration check. 0014 also ran backward and forward on PostgreSQL. No whitespace errors. |
| Concurrency on PostgreSQL | PASSED | Two goals race for one account: one wins, the other gets a normal error. Closing against linking leaves no open link. |
| Backup and restore | PASSED | The recovery fixture now holds a goal with a linked account per owner, so the existing round trip covers both tables. |
| Mutations by the orchestrator | PASSED | 17 of 18 caught: closing, archive, unknown and old values, ownership, replay, stale versions, taken accounts, overflow, rounding, refused forms. The survivor changes nothing: it drops a second owner filter that the goal, the account and the foreign keys already enforce. |
| Browser check | PASSED | Signed in on the loopback prototype in Chromium with synthetic data and the price provider off. The goal pages at 320 and 1024 px in light and dark and at 375 px in dark, and the overview at 320 px dark and 375 px light: no sideways scrolling, no console errors. Releasing and linking an account, a withdrawal that lowers the progress, and an archived account that stops counting and counts again after unarchiving worked. |

No existing assertion changed. The route lists in `test_admin.py` gained one route.

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review | **Approve** with three Minor findings. A refused account form can leave its message below the first screen; TASK-013 fixes it in the same template. The data model row was missing and is in this change. With every linked account archived the goal shows 0 and the note that they are not counted; kept, because DEC-053 says so. |
| Whole batch | Independent review (Claude Opus) with TASK-013 | See [TASK-013](TASK-013_REVIEW.md); its fixes are in commit `00addb7`. |

## Limitations

- The database does not itself refuse an active link on a closed goal. The service locks do, and the race is tested.
- Linking raises the goal version, so an edit or close form opened earlier must be reopened.
- Archived accounts that are not linked to the goal are left out of the form.
- Found during this task, not caused by it: when a restore run by an operator without superuser rights is refused, removing the temporary database can fail if PostgreSQL's autovacuum is working in it. `DROP DATABASE ... WITH (FORCE)` may not stop that worker. The live database is not touched and the message names the database to drop by hand. It was reproduced on PostgreSQL 17 and makes `test_limited_operator_long_name_grants_and_settings_survive` fail on rare runs. It belongs to [TASK-007A](TASK-007A_REVIEW.md) and needs its own change.
