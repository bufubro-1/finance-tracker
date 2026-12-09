# TASK-036 — Remember-me sign-in review

Status: **Implemented; independent review accepted (round 2). On 2026-12-09 the owner accepted the task and approved integration into `main` as `v0.7.1`.**

## Authorization and baseline

- Task: TASK-036 (issue #40) — remember-me sign-in under [DEC-036](../DECISION_LOG.md#dec-036-mvp-content-decisions) and [MVP content](../mvp/MVP.md).
- The owner authorized implementation, as relayed by the orchestrator session. The implementer did not stage, commit or push.
- Baseline: `93d94cc`. Branch `feat/TASK-036-remember-me`, worktree `/tmp/finance-tracker-task-036`.
- The BACKLOG status line and the project version belong to the orchestrator.

## Changes

- Settings: `SESSION_EXPIRE_AT_BROWSER_CLOSE = True`, `SESSION_COOKIE_AGE` 12 hours, `REMEMBER_SESSION_AGE` 30 days, `SESSION_SAVE_EVERY_REQUEST = True`. Neither `settings.py` nor `settings_release.py` overrides them.
- `PrototypeAuthenticationForm` gains an optional `remember` checkbox, "Beni hatırla". The sign-in template renders the checkbox before its label; CSS keeps it small and aligned.
- `RoleLoginView.form_valid`, User branch only: every sign-in calls `session.set_expiry(REMEMBER_SESSION_AGE)` when the box is checked and `set_expiry(None)` otherwise, because Django keeps the session when the same User signs in again and an earlier remembered lifetime would survive an unchecked sign-in (Red finding 1). The cookie then carries a 30-day max-age and each request renews it, so the limit is 30 days of inactivity.
- The Admin branch is unchanged. `start_pending` flushes the session, so an Admin session never carries the choice, even if `remember=on` is posted.
- Password change, suspension and `reset_admin_mfa` delete or invalidate sessions as before; remembered sessions use the same rows.

## Verification

| Check | Environment | Status | Outcome |
|---|---|---|---|
| `pytest tests/django -q` | Local Linux, SQLite | PASSED | 215 passed |
| New tests | Same | PASSED | Unchecked: cookie without max-age/expires, browser-close. Checked: 30-day max-age, renewal moves `expire_date`, idle past the limit redirects to sign-in, sign-out then cookie replay fails, password change and suspension end the session. Admin posting `remember=on`: browser-close session after the key step. Unchecked `expire_date` within 12 hours and renewed by a request; Admin `expire_date` at most 12 hours ahead |
| Full `python -m pytest -q` | Same | PASSED | 273 passed |
| Red finding 1 test step | Same | PASSED | Remembered sign-in, then unchecked sign-in on the same client: still signed in, no max-age/expires, browser-close. The step fails without the `set_expiry(None)` call |
| Browser close behavior | — | NOT RUN | Verified through cookie attributes only; no real browser |

## Owner decisions

Decided by the owner on 2026-12-09 via the orchestrator session.

- Red finding 2: browser-close sessions (unchecked User and every Admin) have a 12-hour server-side idle limit; remembered User sessions keep 30 days. Tests check the unchecked and Admin `expire_date` (at most 12 hours ahead) and that a request renews the unchecked one.
- Red finding 3: the shared sign-in form shows "Beni hatırla" to Admins although it has no effect for them. Accepted; no code change.

## Limitations

- A browser may restore session cookies on restart ("continue where you left off"); the setting cannot prevent it.
- `SESSION_SAVE_EVERY_REQUEST` writes the session on every request, including for unchecked sessions.
- `reset_admin_mfa` has no remember variant: Admin sessions are never remembered, so the existing test covers it.
- Release `Secure` flags confirmed by Red code reading; not exercised at runtime.

## Review

- Independent review is required because authentication is security-critical.

### Red review

- Reviewer: independent Red session (did not author the change). Read-only review of the uncommitted diff on `feat/TASK-036-remember-me` against base `93d94cc`, plus this record. Two rounds.
- Round 1 verdict: **changes required**.
  - Medium, Confirmed: when a signed-in User who had been remembered signed in again without the box checked, the session stayed remembered for 30 days. Django `login()` neither flushes nor cycles the session for the same user, and `set_expiry` ran only on the checked branch.
  - Low, Confirmed: browser-close sessions, including Admin sessions, had a 30-day idle server-side lifetime renewed on every request.
  - Low: the shared form shows "Beni hatırla" to Admins, where it has no effect.
  - Confirmed sound in round 1: no Admin path can carry a persistent expiry (`start_pending` flushes; MFA verify signs in from a flushed session); expiry survives `login()`; renewal is inactivity-based on both server and cookie; release `Secure` flags unchanged.
- Round 2 verdict: **accept**.
  - Finding 1 is fixed: `set_expiry(REMEMBER_SESSION_AGE if remember else None)` on every User sign-in, with a test step.
  - Finding 2 is resolved by the owner decision: 12-hour `SESSION_COOKIE_AGE` for browser-close sessions, 30-day `REMEMBER_SESSION_AGE` for remembered ones.
  - Finding 3 is accepted by the owner.
  - Mutation checks in a scratch copy: reverting the finding 1 fix, setting the age to 30 days or 13 hours, and disabling `SESSION_SAVE_EVERY_REQUEST` each make the new tests fail.
  - The 12-hour age leaves the 300-second MFA ceremony state, `mfa_at` freshness, the password reset flow and anonymous sessions unaffected.
  - `pytest tests/django`: 215 passed.
- Not checked: real-browser close and restore behavior; release settings exercised at runtime.
- Orchestrator re-verification: full diff read; full `python -m pytest -q` 273 passed after round 2; `git diff --check` clean.
