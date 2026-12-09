# TASK-038 — Test hardening review

Status: **Implemented; independent review accepted (round 2). On 2026-12-09 the owner accepted the task and approved integration into `main` as `v0.7.2`.**

## Authorization and baseline

- Task: TASK-038 (issue #42), test-only. The owner authorized it on 2026-12-09, as relayed by the orchestrator session. The implementer did not stage, commit or push.
- Baseline: `bc978c5`. Branch `feat/TASK-038-test-hardening`, worktree `/tmp/finance-tracker-task-038`.
- Nothing under `src/` changed; source lines were broken only temporarily for mutation checks and restored with `git checkout -- src/`.
- The BACKLOG status line, version and release belong to the orchestrator.

## Scope and tests added

| Id | Branch guarded | Test | File |
|---|---|---|---|
| G1 | `issue_invitation` refuses an address that already belongs to a member (any case): `MembershipError`, no new row, earlier pending invitation not revoked; service raises `MembershipError` and command raises `CommandError`, both with exactly `That address already belongs to a member; no invitation issued.` | `test_existing_member_address_is_refused_without_touching_pending_invitations` | `tests/django/test_invitations.py` |
| G2 | `csrf_failure`: custom page, `no-store`, no submitted value, no middleware reason text (bad token, missing token, bad origin, 403 asserted). Body equality across requests holds only for anonymous clients: `base.html` renders a masked `csrf_token` for authenticated users | extended `test_csrf_enforcement_and_rotation` | `tests/django/test_authentication.py` |
| G3 | `create_savings_account` `except IntegrityError`: same fingerprint returns `created=False` for the existing account; different fingerprint raises `CreationError`; one Account and one BalanceObservation remain | `test_concurrent_same_submission_replays_or_conflicts_after_integrity_error` | `tests/django/test_accounts.py` |
| G4 | Naive or non-datetime clock raises `ValueError` and writes no Account, BalanceObservation or UserSettings; an `OperationalError` without "locked" is re-raised unchanged | `test_invalid_clock_and_unrelated_database_errors_write_nothing` | `tests/django/test_accounts.py` |
| G5 | `format_minor` rejects `-1`, `True`, `1.0`, `"100"`, `None` | `test_formatter_rejects_negative_boolean_float_and_non_integer` | `tests/django/test_accounts.py` |
| G6 | `reset_admin_mfa` refuses a non-Admin member ("not the Admin") and an unknown address ("No member has that address"), pinned on the service and the command; keys, sessions, enrollment code row and users unchanged | `test_refused_reset_changes_nothing` | `tests/django/test_mfa.py` |

G3 simulates the concurrent commit by committing the account first and patching `Account.objects.filter` so the first replay lookup inside the atomic block finds nothing. The test asserts exactly two lookups ran per call, so execution provably reached the `except` lookup.

## Mutation evidence

Each row breaks one source line, runs the named test and restores `src/`.

| Id | Broken line | Result |
|---|---|---|
| G1 | `identity/services.py` member check made always false | FAILED as intended |
| G2 | `@never_cache` removed from `csrf_failure` | FAILED as intended |
| G2 | response built from `reason` and `request.POST` | FAILED as intended |
| G3 | `if existing:` in the `except IntegrityError` block made false | FAILED as intended |
| G3 | fingerprint comparison in `_replay` made false | FAILED as intended |
| G4 | naive-clock check made false | FAILED as intended |
| G4 | `"locked"` check made false (all `OperationalError` converted) | FAILED as intended |
| G5 | `type(value) is not int or` removed | FAILED as intended (4 of 5 cases; `-1` is still rejected by the `value < 0` half) |
| A (Red) | `_member.py` `self.run(...)` replaced by `raise CommandError(UNAVAILABLE)` | FAILED after fix (G1 and G6; was green before) |
| G6 | non-Admin check made false | FAILED as intended |

A first G2 reason-reflection mutation passed because the template never rendered it; it was replaced by the response-building mutation above. Direct-import tests (G5) resolve `finance_tracker` from the editable install in the main checkout, so G5 and the final run used `PYTHONPATH=<worktree>/src`.

## Red review

- Reviewer: independent Red session, read-only. Round 1 verdict: **changes required**.

| # | Severity | Finding | Resolution |
|---|---|---|---|
| 1 | Must | G1 and G6 accepted any `CommandError`; a command that always raised `UNAVAILABLE` stayed green (mutation A) | Messages pinned on service and command in both tests |
| 2 | Must | G5 `1.0` passed for the wrong reason (`:02d` on a float raises its own `ValueError`) (mutation B) | `pytest.raises(ValueError, match="nonnegative integer")` |
| 3 | Nit | G4 clock loop did not check the error text | Asserts `"aware datetime"` |
| 4 | Nit | G2 origin case lacked a status assertion and repeated the post | `originated.status_code == 403`; duplicate post removed |

Reviewer mutations: A and B were false greens, fixed and re-run (now fail). C, D, F and G failed as intended. E and H are equivalent mutants (the user manager lowercases addresses; the atomic block rolls back).

### Round 2

Verdict: **ACCEPT** (2026-12-09).

| Round-1 finding | Resolution | Evidence |
|---|---|---|
| 1 | Exact refusal text pinned on service and command halves | Mutation A: G1 FAILED, G6 FAILED |
| 2 | `match="nonnegative integer"` | Mutation B: 4 of 5 FAILED; `-1` is caught by the separate `value < 0` half. Mutation B2 (`value < 0` removed): `[-1]` FAILED |
| 3 | Asserts "aware datetime" | Mutation D2 (raises `CreationError("x")`): FAILED |
| 4 | Asserts 403; duplicate post removed | Read in diff |

Additional mutation I (unknown address reports "not the Admin"): G6 FAILED. `src/` unchanged after every mutation. Full suite: 282 passed in 107.01 s (`PYTHONPATH=<worktree>/src`). The orchestrator independently re-ran mutations G3 (`if existing:`) and B with the same results.

## Verification

| Check | Environment | Status | Outcome |
|---|---|---|---|
| Six new or extended tests | Local Linux, SQLite | PASSED | All pass |
| Mutation checks above | Same | PASSED | Every mutation made its test fail; `git status` clean under `src/` afterwards |
| Full `python -m pytest -q` (`PYTHONPATH=<worktree>/src`) | Same | PASSED | 282 passed in 107.59 s after round-1 fixes |
| `git diff --stat` | Same | PASSED | Only `tests/` and `docs/` |

## Omitted checks

- No real thread or multi-process race; G3 simulates the committed duplicate by patching the lookup.
- No coverage tool was run; branch coverage is shown by mutation only.
- `docs/agents/VERIFICATION.md` and `docs/testing/TEST_PLAN.md` are unchanged: the former holds policy, not per-task entries, and TASK-036 added a TEST_PLAN line only for a feature subset of TC-055.
