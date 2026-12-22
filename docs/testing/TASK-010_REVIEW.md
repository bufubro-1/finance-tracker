# TASK-010 review — Fetched prices and wealth history

Status: **In Review. Independent technical review Approve for part a in round 2 and for part b in round 2. Owner acceptance is pending in the joint review under [DEC-051](../DECISION_LOG.md#dec-051-recovery-distribution-and-history-preparation-choices).**

## Scope

- Task: [TASK-010](../planning/BACKLOG.md), planned `v0.22.0`, under DEC-051 and [DEC-052](../DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp); FR-005, FR-011, FR-015, FR-039, FR-044, FR-050 and FR-055.
- Branch `feat/TASK-010-wealth-history`, baseline `1bbe004` (tip of [TASK-008B](TASK-008B_REVIEW.md)). It contains all three tasks.
- Two commits with separate reviews: part a, fetched prices (`2bdcd33`), and part b, wealth history.
- Pipeline under DEC-051: Claude orchestrator; implementers Claude Opus subagents; reviewers fresh read-only Claude Sonnet subagents.

## Part a — fetched prices

| Area | Change |
|---|---|
| Provider | `price_provider.py` asks Frankfurter for dated rates of USD, EUR, TRY and gold. The request carries two currency codes and two dates. HTTPS to one fixed host, no redirects, at most 64 KiB, 3 seconds of wall-clock time per call. One invalid row refuses the whole answer. |
| Refresh | Opening Genel Bakış, Hesaplar, an account or Fiyatlar starts a round when the last one is older than 30 minutes; **Şimdi güncelle** after 60 seconds. One conditional update claims the round before the call, so two tabs make one round and a failure waits as well. No transaction is open during the call. |
| Saving | A rate is saved only under its own date. It supersedes a manual price of that date, and a date with a fetched price takes no manual one. A delayed round cannot replace the price of a newer round. |
| Schema | Migration 0011 adds the price source and the times of the last round and the last successful one. |
| Pages | Fiyatlar shows the source of each price, the last check and the result of a refresh. |
| Configuration | Off by default; `FINANCE_TRACKER_PRICE_PROVIDER` or `FINANCE_TRACKER_RELEASE_PRICE_PROVIDER` set to `frankfurter` turns it on. |

## Part b — wealth history

| Area | Change |
|---|---|
| Schema | Migration 0012 adds snapshots, their lines and interval confirmations. All three are append-only, with same-owner keys on PostgreSQL. |
| Saving points | Opening a page saves today's point, and after an absence every missed day with a recorded balance and every missed month end. Nothing is saved before the first point. Only today's point gets newer revisions; an earlier day never changes. |
| Missing prices | A past day with a missing or old price waits seven days, and with fetching on also for a successful price round that could have asked for it. Then it is saved as incomplete or with **Eski fiyat**. For a day without a rate the newest rate of the seven days before it is saved under its own date. |
| Consistency | On PostgreSQL one REPEATABLE READ transaction reads everything for a point. A lost race or a busy database leaves the point to the next visit. |
| Valuation | Genel Bakış and the history use one function; the results on Genel Bakış did not change. |
| Pages | Genel Bakış has a line chart under the donut. **Geçmiş** has the chart, the table of points and the comparison of two dates. An incomplete point is hollow and cuts the line. |
| Comparison | Recorded change, reported net contributions and the remaining difference, never called profit or return. The difference is shown only after the owner confirms that all money flows of the interval are recorded, and only when no reason against it applies. Every reason is listed. |
| Movements in another unit | Converted with the price in effect on their date; unknown without one that is at most seven days old. |

## Evidence

| Check | Result | Details |
|---|---|---|
| Part a: full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 670 passed. |
| Part a: mutations by the orchestrator | PASSED | 26 of 26 caught on the first version of the code. |
| Part a: live trial, 2026-12-22 | PASSED | The one trial the owner approved, on a temporary database with synthetic accounts. EUR, USD and gold were fetched in one round of 1.33 seconds, 442 bytes per answer or less. 10 USD, 20 EUR and 3 g of gold were valued as calculated by hand. A second request made no round. A range that ends tomorrow, as it does between 00:00 and 03:00 in Istanbul, is answered. |
| Part b: full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 704 passed on the reviewed code. The suite runs the migration check and the migrations in both directions. |
| Part b: mutations by the orchestrator | PASSED | 27 of 27 caught: chosen dates, waiting rule, price age, every reason, digest, ownership. |
| Part b: isolation | PASSED | With two connections, a capture without REPEATABLE READ saves 595.00, a total that never existed (550.00 before the write, 545.00 after it). With it the point is right. |
| Backup and restore round trip | PASSED | Includes snapshots, lines and a confirmation. |

## Review rounds

| Part and round | Reviewer | Outcome |
|---|---|---|
| a, 1 | Independent review | **Needs fixes.** Three Important findings, all accepted: the time limit did not cover slow headers, a delayed round could replace a newer price, and some result texts were untrue. |
| a, 2 | Independent review of the fixes | **Approve** with Minor findings. |
| b, 1 | Independent review | **Needs fixes.** Two Important findings, both accepted: a day without its own rate was saved on an old price although a usable rate was in the answer, and one half of a transfer gave a supported difference. The orchestrator added a third: money undone after a point was saved gave a false difference. |
| b, 2 | Independent review of the fixes | **Approve** with four Minor findings, left to the review of the whole batch. |

## Limitations

- Frankfurter gives no availability guarantee. Gold per gram comes from the ounce rate and is not a jeweller's price.
- Prices are fetched only while someone uses the application. A scheduler comes with TASK-032, and the 30-minute interval is temporary.
- A wrong rate from the provider cannot be corrected by hand for that date, because a fetched price has priority.
- Each call is limited to 3 seconds, so a first visit with three slow assets can take about 9 seconds.
- A point is saved only when someone opens the application. Missed days without a recorded balance get no point, except month ends.
- With fetching on and every round failing, a past day with a missing price waits without an end.
- Archiving keeps only its current date. An account archived and restored during an absence is counted on the missed days.
- When a day waits for one asset's price, fetched rates near that day are saved for the other held assets too and replace manual prices of the same dates, as DEC-052 allows.
- A corrected balance without a money flow drops the confirmation. After a new confirmation the correction is part of the remaining difference, as the page says.
- Every visit reads all active records of the owner. This is marked in the code for a later limit.
