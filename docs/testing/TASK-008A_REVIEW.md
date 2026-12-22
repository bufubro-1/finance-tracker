# TASK-008A review — Manual prices and current wealth

Status: **Accepted by the owner on 2026-12-22 in the joint review under DEC-049; independent review Approve in round 2. Merged to `main` as `63499fe`; tagged `v0.19.0` after the CI and ARM64 container workflows passed on `d489da1`, as recorded in [DEC-050](../DECISION_LOG.md#dec-050-temporary-audit-exception-for-pillow).**

## Scope

- Task: [TASK-008A](../planning/BACKLOG.md), planned `v0.19.0`, under [DEC-036](../DECISION_LOG.md#dec-036-mvp-content-decisions) and [DEC-049](../DECISION_LOG.md#dec-049-recurring-flow-notification-and-price-preparation-choices).
- Branch `feat/TASK-008A-manual-prices`, baseline `200701b` (tip of [TASK-043](TASK-043_REVIEW.md)). It contains all three tasks.
- Pipeline (DEC-046): Claude orchestrator; implementer Gemini Neon High; reviewer Gemini Hydrogen High in fresh read-only runs, a different model because the work touches valuation and ownership.

## Change summary

| Area | Change |
|---|---|
| Schema | Migration 0010 adds `PriceObservation`: owner, asset, batch, positive exact price, date and correction link. Append-only, one chain per asset and date. PostgreSQL adds same-owner and same-chain foreign keys and the append-only triggers. |
| Recording | `record_price` accepts only an asset that one of the owner's accounts has held and that is not the reporting currency. It refuses a future date, zero, a negative or nonfinite price, more than 8 decimals and the same price for the same date. A second price for a date supersedes the first with the reason "Fiyat düzeltmesi". A repeated submission is replayed; a form opened before another price was saved is refused. |
| Valuation | The newest price dated today or earlier values each account, rounded half-even once, through the existing `holding_value_minor` and `total_wealth`. A missing price or an amount out of range is unknown, never zero. A price older than 7 days counts and is marked "Eski fiyat". |
| Pages | New `/fiyatlar/` with one card per unit. Genel Bakış, Hesaplar and the affected account pages show the value with its price date and link to it. Priced accounts enter the chart, the table and the total. |
| Changed behavior | A wealth total above the signed 64-bit limit is now shown as unknown under BR-011; before, the page added past it. Two existing tests changed for this. |
| Records | DATA_MODEL, CURRENT_ARCHITECTURE, BACKLOG status and a TASK-010 note, TC-005/011/012/072, package version 0.19.0. |

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 511 passed on the final code. |
| `makemigrations --check --dry-run` | PASSED | No changes detected. Migration 0010 reversed and reapplied on SQLite and PostgreSQL. |
| `git diff --check` | PASSED | Clean. |
| Mutations | PASSED | Orchestrator: 9. Four first survived and got tests in fix round 2. One remaining survivor is equivalent: assets belong to one owner, so the owner filter on the overview's price query cannot change a result. |
| Browser check | PASSED | See below. |

### End-to-end browser check, TASK-042, TASK-043 and TASK-008A

Run on 2026-12-22 in the built-in browser against the loopback SQLite prototype with synthetic data: three accounts opened on 2026-12-01 (TRY 10,000, EUR 250.50, 12.5 g gold) and four flows defined on 2026-12-10.

| Step | Result |
|---|---|
| First page load after the due dates | Three TRY postings on 14, 15 and 21 December and one gold posting: TRY 7,000.00 and 13 g, as calculated by hand. The EUR withdrawal above the balance failed with its reason and changed nothing. |
| Notifications | Five unread, one per occurrence. Marking all as read cleared the count. |
| Undo of the TRY 5,000 withdrawal | Balance TRY 12,000.00; the entry and its notification say it was undone. |
| Prices | `45,25` refused with the input kept. EUR 45.25 dated today and gold 4,812.345 dated 2026-12-10 saved; gold marked "Eski fiyat". |
| Total | TRY 80,895.60 before the undo (7,000.00 + 11,335.12 + 62,560.48; both holdings are half-even ties) and 85,895.60 after it, equal to the hand calculation. Correcting EUR to 46 for the same date gave 86,083.48. |
| New flow through the form | Saved with its next date, 2026-12-28. |
| Layout | At 320 px the prices, notifications, account and flow form pages have no sideways scrolling, and the four navigation items fit. The flow was checked at 320 and 1024 px, dark and light. The first pass found account values and price results out of place. The final code was checked again in the light theme: at 1024 px a wrapped value with its old-price mark lines up at the right and a saved price shows its result below the header, and at 375 px accounts, notifications and flows line up. |

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| Orchestrator | Claude | Four findings fixed in round 1: known cash dropped from the total for an old account that also holds another asset; prices accepted for an asset no account ever held, which had also forced a needless change to the currency lock; form errors placed by searching the message text; ambiguous dates next to values. Round 2 added tests for four surviving mutations. Round 3 fixed two layout findings from the browser check. |
| 1 | Independent review (Hydrogen High, fresh run) | Verdict: **Approve** with four Low findings. Accepted: an invalid form for an asset that takes no price now also gives 404, a web test covers a future date, and this record was completed. Rejected: showing the second holding on the card of an account from before DEC-048, because the summary names it and the baseline did the same. |
| 2 | Independent review of the fixes (Hydrogen High, fresh run) | Verdict: **Approve**, no findings. |

One earlier run of round 1 stopped at a command the reviewer may not use, and one run of round 2 returned only a plan. Neither counts as a review; both were repeated without changing the reviewer's permissions.

## Limitations

- Movements in another unit are not converted into net contributions; TASK-010 decides that.
- Prices are per gram for gold and per unit for TRY, USD and EUR, in the owner's reporting currency. No price is fetched.
- An old account that holds a second asset, possible only in data from before DEC-048, keeps that asset unpriced. The summary names it; the account's own card does not when its unit is not the reporting currency.
- Page resources all load. The browser's developer tools also ask for the source map named in the vendored Tabler file, which the repository does not ship; this 404 predates the task.
- The check ran in one browser engine; no screen reader or physical phone was used.
