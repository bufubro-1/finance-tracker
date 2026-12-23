# TASK-030 review — Optional profile and review dates

Status: **Accepted by the owner on 2026-12-23 in the joint review under [DEC-055](../DECISION_LOG.md#dec-055-profile-review-owned-export-monthly-report-and-the-sixth-section); independent technical review Approve in round 2. Merged to `main` as `f445113`; `v0.27.0` marks `beeab03`, the last of the three merges, which were pushed together, after the CI and ARM64 container workflows passed on it.**

## Scope

- Task: [TASK-030](../planning/BACKLOG.md), planned `v0.27.0`, FR-040, FR-050, BR-013 and BR-021.
- Branch `feat/TASK-030-financial-profile`, baseline `d595b48`, on top of `main` at `fb95765`.
- Pipeline under DEC-055: Claude orchestrator; implementer Claude Opus subagent; reviewers fresh read-only Claude Sonnet subagents.

## Change summary

| Area | Change |
|---|---|
| Page | **Profil** opens from the top bar of every User page, not of Admin pages. It shows the estimated monthly income, expenses and surplus or deficit, and says that they are estimates and not savings or a balance. |
| Unknown and zero | An empty field is unknown and 0 is an estimate. The surplus needs both values; the page names the missing one. |
| Review date | Saving renews it, also with unchanged values. Opening the page never does. After more than 30 days in the owner's timezone the page asks for a review. |
| Repeated and old forms | A form sent twice changes nothing the second time. A form opened before another change is refused with a link to reopen it. |
| No effect elsewhere | Totals, distribution, goals, movements and history points stay the same, and every page works without a profile. |
| Schema | Migration 0015: table `FinancialProfile`, one row per owner, with range and version checks. |
| Top bar | The three controls are 44 px on every User page; before, only on the main screen. |
| Records | DEC-055, SRS BR-013 and FR-050 (30 days), DATA_MODEL, CURRENT_ARCHITECTURE, MVP, TC-062, TC-072, BACKLOG, package version 0.27.0. |

No new dependency.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 794 passed; 772 before the task. |
| Migration check, `git diff --check` | PASSED | The suite runs the migration check. 0015 also ran backward and forward on PostgreSQL. No whitespace errors. |
| Concurrency on PostgreSQL | PASSED | Two first saves leave one row. A second save waits for the row lock of the first. |
| Backup and restore | PASSED | The recovery fixture now holds a profile per owner. |
| Browser check | PASSED | Signed in on a loopback copy with synthetic data and the price provider off, at 320 px and 1280 px in dark: no sideways scrolling, 44 px controls, no console errors. Confirming renewed the date and removed the reminder. A refused amount stayed in its field and the page moved to the message. |
| Mutations by the orchestrator | PASSED | 9 of 11 caught at first. The other two, both in the prefilled form, are caught since the fix round. |

No existing assertion was weakened. The route lists in `test_admin.py`, the page lists in `test_design_shell.py` and the counts in `test_recovery.py` grew.

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review | **Approve** with three Minor findings: the prefilled form was not tested, the Profil link changed colour on hover unlike its neighbours, and with unsupported currency settings the page printed "None". All fixed. |
| 2 | Independent review of the fixes | **Approve**. |

## Owner's review

On 2026-12-23 the owner asked to remove the button **Bilgiler hâlâ doğru**, which renewed the review date without a save. Its route, form and service function are gone, with the tests that covered only them; the reminder now says to save the form as it is. The change is committed on the TASK-031 branch and its evidence is in the [TASK-031 record](TASK-031_REVIEW.md#owners-review). The rows above on confirming describe the version before it.

## Limitations

- The reminder to review appears on the Profil page only.
- An unsupported reporting currency can only come from outside the application. The page then hides the amounts and refuses changes.
