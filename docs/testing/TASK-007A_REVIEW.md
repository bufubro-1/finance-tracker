# TASK-007A review — Essential PostgreSQL backup and restore

Status: **Accepted by the owner on 2026-12-22 in the joint review under [DEC-051](../DECISION_LOG.md#dec-051-recovery-distribution-and-history-preparation-choices); independent technical review Approve in round 3. Merged to `main` as `19a9d61`; tagged `v0.20.0` after the CI and ARM64 container workflows passed on `3f52e4f`, the last of the three merges, which were pushed together.**

## Scope

- Task: [TASK-007A](../planning/BACKLOG.md), planned `v0.20.0`, FR-029, FR-030 and NFR-011.
- Branch `feat/TASK-007A-backup-restore`, baseline `82fda25`.
- Pipeline under DEC-051: Claude orchestrator; implementer Claude Opus subagent; reviewers fresh read-only Claude Sonnet subagents, a different model because the work touches recovery and access.

## Change summary

| Area | Change |
|---|---|
| Backup | `backup_database DIRECTORY` exports one PostgreSQL snapshot, reads row counts and SHA-256 digests of every public table from it, and pipes `pg_dump` for the same snapshot into `gpg` (AES-256). No plaintext dump reaches the disk. Both files are published only after the backup was restored into a temporary database and compared. |
| Restore | `restore_database FILE` only validates. With `--safety-directory` and the exact database name in `--confirm` it also makes a verified safety backup, ends old access in the candidate, swaps the databases in one transaction and compares the previous database for late writes. |
| Undo | `restore_database --undo` puts the kept previous database back and keeps the undone one. It ends old sessions, enrollment codes and open invitations too. |
| Secrets | The passphrase comes from `FINANCE_TRACKER_BACKUP_PASSPHRASE` or its `_FILE` form and reaches `gpg` through a pipe. No secret appears in arguments, output or errors. |
| CI and records | CI provides the PostgreSQL 17 client tools from the pinned service image. SETUP, CURRENT_ARCHITECTURE, TEST_PLAN, BACKLOG, package version 0.20.0. |

No schema change and no new Python dependency.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 531 passed on the final code. |
| `makemigrations --check --dry-run`, `git diff --check` | PASSED | No model change; the suite runs the migration check. No whitespace errors. |
| Mutations by the orchestrator | PASSED | 14 on the final rules, all caught; one survived first and got a stronger test. An earlier set of 15 on the first version left one equivalent survivor: PostgreSQL itself refuses to rename a database with open sessions. |
| CI workflow | PASSED | Run on `main` at `3f52e4f`, including the new PostgreSQL client step. |

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review | **Needs fixes.** Four Important findings, all accepted: an unencrypted file with a recomputed hash was accepted as a backup; a write during the last comparison could vanish from live; a failure right after the commit was reported as if nothing had changed; undo revived ended sessions, and SETUP did not tell the operator to repeat later suspensions and key resets. One Minor finding, an unparsed time in the manifest, was fixed with them. |
| 2 | Independent review of the fixes | **Needs fixes.** All five are addressed. One new Important finding: when the target name already existed, a swap that did not happen was reported as done. Three corrections to SETUP. |
| 3 | Independent review of the fixes | **Approve** with four Minor findings: a test that did not guard the kept candidate, overlapping undo runs, and two sentences in SETUP. |
| After round 3 | Orchestrator | Fixed all four, with tests for the first two. This last change was not part of round 3. |
| Whole batch | Independent review | No finding in the backup and restore code, including the change after round 3. Triggers, keys, defaults and sequences of migrations 0011 and 0012 were the same after a restore. |

## Limitations

- The daily schedule, the off-device copy, 30-day retention and the monthly rehearsal belong to TASK-020. Until then the operator copies the files by hand.
- "Paused jobs" is shown only as recurring flows that do not post twice. No outbound job exists before TASK-032 and TASK-033.
- The operator must stop the application before a restore. The checks before and after the swap catch a late write, but a kill between the swap and the last check leaves it unchecked. SETUP explains how to recognize this.
- After a restore, passwords, suspensions and Admin keys are those of the backup time. SETUP lists the steps to repeat.
- A password-reset link used after the backup could work again for the rest of its one-hour lifetime after a restore.
- Verification covers table rows and applied migrations, not sequences or constraints.
- Not exercised: ARM64 and the Raspberry Pi, large databases, a full disk.
