# TASK-028 — Classified savings updates review

Status: **Accepted by the owner on 2026-12-20 after the DEC-048 rework; independent review Ready in round 5. Feature commit `4b8f0b5`, merged to `main` as `4f881da`; CI and ARM64 container workflows passed; tagged `v0.14.0`.**

## Authorization and baseline

- On 2026-12-20 the owner approved the plan for TASK-028, TASK-041 and TASK-042. That approval covers branch and worktree creation, file edits in the worktree and the agy runs. Staging, commit, merge, push and the tag each need a separate authorization.
- At the first Human Review Gate the owner rejected the manual movement section and the mixed-holding update page. The resulting decision is [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup), approved with its plan and requirement changes on the same day. TASK-028 became back-end only.
- The owner's four preparation answers are recorded as [DEC-047](../DECISION_LOG.md#dec-047-movement-annotations-money-flow-correction-and-owner-timezone). Its movement-annotation rule settles OQ-007 for TASK-028.
- Baseline: `a91a996`, local `main`.
- Branch and worktree: `feat/TASK-028-classified-savings` in `/tmp/finance-tracker-task-028`.
- The acceptance commit sets the package version to 0.14.0.
- Pipeline ([DEC-046](../DECISION_LOG.md#dec-046-gemini-development-agents-via-agy)): this task needs independent review (financial correctness, durable financial data), so the two roles use different models.
  - Implementer: `gemini-4-neon-high` with `implementer.json`.
  - Reviewer: `gemini-4-hydrogen-high` with `reviewer.json` and `--mode plan`, in fresh read-only runs.
  - The orchestrating Claude session wrote the briefs and this record, wrote DEC-047 and the other document edits, ran every check and decided each finding.

## Scope

| Area | Change |
|---|---|
| Schema | Migration 0005 adds `SavingsMovement`: owner, account, batch, kind (`contribution`, `withdrawal`, `internal_in`, `internal_out`), positive exact `amount` in the account's unit (`NUMERIC(38, 8)`, like holding quantities), `effective_date`, optional `counter_account`, `withdrawn_at`, `recorded_at`.<br>Check constraints: amount above zero, known kind, counter-account if and only if transfer, counter-account differs from account.<br>On PostgreSQL, same-owner composite FKs cover account, counter-account and batch. A trigger makes rows append-only except for setting `withdrawn_at` once, and truncation is refused. |
| Services | `BalanceChange.movement` (`MovementChange`) is validated exactly with `parse_money_minor` and needs a cash value in the same change; the exact Decimal is stored. TASK-044 and TASK-041 extend this to each account's own unit.<br>The movement is saved in the observation's batch and transaction and never changes `cash_minor`.<br>The fingerprint appends `["m", kind, amount text, counter_id]` only when a movement is present.<br>The counter-account must be owned (otherwise the usual `not_found`) and must not be archived.<br>A same-date cash correction withdraws the movements saved with the superseded rows.<br>`net_contributions` converts each amount exactly to reporting-currency minor units, refusing a fractional result, and sums active movements in `(start, end]`; transfers add 0.<br>`change_attribution` returns UNKNOWN until TASK-010 adds interval confirmation.<br>`account_history` adds the movement to its balance row. |
| UI | No screen enters a movement (DEC-048); the update form ignores movement fields. The history shows a movement under its balance row, marked "(geri alındı)" once withdrawn, ready for TASK-041. |
| Tests | `tests/django/test_movements.py` (new, 9 tests, including one showing that posted movement fields are ignored and one for the exact minor-unit conversion); one PostgreSQL constraint and trigger test; one table-name assertion in `test_accounts.py` updated, because a `movement` table now exists by design. |
| Records | DEC-047 and DEC-048, OQ-007 row, SRS (FR-003, FR-004, FR-037, FR-038, FR-049, FR-052, BR-017, BR-025), DATA_MODEL, MVP, BACKLOG (TASK-028 rescope, new TASK-044, TASK-041), WBS, PROJECT_SCHEDULE, Charter, README and risk register at 312 h, RTM, TEST_PLAN (TC-060, TC-067, TC-075, new TC-078), package version 0.14.0. |

## Evidence

Environment: Linux x86_64, Python 3.14, synthetic data, PostgreSQL 17 (`postgres:17`, tmpfs, loopback port 55453, throwaway password).

| Check | Status | Result |
|---|---|---|
| Baseline full suite without PostgreSQL, before the change | PASSED | 424 passed, 22 skipped. |
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` | PASSED | 455 passed before the rework; 456 passed after it. |
| Full suite without PostgreSQL | PASSED | 432 passed, 23 skipped before the rework; 433 passed, 23 skipped after it. |
| `makemigrations --check --dry-run` | PASSED | No changes (run by the implementer with the prototype test settings). |
| `git diff --check`, secret scan of the changed files | PASSED | Clean; no credentials. |
| 7 single mutations, rerun after the rework | PASSED | All caught:<br>• correction withdraw<br>• withdrawn exclusion in `net_contributions`<br>• archived counter-account check<br>• movement-needs-cash check<br>• owner scope of the counter-account<br>• exclusive interval start<br>• counter-account in the fingerprint (the implementer's round-2 check) |
| Interactive browser check (in-app browser, loopback, synthetic user), before the rework | PASSED | A transfer without a counter-account shows a field error and keeps the input.<br>A same-date update without a reason is refused by the existing rule.<br>With a reason, 10,000 becomes 11,200 (not 12,200), and the history shows "Transfer (gelen): USD 1,000.00 · Cüzdan" on the new row and "Düzeltildi" on the old one.<br>The counter-account balance is unchanged.<br>At 375 px there is no page overflow. |

## Review rounds

| Round | Source | Findings and decisions |
|---|---|---|
| 1 | Independent review (Hydrogen High); the first run stopped on an unlisted command and was rerun with a pre-generated diff | Verdict: changes requested.<br>**#1 (major), rejected.** The counter-account is read without a row lock, so a concurrent archive could commit between the read and the commit. The result equals the serial order "transfer, then archive", which DEC-045 allows: an archived account keeps its history. DEC-047 deliberately locks and versions only the annotated account. No record becomes invalid.<br>**#2 (minor), accepted.** No test bound the counter-account to the fingerprint. The implementer added `test_replay_and_key_conflict_checks_counter_account` and showed that it fails when the counter-account is dropped from the fingerprint. |
| 2 | Independent review of the fix and records (Hydrogen High, fresh run) | Verdict: **Ready**, no findings. The reviewer confirmed that the new test binds the counter-account to the fingerprint, agreed that the #1 rejection leaves no invalid persisted state, and found the records consistent with the code. |

| Owner change round | Owner at the Human Review Gate, then implementer (Neon High) | The owner rejected the movement section and the mixed-holding update page and decided DEC-048. The implementer removed the form section, the form fields, the view wiring and the web test, changed the amount to an exact decimal in the account's unit, and showed that the new amount and conversion guards fail their tests when broken. A parked direction-rule change from an aborted run was discarded before the rework, because DEC-048 makes it moot. |

| 3 | Independent re-review after the rework (Hydrogen High, fresh run) | Verdict: changes requested, documents only; the code was found sound, including the SQLite text-check limitation covered by the service guard.<br>All three findings accepted and fixed by the orchestrator: the WBS package table lacked the TASK-044 row and the 2.7 package number; MVP still said TRY by default and reporting-currency-only money flow; the DATA_MODEL recurring-flow row still assumed reporting-currency cash. |
| 4 | Independent review of the document fixes (Hydrogen High, fresh run) | Verdict: changes requested. The three round-3 fixes were confirmed. Two further wording findings were accepted and fixed: MVP still described entering a new total and manual classification, and the DATA_MODEL balance-observation row still said "cash within any account". |
| 5 | Independent review of the last wording fixes (Hydrogen High, fresh run) | Verdict: **Ready**, no findings. Both round-4 fixes were confirmed, and no remaining contradiction with DEC-048 was found in the governing documents. |

## Limitations

- Attribution is always unknown in this task: interval confirmation and snapshots are TASK-010.
- TC-061 stays Planned; TASK-010 executes it.
- Movements have no screen until TASK-041; only services and tests create them in this task.
- On SQLite the `amount > 0` check compares text, so `'0.00'` would pass a raw insert; the service and PostgreSQL `NUMERIC` both refuse it.
