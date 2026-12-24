# TASK-033 review — Generic reminder email

Status: **Accepted by the owner on 2026-12-24 in the joint review under [DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification); independent technical review Approve in round 2. Merged to `main` as `92f2d5a`; `v0.31.0` marks `1263929`, the last merge of the batch, after the CI and ARM64 container workflows passed on it. No real email was sent. The owner did not try the email in the review; the orchestrator's trial with a file instead of a mail server is the evidence.**

## Scope

- Task: [TASK-033](../planning/BACKLOG.md), planned `v0.31.0`, FR-042, NFR-003, NFR-010 and BR-022.
- Branch `feat/TASK-033-reminder-email`, baseline `8e5a418`, on top of [TASK-032](TASK-032_REVIEW.md).
- Pipeline under DEC-056: Claude orchestrator; implementer Claude Opus subagent; reviewer a fresh read-only Claude Sonnet subagent.

## Change summary

| Area | Change |
|---|---|
| Sending | `run_scheduled_jobs` makes all reports first and then sends the reminders that are due: 3 days before the next report, at the same local time, never once that report is due or exists. |
| Off by default | `REMINDER_EMAIL_FROM` is blank, so nothing is claimed, stored or sent, and the Raporlar page says so. No mail server, account or environment variable was added. |
| Content | Plain text with a fixed subject, a fixed body and a link to the Raporlar page behind the sign-in. No name, amount, date, id or token. |
| Recipient | The address of the User at the time of sending. It must be verified, and the User active and no Admin. All this is read again after the connection is open. The address is not stored in the job row or a log. |
| Once only | One reminder per User and month. The claim is committed before the send, and the send runs outside a transaction. Two parallel runs send one email. |
| Failures | A certain failure is tried again by later runs, at most 3 times in all. An unclear result, or a process that died during the send, is final, is not repeated and is shown on the page. |
| Waiting time | `EMAIL_TIMEOUT` is 15 seconds. It also applies to password reset mail. |
| Schema | Migration 0018: the job table also holds reminders, with attempts and the time of the last one. Checks tie each kind to its statuses. There is no separate delivery table. |
| Other pages | The Admin health page counts reminders that failed, also those that may be tried again, or have an unclear result. The job file of the export has two more columns. |
| Raporlar | The page now skips every month whose automatic report has a result when it names the next report, not only a failed one. |
| Records | DATA_MODEL, CURRENT_ARCHITECTURE, SETUP, TC-045, TC-046, TC-063, TC-064, TC-066, BACKLOG, package version 0.31.0. |

No new dependency.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 926 passed on the final code; 901 before the task. |
| Migration check, `git diff --check` | PASSED | The suite runs the migration check. 0018 also ran backward and forward on PostgreSQL with a report row present. No whitespace errors. |
| Failure classes | PASSED | Fake backends: connection timeout, refused sign-in, refused sender and recipient, 4xx and 5xx answers, timeout, lost connection and unreadable answers after the hand-over, error while closing. |
| Concurrency on PostgreSQL | PASSED | Two runs that meet at the first claim, and again at the retry, send one email. No transaction is open during the connection and the send. |
| Backup and restore | PASSED | A backup from before the reminder is restored and resumed; the old reminder does not go out again. |
| Mutations | PASSED | The implementer reports 29 of 29 caught. Of 10 others by the orchestrator 9 were caught. The tenth wrote the error text to a logger; the log formatter drops message texts, which an earlier test proves. |
| Trial | PASSED | Signed in on a loopback copy with synthetic data and mail written to files: the real command wrote one email, a second run none. The file was read. |
| Browser check | PASSED | The panel at 320 and 1280 px in light by the orchestrator, and in dark with an unclear result by the implementer; no sideways scrolling. |

Existing assertions changed only because the table grew: the exact columns of a job in `test_exports.py`, and the raw insert in `test_postgres.py` names the new column.

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review | **Changes requested**, for one Important finding: an answer of the mail server that arrived cut off or unreadable after the whole message counted as a certain failure, so the User could get the email two or three times. Three Minor: the page also promised a reminder when none would come, the time limit works per step and not per email, and nothing spaces the attempts. The first two were fixed; the last two are limitations below. |
| 2 | Independent review of the fixes | **Approve**. |

## Limitations

- No real mail server was used. Before the first live send, OQ-009 chooses the provider, domain and sender. Then check the `Message-ID` header as well: like password reset mail it contains the host name of the server.
- Nothing starts the command before TASK-020, as for the reports.
- The page states the rule of 3 days also when the next report gets no reminder, for example because the schedule was turned on inside the 3 days.
- Emails are sent one after another. A mail server that never answers costs up to 15 seconds per step and User, and one that answers in tiny pieces can take longer. The reports of that run are made before, but TASK-020 should decide what the timer does with a run that takes long.
- The notice of an unclear or failed email leaves the page when the report is due or the schedule is turned off. BR-022 names no time; the owner accepted this on 2026-12-24. The export and the Admin count keep it.
- Only the number of attempts is limited, as decided. With a run every few minutes a short outage of the mail server uses all three. The page then says that the email could not be sent. A pause between the attempts would need an owner decision.
- Reversing migration 0018 deletes the reminder rows. A reminder that is still due after migrating forward again would go out a second time.
