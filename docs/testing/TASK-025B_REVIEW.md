# TASK-025B — Invite-only release authentication review

Status: **Accepted and integrated.** On 2026-12-07 the owner accepted `961fd6b` and `0c3d53e` and approved integration into `main` at `0a6dfa0`; hosted CI passed on the branch (runs 47854863809, 47858850066) and on `main` (run 47860116876). Red round 4 approved the whole branch diff. OQ-010 stays open.
No requirement, test case or milestone is marked complete.

## Authorization, baseline and scope

- Task: TASK-025B, Must, WBS 1.7.2, budget 16 h (not an actual-time claim).
- Owner authorized implementation on 2026-12-07. Roles were orchestrated; the owner
  confirmed this session as the Green implementer: `finance-tracker-5f`, replacing
  the planned `finance-tracker-84`, which was suspended.
- Baseline `f3ea145`; branch `feat/TASK-025B-invite-auth`; worktree
  `/tmp/finance-tracker-task-025b`. Review the full diff including new files.
- Sources: FR-033, FR-034, NFR-013, BR-024; UC-019/020; TC-054/055; OQ-010.
- Owner decisions: invitations come from an operator command until the Admin UI;
  throttling uses a database counter; `User.email_verified` defaults to false, is
  set by invitation acceptance and is required for reset mail.
- Later owner decisions (2026-12-07, [DEC-031](../DECISION_LOG.md#dec-031-interim-release-identity-choices)):
  the expiry and throttle values are approved; issuing is development-only until
  TASK-026/027; invitation links are path-only and a public-origin setting waits for
  release invitations; client-address resolution joins TASK-020 acceptance; the
  interface says "şifre" throughout.
- Excluded: Admin UI, MFA, SMTP delivery, PostgreSQL, deployment, new dependencies.

## Implementation

- `identity/models.py`, migration `0002_invitations`: `User.email_verified`,
  `Invitation` (token SHA-256 only), `AuthThrottle` (hashed keys).
- `identity/services.py`: issue, revoke, accept, suspend and throttle writes with an
  injectable clock. Reissuing revokes the earlier unused link for that address.
- Commands: `python -m django issue_invitation <email>`, `revoke_invitation <email>`,
  `suspend_user <email>`. `issue_invitation` runs only with the development settings
  module and prints the invitation path once. Revoke and suspend are not restricted.
- Routes: `/invite/<token>/`, `/password_reset/`, `/password_reset/done/`,
  `/reset/<uidb64>/<token>/`, `/reset/done/`. Login uses a throttled form.
- Django password validators are enabled. `EMAIL_BACKEND` remains dummy, so reset
  mail cannot be observed in the development runtime; tests use the memory backend.
  `identity/validators.py` and `NewPasswordForm` replace Django's validator, help and
  mismatch texts so the pages say "şifre".
- Changed existing test: `test_only_scoped_routes_exist` no longer expects
  `/password_reset/` to be absent, because this task adds it. `/register/`,
  `/signup/`, `/password_change/` and `/admin/` must still return 404.
- A successful password reset clears that email's login counter.

## Changed files

Modified:

- `docs/SETUP.md`, `docs/testing/TEST_PLAN.md`
- `docs/planning/BACKLOG.md`, `docs/DECISION_LOG.md` (edited by the orchestrator)
- `src/finance_tracker/django_app/identity/forms.py`, `identity/models.py`
- `src/finance_tracker/django_app/settings_common.py`, `urls.py`, `views.py`
- `src/finance_tracker/django_app/templates/prototype/login.html`
- `tests/django/test_authentication.py`, `test_release_configuration.py`

New:

- `docs/testing/TASK-025B_REVIEW.md`
- `src/finance_tracker/django_app/identity/services.py`,
  `identity/migrations/0002_invitations.py`, `identity/validators.py`
- `identity/management/commands/_member.py`, `issue_invitation.py`,
  `revoke_invitation.py`, `suspend_user.py`
- `templates/prototype/auth_form.html`, `auth_message.html`,
  `password_reset_email.html`, `password_reset_subject.html` (renamed from `.txt`
  after `961fd6b`)
- `tests/django/test_invitations.py`, `test_packaging.py`

## Approved values (DEC-031)

Owner-approved 2026-12-07 (DEC-031).

| Setting | Value |
|---|---|
| Invitation lifetime | 72 hours |
| Password reset link lifetime | 1 hour |
| Throttle window | 15 minutes, fixed window |
| Login attempts per email / per address | 5 / 30; success clears the email counter |
| Reset requests per email / per address | 3 / 20 |

## Shared-address throttle (assigned to TASK-020 acceptance by DEC-031)

**Client-address resolution for the auth throttles MUST be verified before remote
release.** The limits use `REMOTE_ADDR`. Behind a proxy or tunnel every client may
share one address. Successful logins also count toward the per-address login limit,
so one attacker, or ordinary traffic, could block all logins. The per-address reset
limit silently stops reset mail while showing the normal response. Forwarded headers
are not trusted. This is assigned to TASK-020 acceptance by DEC-031 and remains
unverified.

## Gaps and risks

- **UC-019 is only partly met.** It requires an MFA-authorized Admin. The operator
  command is a development-only interim substitute with host access as its only
  authorization, and the application offers no release issuing path until
  TASK-026/027. A release host operator could still call the service or write an
  invitation row from a shell; that is operator authority the application cannot
  prevent. OQ-010 stays open for Admin MFA, bootstrap and last-Admin recovery.
- No mail is delivered: invitation links are handed over by the operator and reset
  mail goes to the dummy backend (OQ-009 open). Email ownership is established only
  by possession of the operator-delivered link and the matching address.
- The email throttle lets someone who knows an address block its login for a window.
- With a real mail backend, reset response time could reveal which addresses are
  eligible. Review when delivery is selected.
- The invitation token is part of the URL path. Application logs omit it; proxy or
  access logs must be checked before release.
- Concurrency is unverified on PostgreSQL. The reviewer reported that on SQLite
  parallel service calls fail closed with "database is locked", which would surface as
  HTTP 500, and exactly one user is created; SQLite ignores row locks, so counting before verification limits
  parallel guesses only where real row locks exist.
- Suspension scans all session rows. There is no reactivation command and no cleanup
  of old invitation or throttle rows. No email-change path exists; one added later
  must reset `email_verified`.

## Verification — 2026-12-07

Environment: Linux x86_64, Python 3.14, existing project venv, Django 5.2.19,
temporary synthetic SQLite databases, `example.invalid` identities. Django tests
import the worktree source; external socket connections are rejected in the
invitation and authentication scenarios.

| Check | Status | Result |
|---|---|---|
| Baseline `python -m pytest -q` at `f3ea145` | PASSED | 221 passed. |
| New tests before implementation | FAILED (expected) | 17 failed for the missing feature. |
| Final `python -m pytest -q` | PASSED | 244 passed. |
| `django check`, `makemigrations --check --dry-run`, `migrate --check` | PASSED | No issues; no changes detected. |
| Command smoke on a temporary database | PASSED | Link issued (redacted here), revoked; unknown address refused. |
| Scoped TC-054 scenarios (`tests/django/test_invitations.py`) | PASSED | Single use, intended email, expired/revoked/superseded/replayed/unknown, no raw token in database, logs or errors, no signup. |
| Scoped TC-055 scenarios (`tests/django/test_authentication.py`) | PASSED | Reset eligibility and generic response, single-use and expired links, old sessions rejected after reset or suspension, throttles, no superuser path. |
| Redaction test with the private log formatter temporarily removed | FAILED (expected) | The raw token reached stderr and the test failed; formatter restored. |
| `test_packaging.py` before / after the template rename | PASSED | Failed listing both `.txt` files before; passed after. |
| Offline wheel build from a scratch copy of the source | PASSED | Both reset mail templates are inside the wheel. |
| Release secure cookies and CSRF | PASSED | Existing `test_release_configuration.py`, isolated SQLite storage. |
| Browser layout and accessibility check | NOT RUN | New pages were exercised through the test client only. |
| Mail delivery, PostgreSQL, HTTPS topology | NOT RUN | Outside this task. |

## Review disposition

- Independent technical review is required under [AI Review](../agents/AI_REVIEW.md):
  the change is authentication and access control.
- Reviewer: Red session `finance-tracker-89`, which did not author the change.
- Reviewed: base `f3ea145` plus the uncommitted round-1 diff of this worktree.
- Round 1 result: no blocking findings; changes requested, four substantive findings.
  Three are addressed (redaction test, review record, setup instructions). The
  shared-address lockout was recorded for the owner, not resolved.
- Round 2 reviewed these corrections: verdict approve, no blocking or substantive findings.
  The orchestrator then applied only this status update and Red's three optional wording nits.
  Technical review only; not owner acceptance.
- The DEC-031 changes (round 3, on top of `961fd6b`) were made after that review and
  went to round 3.
- Round 3 found blocker B1: the reset mail templates were `.txt`, outside the
  `package-data` globs, so an installed release would answer 500 for a verified member
  and 302 for an unknown address, revealing membership. Fixed by renaming them to
  `.html`; `test_packaging.py` now checks every template and static file against the
  globs. Round 4: approve, approval restored for the whole branch diff. Later edits are limited to this status wording.

Remaining owner decisions: final acceptance and integration. OQ-010 stays open for
Admin MFA, bootstrap and last-Admin recovery.

**Stopped at the Human Review Gate.**
