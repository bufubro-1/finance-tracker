# TASK-011 review — Goal lifecycle

Status: **Accepted by the owner on 2026-12-23 in the joint review under [DEC-053](../DECISION_LOG.md#dec-053-goal-placement-archived-links-and-joint-review); independent technical review Approve in round 2. Merged to `main` as `6c9499a`; tagged `v0.23.0` after the CI and ARM64 container workflows passed on `c3826ac`, the last of the merges, which were pushed together.**

## Scope

- Task: [TASK-011](../planning/BACKLOG.md), planned `v0.23.0`, FR-016.
- Branch `feat/TASK-011-goal-lifecycle`, baseline `917cab2`, on top of `chore/faster-tests` (`17b2f69`, `092fe39`).
- Pipeline under DEC-053: Claude orchestrator; implementer Claude Opus subagent; reviewers fresh read-only Claude Sonnet subagents.

## Change summary

| Area | Change |
|---|---|
| Goals | Name, exact positive target in the reporting currency and a target date. Create, edit and close follow the recurring-flow rules: a repeated submission makes one goal, a stale form changes nothing, another owner gets 404. Closing is final. |
| Account first | A goal needs an existing account, archived ones included, because the first account locks the reporting currency. Without one, **Hedefler** asks for an account. |
| Deadline | A past date is accepted and labelled **Süresi geçti**, by the owner's local day. |
| Pages | `/hedefler/`, `/hedefler/ekle/`, `/hedefler/<id>/` and `/hedefler/<id>/kapat/`. Genel Bakış lists the active goals and links to the page. The navigation keeps four items. |
| Schema | Migration 0013: table `Goal` with range, version and uniqueness constraints. On PostgreSQL a trigger refuses deletion, keeps the identity columns and freezes a closed goal. Reversing it drops the goals only. |
| Shared code | The amount check that two forms had as identical copies became one helper; flow and goal names share one cleaning function. Messages are unchanged. Long words wrap in every page heading. |
| Records | DEC-053, BR-020, DATA_MODEL, CURRENT_ARCHITECTURE, MVP content, TC-016, BACKLOG, package version 0.23.0. |

No new dependency.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 720 passed after the last code change. |
| Migration check, `git diff --check` | PASSED | The suite runs the migration check. 0013 also ran backward and forward on SQLite and PostgreSQL. No whitespace errors. |
| Mutations by the orchestrator | PASSED | 11 of 12 caught: overdue boundary, replay, ownership, stale versions, closed goals, lost create race, trigger. The survivor removed the posting of due flows from Hedefler, which shows no balance yet; TASK-029 adds that test. |
| Browser check | PASSED | Signed in on the loopback prototype in Chromium with synthetic data and the price provider off. The goal pages at 320 and 1024 px in light and dark and at 375 px in dark, and the overview at 320 px dark and 375 px light: no sideways scrolling, no console errors. Creating a goal through the form, a refused `10.000,50` that keeps the entries, and closing a goal worked. |

The only existing test that changed is the route list in `test_admin.py`, which gained the four routes.

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review | **Request changes**: repeating a close from an older tab gave an error, unlike recurring flows. Two Minor findings: a closed goal hid the error of a stale edit form, and one test checked the wrong goal. |
| 2 | Independent re-review | **Approve.** All three fixed, no new finding. Left: a hand-made close request without a version shows a closed goal without a message; no page sends one. |
| Whole batch | Independent review (Claude Opus) with TASK-013 | See [TASK-013](TASK-013_REVIEW.md); its fixes are in commit `00addb7`. |

## Limitations

- A closed goal cannot be reopened, and a goal cannot be deleted.
- Two goals may have the same name.
