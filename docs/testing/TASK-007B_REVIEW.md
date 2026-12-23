# TASK-007B review — Owned export and expanded recovery

Status: **Accepted by the owner on 2026-12-23 in the joint review under [DEC-055](../DECISION_LOG.md#dec-055-profile-review-owned-export-monthly-report-and-the-sixth-section); independent technical review Approve in round 2. Merged to `main` as `ae9c27f`; `v0.28.0` marks `beeab03`, the last of the three merges, which were pushed together, after the CI and ARM64 container workflows passed on it.**

## Scope

- Task: [TASK-007B](../planning/BACKLOG.md), planned `v0.28.0`, FR-029, FR-030, FR-031 and NFR-011.
- Branch `feat/TASK-007B-owned-export`, baseline `6495eb6`, on top of [TASK-030](TASK-030_REVIEW.md).
- Pipeline under DEC-055: Claude orchestrator; implementer Claude Opus subagent; reviewers fresh read-only Claude Sonnet subagents.

## Change summary

| Area | Change |
|---|---|
| Download | The Profil page offers one ZIP with 15 CSV files: settings, accounts, balances, assets, quantities, prices, movements, recurring flows and their results, goals, goal links, profile, history points and their lines, and interval confirmations. Replaced and undone rows are included with their state. |
| Exact values | Amounts and quantities are written in full with a decimal point and no thousands separator. An unknown value is an empty cell. |
| Safe text | Text that a spreadsheet could run as a formula gets a leading `'`, also after a semicolon or a line break inside the text, because a Turkish Excel splits a file on semicolons. |
| Left out | E-mail address, password, sessions, replay keys and fingerprints, digests, notifications. A test fails when a new model or field is neither exported nor listed as left out. |
| One state | `coherent_read()` holds the read transaction that `capture_snapshots` used, unchanged. The whole archive is read in one. Due recurring flows are posted first; a busy database gives an error on the page and no file. |
| Recovery | The rehearsal now also covers goals and links, profiles, history, a suspended User and an Admin key. `recovery.py` needed no change. |
| Records | SETUP, CURRENT_ARCHITECTURE, TC-030, TC-031, TC-046, TC-058, TC-068, BACKLOG, package version 0.28.0. |

No schema change and no new dependency.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 810 passed; 794 before the task. |
| Migration check, `git diff --check` | PASSED | No model change; the suite runs the migration check. No whitespace errors. |
| One state on PostgreSQL | PASSED | A write committed between two reads of the export does not appear in it. The same test fails with READ COMMITTED. |
| Recovery rehearsal on PostgreSQL | PASSED | Back up, change everything, restore: the export of both seeded Users equals the one before the backup, the old session is dead, the suspended User is suspended again, and neither a recurring flow nor a price round is processed twice. |
| Recovery time | MEASURED | On the development computer: backup 1.2 s and restore 2.0 s with 226 rows, 1.9 s and 3.7 s with 100,226 rows. Not measured on a Raspberry Pi; the target stays open. |
| Formula text in a spreadsheet | PASSED | LibreOffice 26.2 with formula evaluation on, split at commas and at semicolons: 13 test names gave formula cells without the protection and none with it. |
| Browser check | PASSED | Same copy: the ZIP came with its file name and `no-store`. The total and the values of all accounts in the files equal those on the screen. |
| Mutations by the orchestrator | PASSED | 9 of 12 caught at first. Two test gaps are closed in the fix round; the third changes nothing. |

No existing assertion was weakened. `test_admin.py` gained one route.

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review | **Fixes required.** One Important finding: a name such as `x;=1+1` could still become a formula when a Turkish Excel opens the file by double click. One Minor: the yes/no cells were not tested. Both fixed. |
| 2 | Independent review of the fixes | **Approve**. It read back 111,111 generated texts split at semicolons without finding a formula cell, and corrected four sentences in SETUP and this record. |
| Whole batch | Independent review (Claude Opus) with TASK-030 and TASK-031 | One Important finding in the export: a day without any known value had the total `0.00` instead of an empty cell, and the test hid it. Fixed and approved; see the [TASK-031 record](TASK-031_REVIEW.md#review-rounds). |

## Limitations

- UC-016 also speaks of choosing groups and a period. The approved plan has one complete ZIP without a choice. On 2026-12-23 the owner decided to add the choice later, as [TASK-046](../planning/BACKLOG.md#task-046--choice-of-groups-and-period-in-the-export).
- The files were not opened in Excel.
- "Paused jobs" is shown only by recurring flows and price rounds. No outbound job exists before TASK-032 and TASK-033.
- The archive is built in memory, which suits one person's records; a very large history was not measured.
- Commit `ebe92ec` alone still writes `0.00` for the total of a day without any known value. The fix is in the last commit of the [TASK-031](TASK-031_REVIEW.md) branch, so the three tasks belong in one integration.
- Older than this batch and unchanged by it: an operator without superuser rights cannot tell PostgreSQL's autovacuum from another session, so a restore can be refused with "Another session is still connected". The check runs before anything is created or changed. This is the likely cause of one failure of `test_limited_operator_long_name_grants_and_settings_survive` in a full run; the test then passed three times alone and in the next full run. The [TASK-029 record](TASK-029_REVIEW.md#limitations) names a second effect of the same cause.
