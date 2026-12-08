# TASK-026 — Roles, ownership policy and private health review

Status: **Implemented; independent review found no blockers; the fix-round re-review found no blocking findings; the final re-check found no blocking findings and closed every item; owner acceptance pending.**

## Authorization and baseline

- Task: TASK-026 — Roles, ownership policy and private health; executable Must leaf; WBS 1.8; M-001; 16 h planned, not measured.
- Owner authorized implementation, delegation to local Claude Code sessions and the [DEC-032](../DECISION_LOG.md#dec-032-application-admin-boundary) entry, as relayed by the orchestrator session. The implementer did not stage, commit or push.
- Baseline: `70e7e37`. Branch `feat/TASK-026-roles-health`, worktree `/tmp/finance-tracker-task-026`.
- The BACKLOG status line change belongs to the orchestrator.

## Changes

- `require_admin` guard (active, staff, not superuser). Membership services re-check a supplied actor; no actor means the operator command path.
- `/yonetim/` pages: member list, suspend, reactivate (ordinary Users only), pending invitations with revoke, and health. Health member counts exclude Admins. Writes are POST with CSRF, and targets come from the URL.
- `ADMIN_SURFACE_ENABLED` is off in shared settings and on only in the prototype settings. A closed surface answers 404 to everyone, before the login redirect; a POST without a CSRF token is refused earlier with 403.
- `suspend_user` locks the active Admin rows and refuses self-suspension and the last active Admin, including from the operator command.
- New `create_admin` command with hidden password input and the configured password validators. It never promotes an existing identity, is not limited to the prototype settings, and leaves the address unverified, so the public reset flow sends it nothing. The hidden-input helper is now shared with `provision_prototype_user`.
- No schema change. The issuing-Admin link planned in the data model waits for web issuing.
- Admin nav appears only for an Admin on an open surface. Admin and superuser sign-in is refused with the generic message while the surface is closed.
- Admin sign-in lands on `/yonetim/`. Financial pages keep returning 403 to Admin.
- Records: DEC-032, OQ-010, TC-057, TC-073 and the current architecture.

## Verification

| Check | Environment | Status | Outcome |
|---|---|---|---|
| New tests before implementation | Local Linux x86_64, Python 3.14, fresh venv | EXPECTED FAILURE | 7 failed, 1 passed (the financial-form forgery case covers existing behavior) |
| Test correction after implementation | Same | NOTED | An assertion for `no-store` on the Admin's financial-page 403 was removed: `PermissionDenied` bypasses `never_cache`, which predates this task, and that page holds no private data |
| Full suite under `umask 077` | Same | FAILED (environment) | `test_insecure_or_inaccessible_parent_rejected[493]` depends on the process umask; it passes under 022 |
| Locked install, `pip check` | Same | PASSED | No broken requirements |
| Fix-round tests before the change | Same | EXPECTED FAILURE | 4 failed, 6 passed |
| `python -m pytest -q` | Same | PASSED | 254 passed |
| `django check`, `makemigrations --check --dry-run` | Same, temporary synthetic SQLite | PASSED | No issues; no changes |
| `git diff --check`, including new files | Task worktree | PASSED | Clean |
| Manual browser run | — | NOT RUN | |
| PostgreSQL row locking, concurrent suspension | — | NOT RUN | SQLite ignores `select_for_update` |
| Requests served under real release settings | — | NOT RUN | No PostgreSQL driver; the gate is tested by flag override plus a release-settings assertion |

## Limitations

- Web invitation issuing waits for mail delivery to the invited address.
- A suspended Admin has no supported reactivation path, and `create_admin` requires a new address; TASK-027 owns the reactivation command or procedure.
- Admin has no password-reset initiation action; the public reset flow mails only the existing verified address.
- An Admin has no self-service password reset while the address is unverified; recovery is operator-run until TASK-027.
- Lost-factor and last-Admin recovery beyond creating another Admin with `create_admin` belong to TASK-027.

## Review

- Independent review is required because authorization is security-critical.

### Red review

A separate session that did not write the change reviewed it and found no blockers, as reported by the orchestrator session. The owner decided the dispositions below. I1 was raised against BR-024 and the OQ-010 "no impersonation" constraint. The independent re-review of the fix round found no blocking findings and closed I1 and N1–N4.

| Finding | Disposition |
|---|---|
| I1 — the issuing Admin saw the invitation link | Web issuing removed; operator command only |
| N1 — the web could reactivate an Admin | Refused in the service and hidden in the list; operator-only |
| N2 — Admin nav keyed on `is_staff` | Keyed on Admin identity and an open surface |
| N3 — Admin could sign in while the surface was closed | Sign-in refused with the generic message |
| N4 — member counts included Admins | Member counts exclude Admins |

A final documentation and cleanup round applied the items below. The independent final re-check confirmed them with no blocking findings (254 passed in the reviewer's own environment).

| Finding | Disposition |
|---|---|
| N5 — DEC-032 misstated release invitation issuing | Wording corrected: release invitations stay closed and the command is development-only |
| N6 — setup guide omitted the mail-delivery condition | Condition added |
| N7 — unused `Invitation.issued_by` column | Column and its migration removed |

- The owner's Human Review Gate and acceptance remain pending.
