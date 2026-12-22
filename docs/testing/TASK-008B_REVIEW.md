# TASK-008B review — Valuation revisions and distribution

Status: **Accepted by the owner on 2026-12-22 in the joint review under [DEC-051](../DECISION_LOG.md#dec-051-recovery-distribution-and-history-preparation-choices); independent technical review Approve in round 1. Merged to `main` as `58a5dc3`; tagged `v0.21.0` after the CI and ARM64 container workflows passed on `3f52e4f`, the last of the three merges, which were pushed together.**

## Scope

- Task: [TASK-008B](../planning/BACKLOG.md), planned `v0.21.0`, FR-005, FR-011, FR-012, FR-014 and FR-049.
- Branch `feat/TASK-008B-distribution`, baseline `6e246db` (tip of [TASK-007A](TASK-007A_REVIEW.md)).
- Pipeline under DEC-051: Claude orchestrator; implementer Claude Opus subagent; reviewer a fresh read-only Claude Sonnet subagent.

## Change summary

| Area | Change |
|---|---|
| Distribution | The donut on Genel Bakış groups by asset type by default and by account with `?dagilim=hesap`. The choice is not saved. Slices are sums of the already rounded account values, so both groupings add up to the known subtotal. |
| Shares | One-decimal percentages by the largest-remainder method in integer arithmetic; they always sum to 100.0. A list under the chart shows name, amount and share, also without JavaScript. Without a positive total a sentence replaces the percentages. |
| Unknown values | Counted separately and never given a share. If one type's sum passes the supported limit, no slice is drawn; if only the total does, amounts stay without shares. |
| Price history | Each card on Fiyatlar opens a table with the newest 50 prices: date, price, recorded time, **Etkin** or **Düzeltildi**, and the reason of the correction. |
| Records | TC-014, BACKLOG, package version 0.21.0. |

No schema change and no new dependency.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 557 passed. One sentence and its two assertions changed afterwards; the overview, price and account tests passed again (98). |
| Migration check, `git diff --check` | PASSED | No model change; the suite runs the migration check. No whitespace errors. |
| Mutations by the orchestrator | PASSED | 16 of 16 caught: share rounding, zero and overflow rules, unknown values, history order, limit and status, default grouping. |
| Browser check | PASSED | Signed in on the loopback prototype with synthetic data, together with TASK-010: both groupings and the price history at 320, 375 and 1024 px, without sideways scrolling or console errors. |

Existing tests that expected one slice per account keep their assertions through `group="account"`. The check that no percentage appears moved to the pages with only zero or unknown values, because the approved behavior now shows shares.

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review | **Approve** with four Minor findings. Fixed: the sentence about unknown values was wrong for an account from before DEC-048 that holds a second asset. Left: swatches without a chart when a type passes the limit, two repeated literals, and no test for a chain of three prices, which TASK-010 adds. |
| Whole batch | Independent review | No finding. In 320 random histories both groupings summed to the known values. |

## Limitations

- A very small value beside a large one can show a share of 0.0.
- The history shows 50 prices per asset; older ones stay in the database.
