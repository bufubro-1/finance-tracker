# TASK-031 review — Saved private monthly reports

Status: **Accepted by the owner on 2026-12-23 in the joint review under [DEC-055](../DECISION_LOG.md#dec-055-profile-review-owned-export-monthly-report-and-the-sixth-section); independent technical review Approve in round 2. Merged to `main` as `beeab03`; `v0.29.0` marks `beeab03`, the last of the three merges, which were pushed together, after the CI and ARM64 container workflows passed on it.**

## Scope

- Task: [TASK-031](../planning/BACKLOG.md), planned `v0.29.0`, FR-043, FR-044 and FR-050.
- Branch `feat/TASK-031-monthly-reports`, baseline `5e4a977`, on top of [TASK-007B](TASK-007B_REVIEW.md).
- Pipeline under DEC-055: Claude orchestrator; implementer Claude Opus subagent; reviewers fresh read-only Claude Sonnet subagents.

## Change summary

| Area | Change |
|---|---|
| Making a report | A button on the new **Raporlar** page saves the report of the previous local month. Pressing it again on purpose adds a revision; a double click or a second tab returns the existing one. A page opened before the month changed is refused. |
| Content | Month-end value per account with its quantity, price and dates; recorded movements of the month with money in, money out and net; active goals at the time of generation, the most complete one first and the others folded; warnings. |
| Missing data | A report is made without fresh data, prices or a profile. Unknown values and totals say so and are never zero. Warnings name the accounts with a missing balance, a missing or old price or a value above the limit. |
| Relation to Geçmiş | The value is computed from the current records, so a report exists although the point of that day still waits for a price. The saved point is linked, and a warning says when it was made from other records. |
| Unchanging | The page is drawn from the saved row. Later changes to accounts, goals, prices or the time zone do not change it; only the list of revisions is live. |
| Schema | Migration 0016: table `MonthlyReport`. On PostgreSQL composite foreign keys keep the owner, the month of a chain and the date of the linked point, and rows cannot be changed or deleted. |
| Sixth section | Raporlar in the top bar and on the main screen after Geçmiş. Phones show the cards two by two. From 992 to 1199 px the bar items are narrower, and the arrows on the cards appear from 1560 px on. |
| Shared code | The read part of `recorded_accounts` is a function of its own, so that goals are read in the same transaction as the rest. `raporlar.csv` joins the export. |
| Records | DATA_MODEL, CURRENT_ARCHITECTURE, TC-058, TC-062, TC-066, TC-069, TC-072, BACKLOG, the browser checks of the TASK-030 and TASK-007B records, package version 0.29.0. |

No new dependency.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 845 passed after the last fix; 810 before the task. One earlier run of the same code had one failure with an older cause, described in the [TASK-007B record](TASK-007B_REVIEW.md#limitations). |
| Migration check, `git diff --check` | PASSED | The suite runs the migration check. 0016 also ran backward and forward on PostgreSQL. No whitespace errors. |
| One state on PostgreSQL | PASSED | A price corrected by another session while the report is being read does not appear in it. |
| Concurrency | PASSED | Two first requests on PostgreSQL leave one root. In the browser, two requests sent at once on SQLite gave one revision. |
| Backup and restore | PASSED | The recovery fixture now holds a report per owner. |
| Mutations by the orchestrator | PASSED | 13 of 15 caught at first; the two test gaps are closed in the fix round. |
| Browser check | PASSED | Signed in on a loopback copy with synthetic data and the price provider off. Main screen, list and report at 320 px in dark and at 500, 992, 1280 and 1600×900 px in light and dark: no sideways scrolling, the menu fits, and both distribution charts end at 811 px of 900. No console errors. The month-end sum was checked by hand, and the first revision stayed the same after a second one. |
| Export | PASSED | `raporlar.csv` gave no formula cell in LibreOffice, split at commas and at semicolons. |

No existing assertion was weakened. Some changed because there is a sixth section, one more export file and three more routes: the route lists in `test_admin.py`, the navigation in `test_design_shell.py`, the cards in `test_overview.py`, and the file count in `test_exports.py`. The counts in `test_recovery.py` grew because the fixture now holds reports.

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review | **Approve** with one Minor finding: the list could fail if the first report of a month was saved between its two reads. Fixed. |
| 2 | Independent review of the fixes | **Approve**. Three wording corrections in the records. |
| Whole batch | Independent review (Claude Opus) with TASK-030 and TASK-007B | **Changes requested.** One Important finding: `gecmis_noktalari.csv` showed the total of a day without any known value as `0.00`. Two Minor: the report list did not mark a partial total, and the download texts did not name the reports. All fixed in one round. |
| Whole batch, fixes | Independent review of the fixes | **Approve**. |

## Owner's review

On 2026-12-23 the owner tried the three tasks and asked for three changes, recorded in [DEC-055](../DECISION_LOG.md#dec-055-profile-review-owned-export-monthly-report-and-the-sixth-section):

| Change | Result |
|---|---|
| Profil | No separate button to confirm unchanged estimates; saving the form is the review. |
| Goals in a report | The most complete goal is shown and the others open below it. Order: percentage from high to low, then goals without a known percentage, then overdue goals in the same order. Equal percentages keep the nearer date first. A reached goal is not overdue. The order is made when the page is drawn, so it applies to saved reports too. |
| Profile in a report | New reports neither store nor show the estimates or a warning about them. A report made before the change keeps its saved warning sentence, and the page no longer shows its estimates. **Sürümler** takes the free place beside the goals. |

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 846 passed on the final code. |
| Browser check | PASSED | Headless Firefox on a loopback copy with synthetic data and the price provider off, in dark at 1280 and 500 px and in light at 1280 px: one goal at first and six after opening, in the expected order; the opener is 44 px high; no sideways scrolling at 500 px, and no element of the report or the profile wider than a page body narrowed to 320 px. A new report has no profile text. Saving the unchanged form removed the reminder. |
| Independent review | APPROVED | Fresh read-only Claude Sonnet subagent; the orchestrator made the change. Three Minor findings, all fixed: no test held a goal at 0 % against one without a percentage, one unused import in a test, and DEC-055 did not name every text that still mentions the profile. These fixes were not reviewed again. |

Assertions on the button, on the profile part of a report and on its two warnings were removed or changed because the behavior was withdrawn: in `test_profile.py`, `test_reports.py`, `test_exports.py`, the route lists of `test_admin.py` and the profile race in `test_postgres.py`.

## Limitations

- No schedule and no email: TASK-032 and TASK-033 add them. A month without a report cannot be made up for after the next month has passed.
- The report does not compute the change between two dates; it links to the comparison on Geçmiş.
- Movements are those recorded in the application. The page says that the month may have had more.
- A very long month can exceed the size of one Excel cell in `raporlar.csv`; the file itself is complete.
