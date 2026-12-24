# Finance Tracker MVP content

Status: **Owner decisions of 2026-12-08** from the MVP question-and-answer session, recorded under [DEC-036](../DECISION_LOG.md#dec-036-mvp-content-decisions). This folder collects MVP content decisions; add later additions here as new dated sections and route each durable change through the [Decision Log](../DECISION_LOG.md). Where this page and the [SRS](../requirements/SRS.md) differ, the SRS wins until it is updated.

## Goal

Make the user's financial position easy to understand at a glance with clear charts. The reference is Turkish mobile banking apps.

## Screens and layout

- **Mobile first**, responsive to desktop. Phones get bottom navigation and a single column. Desktop uses the main screen as the hub and a top bar on the other pages ([DEC-054](../DECISION_LOG.md#dec-054-main-screen-as-the-hub)).
- **Ana ekran (dashboard):** the total wealth in the reporting currency with the history line chart at the top, cards that lead to every section, then the distributions and the goals side by side. On a computer all charts are visible at once.
- **Distribution:** by asset type as a donut and by account as bars, both visible together. Unpriced or unknown values are marked separately, never shown as invented percentages (FR-014).
- **History:** a line chart of total wealth with a point at every update and every month end. Nothing is backfilled and gaps stay visible (FR-015).
- UI/UX design work uses the ui-ux-pro-max skill ([DEC-037](../DECISION_LOG.md#dec-037-uiux-design-skill)).
- **Selected design (2026-12-09, layout changed by DEC-054):** direction A's calm mobile-banking style with a black dark theme by default; unknown values appear as a dashed outer arc, not a slice ([DEC-038](../DECISION_LOG.md#dec-038-selected-ui-design-direction)).

## Money and assets

| Topic | Decision |
|---|---|
| Reporting currency | Chosen per user in the first-run step, USD by default ([DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup)) (TRY, USD, EUR, GBP, JPY, KWD). Locked once records exist (FR-002). |
| MVP asset types | TL cash and deposits, USD, EUR, gold. |
| Gold units | Grams only, in a gold account that holds nothing else ([DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup)). Coins and karats are no longer offered. |
| Later assets | Funds, stocks, other currencies and precious metals, offered as options after the MVP, with prices fetched from an API. Not in the MVP. Fetched prices for the MVP assets are in ([DEC-052](../DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp)). |
| Prices | Fetched from Frankfurter for USD, EUR, TRY and gold, at most every 30 minutes when a page opens, or entered manually with a date when no fetched price exists ([DEC-052](../DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp)). A price older than 7 days is flagged as stale (OQ-003, price freshness only). |
| Precision and rounding | OQ-002 defaults: integer minor units; at most 8 fractional digits for quantities and prices; half-even rounding per holding; indicative monthly saving rounds up. |

## Recording and planning

- **Balance updates**, not transactions. The opening amount sets an account's starting balance; after that the balance changes through **Para ekle**, **Para çek** and recurring flows in the account's own unit, each saving the new balance and its movement together (FR-037/038, [DEC-040](../DECISION_LOG.md#dec-040-account-money-flow-and-recurring-flows), [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup)). No form asks for a new total or a manual classification. Transaction-by-transaction entry stays deferred (DEC-020).
- **Goals are in the MVP:** linked to one or more accounts, with a target, a deadline, a progress bar and an indicative monthly saving. Funds are never locked.
- **Optional profile:** estimated monthly income and expenses shown as a labeled estimate. An empty profile never blocks anything.

## Reports and reminders

- A saved monthly report for the previous month inside the app.
- A reminder email 3 days before the user's chosen day. It carries no financial details, only a link to the app. The SMTP provider is chosen before TASK-020 (OQ-009, [DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification)).

## Sessions

- **User:** a **Beni hatırla** option. When checked, the user stays signed in until they sign out. After **30 days without use** the password is required again; each visit restarts the 30 days. Signing out ends remember-me. Unchecked, the session ends when the browser closes ([TASK-036](../planning/BACKLOG.md), issue #40).
- **Admin:** no remember-me. The session ends when the browser closes, and WebAuthn is required at each sign-in (DEC-034).

## Operations

- **Backups (OQ-006):** daily, encrypted, copied off the Pi (external disk or cloud storage), kept for 30 days, with a restore rehearsal every month. Accepted data loss is at most one day. The recovery time objective stays open.

## Later additions

Add new dated sections below.

### 2026-12-10 — Account money flow (DEC-040)

- **Account page:** opening an account from Hesaplar shows its balance and only its own money flow, starting with the opening balance.
- **Para ekle / Para çek:** updates that account's balance and records the movement together, dated today, in the account's own unit: a USD account adds USD and a gold account adds grams ([DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup)).
- **Recurring flow:** a weekly flow, or a monthly flow on day 1–28, in or out. It is added by itself on its day, without asking, and marked **otomatik**. The user can undo an entry (**Geri al**) and edit or stop a flow (DEC-041). Days that pass while its account is archived are not added afterwards ([DEC-049](../DECISION_LOG.md#dec-049-recurring-flow-notification-and-price-preparation-choices)).
- **Notifications:** a list inside the app says when a recurring flow was added or could not be added. Stock and currency notifications come later (DEC-041).

### 2026-12-22 — Goals (DEC-053)

- **Placement:** goals on the main screen and a separate **Hedefler** page.
- **Rules:** a goal needs an existing account, a past deadline is shown as overdue, and closing a goal is final.
- **Archive:** a linked account in the archive is shown as not counted and counts again when it leaves the archive.

### 2026-12-23 — Profile, export and monthly report (DEC-055)

- **Profil:** optional monthly income and expense estimates, opened from the top of every page. After 30 days without a review the page asks to check them; saving the form is the review.
- **Export:** the user downloads their own records from Profil as one ZIP of CSV files. It is not a backup.
- **Raporlar:** a sixth section. A button makes the report of the previous month; making it again keeps the earlier one. It shows the most complete goal and folds the others below it; the profile estimates are not part of it.
