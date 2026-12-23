# TASK-013 review — Indicative saving projections

Status: **Accepted by the owner on 2026-12-23 in the joint review under [DEC-053](../DECISION_LOG.md#dec-053-goal-placement-archived-links-and-joint-review); independent technical review Approve in round 1. Merged to `main` as `5a18290`; tagged `v0.25.0` after the CI and ARM64 container workflows passed on `c3826ac`, the last of the merges, which were pushed together.**

## Scope

- Task: [TASK-013](../planning/BACKLOG.md), planned `v0.25.0`, FR-019.
- Branch `feat/TASK-013-saving-projections`, baseline `ef64bc8`, on top of [TASK-029](TASK-029_REVIEW.md).
- Pipeline under DEC-053: Claude orchestrator; implementer Claude Opus subagent; reviewer a fresh read-only Claude Sonnet subagent.

## Change summary

| Area | Change |
|---|---|
| Suggestion | A goal with linked accounts shows **Aylık önerilen birikim** and the number of months, on Genel Bakış, Hedefler and the goal page. The amount is the remaining value divided by the months including this one and the deadline month, rounded up to the minor unit. The rule is the one accepted with [TASK-002](TASK-002_REVIEW.md). |
| Meaning | A sentence says that the figure is only indicative and ignores income and investment returns. |
| Reached | **Hedefe ulaşıldı** without an amount. A reached goal is not called overdue, also after its date. |
| Overdue | **Süresi geçti** with the remaining amount and no monthly figure. |
| Qualified | Missing values and old prices each have their own note. |
| No suggestion | Without linked accounts, when no value is known, above the supported limit, and for closed goals. |
| Forms | A refused account, edit or close form now leads to its message without JavaScript, and the saved message stands above the progress. |
| Progress bar | The bar of TASK-029 has its own track and value colors, because Firefox drew an empty bar in the dark theme as if it were full. |
| Records | CURRENT_ARCHITECTURE, TC-019, BACKLOG, package version 0.25.0. |

No schema change and no new dependency. Nothing is stored; the figure is computed when a page is read.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 761 passed, again after the fix wave. |
| Migration check, `git diff --check` | PASSED | No model change; the suite runs the migration check. No whitespace errors. |
| Mutations by the orchestrator | PASSED | 9 of 9 caught: reached goals, remaining amount, local day, rounding, both notes, the indicative sentence, overdue goals and the form fragment. |
| Browser check | PASSED | Signed in on the loopback prototype in Chromium with synthetic data and the price provider off. The goal pages at 320 and 1024 px in light and dark and at 375 px in dark, and the overview at 320 px dark and 375 px light: no sideways scrolling, no console errors. Reached, running, overdue, incomplete and unlinked goals showed their texts, and a refused edit opened at its message. The progress bar was also rendered in headless Firefox in both themes. |

No existing assertion changed.

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review | **Approve** with Minor findings, listed under Limitations. |
| Whole batch | Independent review (Claude Opus) of TASK-011, TASK-029 and TASK-013 | **Request changes**, small. Fixed: the empty bar in Firefox, the hidden message of a refused edit form, and three outdated cases in the test plan. It found no defect in money, ownership, locking, replay or migrations, and it reported no deadlock in its own stress runs on PostgreSQL with 9 and 13 threads. |
| Fix wave | Independent re-review | **Approve.** All findings fixed, no new one. |

## Limitations

- When the linked amounts together pass the supported limit, the progress is unknown and a late goal keeps **Süresi geçti**, although it is reached.
- The rule reports whether its input was complete, but the pages read the two reasons directly, and no test checks that flag.
