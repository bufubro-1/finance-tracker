# TASK-023 — GitHub Actions CI review

Status: **Accepted and integrated.** On 2026-12-07 the owner accepted the task and approved its integration into `main` at `a728464`, where hosted CI run [47801114129](https://github.com/bufubro-1/finance-tracker/actions/runs/47801114129) passed. The review-time sections below are historical.

## Authorization and baseline

- Task: TASK-023 — GitHub Actions CI; executable Must leaf; WBS 1.5; M-001; 6 h planned, not measured.
- Owner authorized implementation, delegation to two local Claude Code sessions, a task-branch commit and a task-branch push. Integration into `main` was not authorized.
- Baseline: `main` and `origin/main` at `15961cf`. Branch `feat/TASK-023-github-actions-ci`, worktree `/tmp/finance-tracker-task-023`.
- Predecessor TASK-022B is accepted and integrated. No decision gate applies.

## Changes

- New [ci.yml](../../.github/workflows/ci.yml): push, pull_request and manual triggers. It has read-only `contents` permission, SHA-pinned `actions/checkout` v7.0.1 and `actions/setup-python` v7.1.0, and does not persist credentials. Main runs are never cancelled. It uses no secrets, environments or deployment. Its steps are the locked install, the editable dev install, `pip check`, the full pytest suite, `django check` and `makemigrations --check --dry-run`. The Django checks use a private temporary SQLite path and a synthetic key generated for each run.
- Status updates in BACKLOG (TASK-023), TEST_PLAN (TC-070) and TESTING.

## Verification

| Check | Environment | Status | Outcome |
|---|---|---|---|
| Locked install, `pip check` | Local Linux x86_64, Python 3.14.10, fresh venv | PASSED | No broken requirements |
| `python -m pytest -q` | Same | PASSED | 221 passed |
| `django check`, `makemigrations --check --dry-run` | Same, temporary synthetic SQLite | PASSED | No issues; no changes |
| Hosted CI (TC-070) | GitHub Actions ubuntu-24.04, CPython 3.14.8, run [47799774491](https://github.com/bufubro-1/finance-tracker/actions/runs/47799774491) at `c14f19e` | PASSED | All steps succeeded; 221 passed; Django checks clean |
| PostgreSQL integration | — | NOT APPLICABLE | The lock has no PostgreSQL driver; add coverage as persistence is introduced |
| `git diff --check` | Task worktree | PASSED | Clean |

## Review

- Independent review is required because CI is release-critical. A separate Claude Code session that did not write the change reviewed `c14f19e`'s pre-commit diff read-only and found no blocking issues. It checked the SHA pins, script injection, fork triggers, the Django environment requirements and the documentation claims. Its finding about cancelling `main` runs was applied.
- Open notes: same-repository PR branches run twice (push and pull_request). The lock has no hashes. The permission tests assume a non-root runner, so a `container:` job or a root self-hosted runner would break them.
- The owner's Human Review Gate and acceptance remain pending.
