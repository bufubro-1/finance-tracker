# TASK-032 review — Monthly reporting scheduler

Status: **Accepted by the owner on 2026-12-24 in the joint review under [DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification); independent technical review Approve in round 2. Merged to `main` as `8246319`; `v0.30.0` marks `1263929`, the last merge of the batch, after the CI and ARM64 container workflows passed on it.**

## Scope

- Task: [TASK-032](../planning/BACKLOG.md), planned `v0.30.0`, FR-041, FR-043 and BR-022.
- Branch `feat/TASK-032-report-scheduler`, baseline `0478778`; the decision record is `813710d`.
- Pipeline under DEC-056: Claude orchestrator; implementer Claude Opus subagent; reviewer a fresh read-only Claude Sonnet subagent.

## Change summary

| Area | Change |
|---|---|
| Schedule | **Otomatik rapor** on the Raporlar page: on or off, a day from 1 to 28 and a time. Off by default. The time zone stays the one of the User's settings. The page names the next report, a pause and a month that could not be made. |
| Command | `run_scheduled_jobs` makes every report that is due, each User on their own, and prints counts only. A second or parallel run adds nothing. An unexpected error leaves the others alone, gives a non-zero exit code and is tried again by the next run. |
| Missed times | Only the latest missed report is made, for the month before its due date. Turning the schedule on or changing it never makes a report for a time that has passed. A report made by hand satisfies the month without a new revision. |
| Local time | Two pure functions in `finance_rules.py`. A repeated hour uses the first pass; a skipped one uses the first valid moment. |
| Restore | A restore and an undo pause every schedule. `run_scheduled_jobs --resume` ends the pause; what fell due before that moment is not made up for. |
| Schema | Migration 0017: tables `ReportSchedule` and `JobOccurrence`, one job row per User, kind and month. On PostgreSQL a composite foreign key keeps the User and the month of the report. `MonthlyReport` is unchanged. |
| Other pages | Two more CSV files in the export, 18 in all. The Admin health page shows counts of schedules, pauses and failures instead of a fixed text. |
| Records | DEC-056, SRS BR-022, NFR-007 and NFR-010, UC-027, RTM, MVP, ARCHITECTURE, DATA_MODEL, CURRENT_ARCHITECTURE, SETUP, TC-030, TC-042, TC-046, TC-058, TC-063, TC-073, BACKLOG, package version 0.30.0. |

No new dependency.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 901 passed on the final code; 846 before the task, one of them only with the usual file mask (`umask 022`). |
| Migration check, `git diff --check` | PASSED | The suite runs the migration check. 0017 also ran backward and forward on PostgreSQL. No whitespace errors. |
| Concurrency | PASSED | Two parallel runs on PostgreSQL leave one report and one job row. |
| Backup and restore | PASSED | Schedules come back with their values and are paused with the time of the restore; after `--resume` no old report is made. |
| Mutations by the orchestrator | PASSED | 10 of 10 caught. The reviewer found an eleventh that was not caught, the month taken from the UTC date; a test now catches it. |
| Browser check | PASSED | Signed in on a loopback copy with synthetic data: 1280 px in light and dark and 320 px in light, a saved and a refused form, no sideways scrolling, no console errors with the styles loaded. The real command made one due report, and a second run changed nothing. |

Existing assertions changed only because the behavior grew: the file count and the id columns in `test_exports.py`, the route lists in `test_admin.py`, and in `test_recovery.py` the schedule table, which a restore now changes on purpose; every schedule field and the pause time are compared instead.

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review | **Changes requested**, for one Important test gap: no test failed when the report month came from the UTC date. Three Minor: the page could promise a month whose result was already final, one assertion could not fail, and the list of saved reports took half a row on wide screens. The orchestrator added a fifth: the failure notice stayed after the User had made that report by hand. All fixed. |
| 2 | Independent review of the fixes | **Approve** for the four findings of the review. The orchestrator checked the fifth fix and its test. |
| Batch | Independent review of all three tasks | **Changes requested.** For this task one Important finding: an automatic report also saved the history point of its day, with an old or missing price, and a past point cannot be corrected. A scheduled report now saves no history point; the next visit saves the points that are due. Two Minor: a clock that stepped back during a run could end the month as failed, and the Admin health page counted schedules that cannot run as active. All fixed with commits of TASK-019; the [TASK-019 review](TASK-019_REVIEW.md#review-rounds) has the re-review. |

## Limitations

- Nothing starts the command yet. The host timer comes with TASK-020; until then the page names a next report that only a manual start of the command makes.
- The command does not fetch prices, because prices are fetched only when a page opens ([DEC-052](../DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp)). A User who stays away for long gets a report with warnings about old or missing prices. Such a report saves no history point. If better prices arrive with the next visit, the point of that month end can show another total than the report, which keeps its warning. With a price of at most seven days the two were equal in a trial.
- If the User changes the schedule between a due time and the next run of the command, the automatic report of that month is left out. The button still makes it.
- A suspended User who becomes active again gets the latest missed report at the next run, and a reminder if one is due. DEC-056 named only a stopped server; the owner accepted this on 2026-12-24.
- The User cannot choose a time zone (UC-027).
- An unexpected error is reported only as a count, without a cause, so that no private text reaches a log.
