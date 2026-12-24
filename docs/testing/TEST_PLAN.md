# Finance Tracker — Test Plan

Status: Cases remain Planned — Not Executed except the explicitly recorded historical/scoped evidence and deferred/superseded cases. M-009 is Completed — Accepted; see [closure evidence](M-009_CLOSURE.md). No application tests were rerun for this closure documentation. A mapping alone establishes neither execution nor acceptance.

## Strategy, environments and fixtures

Use exact unit fixtures for domain rules, synthetic multi-user PostgreSQL integration tests for ownership/transactions/concurrency, fake SMTP/Gemini boundaries, system deployment/recovery checks and owner usability demonstrations. Tests accompany each leaf; final system testing does not replace focused work.

Prototype M-009 uses current supported Linux/Python development environment, standard Django login and disposable SQLite with synthetic balances (e.g. account Example Savings, USD scale 2, 1000.00). The example currency is not an owner default. No production identity, financial data, cloud service or public exposure. Reuse its models/templates/services; SQLite success never establishes PostgreSQL behavior.

Full fixtures use two ordinary Users and a separate Admin, multiple owned accounts/assets, cash 1000 plus 10 units at 20, missing/stale observations, invalid/replayed updates and goals. Attribution fixture: start 10000, end 11200, confirmed net contribution 1000 -> supported residual 200; omit confirmation/flows or change coverage -> unknown. Dates/clocks and timezone boundaries are explicit. PostgreSQL tests use isolated disposable databases, never a personal dataset. No automatic destructive cleanup against shared data.

Intended system environment: Raspberry Pi 5 (8 GB), CasaOS, Docker Compose and Cloudflare Tunnel/HTTPS. TASK-024 verifies versions/ARM64/storage assumptions before TASK-020 separately authorized rehearsal. Proposed performance fixture is 10 users/3 active sessions, 10000 observations, 200 holdings and 20 goals per user; the read and write thresholds are approved ([DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification)). Do not extrapolate x86 evidence to the Pi.

Use fake external services by default. Live checks need explicit consent, synthetic payloads and owner credentials/destinations; a later Gemini call additionally needs exact request-specific approval. Email tests inspect the complete subject/body/links and verify no financial content or bearer report access.

## Entry and exit gates

- **M-009 entry:** TASK-001 accepted; only task-local prototype decisions needed. No full foundation/infrastructure gate. Exit requires P1-01–P1-06, TC-053 and the prototype portion of TC-039, actual results and owner demonstration. Standard development login is not release MFA/session acceptance.
- **M-001/M-001A:** Full foundation, then W1-01–W1-04 including synthetic PostgreSQL recovery. Still no real users or sensitive data.
- **M-004/M-008:** Qualified wealth, movement attribution, goals/profile/export, then saved reports/reminders with missing data and failures. All work remains synthetic.
- **M-007:** Every MVP Must requirement passes applicable financial, authorization, MFA, privacy, PostgreSQL integrity/concurrency, backup/recovery and deployment checks; owner accepts; no unresolved mandatory defect. Real users/sensitive data wait for this gate and applicable authorization.
- **Later Gemini:** Explicitly separate cases and acceptance outside MVP. Deferred ledger/Telegram cases do not gate initial release.

Record revision/build, environment, fixture, command, actual result, evidence and limitations for each executed scenario. Broad cases can be partly exercised; never mark the whole case passed from a subset.

## Historical TASK-001 evidence

Integration commit `5052b5b` records owner-accepted `475492a`, 58 pytest passes in 0.80 s and successful pip check on Linux x86_64/Python 3.14.8. Initial sandbox attempt passed 57 but could not open the loopback socket; permitted rerun passed 58. This is historical evidence, **not execution during this revision**.

The runtime tests cover original setup subsets of TC-001/002/037/038/041/044. Requirements/cases now amended for Django/PostgreSQL/release remain planned; that evidence cannot establish their new behavior. No fresh-host install, physical LAN-device checks or new manual browser acceptance was run for the integration.

## Case catalog

### TC-001 — Deployment configuration

- **Level / release:** Integration / MVP.
- **Requirements:** FR-001.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Missing optional credentials do not block core startup; errors redact secrets; development and release settings are distinct.
- **Status:** Executed as a whole case through the tests that [TASK-019](TASK-019_REVIEW.md) lists; owner accepted 2026-12-24. Earlier scoped subsets were exercised by TASK-001 at `5052b5b`, [TASK-022A](TASK-022A_REVIEW.md) at `18c1066` and [TASK-022B](TASK-022B_REVIEW.md) at `a338168`.

### TC-002 — Per-user reporting currency

- **Level / release:** Integration / MVP.
- **Requirements:** FR-002.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Two users may choose different currencies; changing a used currency is rejected. Prototype fixtures explicitly choose a synthetic example currency.
- **Status:** Executed as a whole case through the tests that [TASK-019](TASK-019_REVIEW.md) lists; owner accepted 2026-12-24. Earlier scoped subsets were exercised by TASK-001 at `5052b5b`. Scoped subset exercised by [TASK-003](TASK-003_REVIEW.md): reporting-currency lock only (service and PostgreSQL trigger); requires PostgreSQL 17.

### TC-003 — Account management

- **Level / release:** Integration / MVP.
- **Requirements:** FR-003.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Names are unique within an owner; history survives archive; archival changes comparison coverage and cannot manufacture savings.
- **Status:** Executed as a whole case through the tests that [TASK-019](TASK-019_REVIEW.md) lists; owner accepted 2026-12-24. Earlier scoped subset exercised by [TASK-004B](TASK-004B_REVIEW.md): rename with per-owner uniqueness, reversible archive that keeps history and leaves the current total, ownership and replay. [TASK-010](TASK-010_REVIEW.md) adds the comparison: a different set of accounts makes the attribution unknown; owner accepted 2026-12-22.

### TC-004 — Asset definitions

- **Level / release:** Integration / MVP.
- **Requirements:** FR-004.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Referenced units cannot be silently changed; instruments with history retain their identity; foreign holdings use manual reporting-currency prices.
- **Status:** Executed as a whole case through the tests that [TASK-019](TASK-019_REVIEW.md) lists; owner accepted 2026-12-24. Earlier scoped subset exercised by [TASK-004A2](TASK-004A2_REVIEW.md): asset combinations, ownership and the referenced-unit lock (PostgreSQL); foreign prices came with [TASK-008A](TASK-008A_REVIEW.md). [TASK-004B](TASK-004B_REVIEW.md) keeps assets without rename or archive by owner decision, so the lock is the identity rule.

### TC-005 — Dated manual prices

- **Level / release:** Integration / MVP.
- **Requirements:** FR-005.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Future, nonfinite or invalid prices fail; historical valuations never use a price effective after the valuation date.
- **Status:** Executed for [TASK-008A](TASK-008A_REVIEW.md) — Passed; owner accepted 2026-12-22.

### TC-006 — Holding transactions

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** FR-006.
- **Setup and steps:** Retained original test concept; see baseline 5052b5b for original steps.
- **Expected result:** Deferred capability is not an MVP acceptance prerequisite.
- **Status:** Deferred — Not Executed.

### TC-007 — Income recording

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** FR-007.
- **Setup and steps:** Retained original test concept; see baseline 5052b5b for original steps.
- **Expected result:** Deferred capability is not an MVP acceptance prerequisite.
- **Status:** Deferred — Not Executed.

### TC-008 — Expense recording

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** FR-008.
- **Setup and steps:** Retained original test concept; see baseline 5052b5b for original steps.
- **Expected result:** Deferred capability is not an MVP acceptance prerequisite.
- **Status:** Deferred — Not Executed.

### TC-009 — Record correction and deletion

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** FR-009.
- **Setup and steps:** Retained original test concept; see baseline 5052b5b for original steps.
- **Expected result:** Deferred capability is not an MVP acceptance prerequisite.
- **Status:** Deferred — Not Executed.

### TC-010 — Account transfers

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** FR-010.
- **Setup and steps:** Retained original test concept; see baseline 5052b5b for original steps.
- **Expected result:** Deferred capability is not an MVP acceptance prerequisite.
- **Status:** Deferred — Not Executed.

### TC-011 — Valuation completeness

- **Level / release:** Integration / MVP.
- **Requirements:** FR-011.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Unpriced holdings make totals incomplete; carrying a value forward does not refresh it; missing values never become assumed zero.
- **Status:** Executed for [TASK-008A](TASK-008A_REVIEW.md) — Passed; owner accepted 2026-12-22.

### TC-012 — Tracked wealth totals

- **Level / release:** Integration / MVP.
- **Requirements:** FR-012.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Cash 1000 plus 10 units priced at 20 equals 1200; goal links add nothing; liabilities are explicitly excluded; incomplete totals are qualified.
- **Status:** Executed for [TASK-008A](TASK-008A_REVIEW.md) except goal links — Passed; owner accepted 2026-12-22. Goal links exercised by [TASK-029](TASK-029_REVIEW.md); owner accepted 2026-12-23. The pure rules were exercised by [TASK-002](TASK-002_REVIEW.md).

### TC-013 — Monthly cash-flow reporting

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** FR-013.
- **Setup and steps:** Retained original test concept; see baseline 5052b5b for original steps.
- **Expected result:** Deferred capability is not an MVP acceptance prerequisite.
- **Status:** Deferred — Not Executed.

### TC-014 — Portfolio distribution

- **Level / release:** Integration / MVP.
- **Requirements:** FR-014.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Distribution sums to that subtotal; unknown values appear separately; empty or zero-value portfolios show guidance rather than invented percentages.
- **Status:** Exercised by [TASK-008B](TASK-008B_REVIEW.md); owner accepted 2026-12-22. Both distributions on the main screen exercised by [TASK-045](TASK-045_REVIEW.md); owner accepted 2026-12-23.

### TC-015 — Historical wealth

- **Level / release:** Integration / MVP.
- **Requirements:** FR-015.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** No current balance is backfilled into an earlier date; missing history remains missing; corrections may create a new snapshot revision, not overwrite an accepted snapshot.
- **Status:** Exercised by [TASK-010](TASK-010_REVIEW.md); owner accepted 2026-12-22.

### TC-016 — Savings goals

- **Level / release:** Integration / MVP.
- **Requirements:** FR-016.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Validate positive targets; allow overdue goals with a clear state; closing a goal releases its account links, not cash.
- **Status:** Exercised by [TASK-011](TASK-011_REVIEW.md) and [TASK-029](TASK-029_REVIEW.md) (release of account links); owner accepted 2026-12-23.

### TC-017 — Savings reservations

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** FR-017.
- **Setup and steps:** Retained original test concept; see baseline 5052b5b for original steps.
- **Expected result:** Deferred capability is not an MVP acceptance prerequisite.
- **Status:** Deferred — Not Executed.

### TC-018 — Goal progress

- **Level / release:** Integration / MVP.
- **Requirements:** FR-018.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Each account supports at most one active goal; withdrawal or falling value can reduce progress; missing/stale values qualify progress.
- **Status:** Exercised by [TASK-029](TASK-029_REVIEW.md); owner accepted 2026-12-23.

### TC-019 — Indicative monthly savings

- **Level / release:** Integration / MVP.
- **Requirements:** FR-019.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Gap 1.00 over three opportunities rounds upward to 0.34 at scale 2; funded gives zero; overdue underfunded gives overdue, not division by zero; incomplete valuation qualifies the result.
- **Status:** Exercised by [TASK-002](TASK-002_REVIEW.md) (pure rule) and [TASK-013](TASK-013_REVIEW.md) (goals, accounts and pages); owner accepted 2026-12-23.

### TC-020 — Savings explanations

- **Level / release:** Integration / Later Gemini.
- **Requirements:** FR-020.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Explain reported contributions and unknown attribution honestly; estimates are not actual spending; Gemini cannot alter computed values.
- **Status:** Planned — Not Executed.

### TC-021 — Goal feasibility explanations

- **Level / release:** Integration / Later Gemini.
- **Requirements:** FR-021.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Context preserves stale/missing-data warnings and includes profile estimates only when approved; goals and balances remain unchanged.
- **Status:** Planned — Not Executed.

### TC-022 — AI summaries

- **Level / release:** Integration / Later Gemini.
- **Requirements:** FR-022.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Output is labeled unverified explanation and cannot become an authoritative saved financial figure.
- **Status:** Planned — Not Executed.

### TC-023 — Financial explanation questions

- **Level / release:** Integration / Later Gemini.
- **Requirements:** FR-023.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Requests for specific security recommendations receive an explanation-only boundary; no SQL, payments, trades or writes can execute.
- **Status:** Planned — Not Executed.

### TC-024 — Per-request Gemini consent

- **Level / release:** Integration / Later Gemini.
- **Requirements:** FR-024.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Cancel makes zero calls; changed context/question invalidates consent; replay cannot consume approval twice; labels, notes and credentials are excluded from generated context.
- **Status:** Planned — Not Executed.

### TC-025 — Authorized Telegram destination

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** FR-025.
- **Setup and steps:** Retained original test concept; see baseline 5052b5b for original steps.
- **Expected result:** Deferred capability is not an MVP acceptance prerequisite.
- **Status:** Deferred — Not Executed.

### TC-026 — Scheduled Telegram summaries

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** FR-026.
- **Setup and steps:** Retained original test concept; see baseline 5052b5b for original steps.
- **Expected result:** Deferred capability is not an MVP acceptance prerequisite.
- **Status:** Deferred — Not Executed.

### TC-027 — Goal reminders and updates

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** FR-027.
- **Setup and steps:** Retained original test concept; see baseline 5052b5b for original steps.
- **Expected result:** Deferred capability is not an MVP acceptance prerequisite.
- **Status:** Deferred — Not Executed.

### TC-028 — Notification preferences

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** FR-028.
- **Setup and steps:** Retained original test concept; see baseline 5052b5b for original steps.
- **Expected result:** Deferred capability is not an MVP acceptance prerequisite.
- **Status:** Deferred — Not Executed.

### TC-029 — Operator backup

- **Level / release:** Integration / MVP.
- **Requirements:** FR-029.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Operator procedure verifies a backup independently; ordinary Users and application Admin cannot download a whole-system backup.
- **Status:** Exercised with synthetic data on PostgreSQL 17 by [TASK-007A](TASK-007A_REVIEW.md); owner accepted 2026-12-22. Schedule, off-device copy and retention belong to TASK-020.

### TC-030 — Validated operator restore

- **Level / release:** Integration / MVP.
- **Requirements:** FR-030.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Invalid candidates leave live data intact; stop writers, verify restored ownership/figures, invalidate sessions and pause outbound jobs before reviewed resumption.
- **Status:** Exercised by [TASK-007A](TASK-007A_REVIEW.md), except paused outbound jobs: none exist before TASK-032 and TASK-033, so only recurring flows are shown not to post twice. Owner accepted 2026-12-22. [TASK-007B](TASK-007B_REVIEW.md) repeats it with goals, a profile, history, a suspended User and an Admin key; owner accepted 2026-12-23. [TASK-032](TASK-032_REVIEW.md) adds the pause of the report schedules after a restore and an undo, and the reviewed resumption; owner accepted 2026-12-24.

### TC-031 — Private CSV export

- **Level / release:** Integration / MVP.
- **Requirements:** FR-031.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** No other user, credentials or tokens appear; neutralize spreadsheet formulas; CSV is not a disaster-recovery backup.
- **Status:** Exercised by [TASK-007B](TASK-007B_REVIEW.md); owner accepted 2026-12-23. The files were not opened in Excel.

### TC-032 — Durable integration-independent core

- **Level / release:** Integration / MVP.
- **Requirements:** FR-032.
- **Setup and steps:** Use isolated synthetic users, fixed dates and exact fixtures; exercise success, rejection and ownership paths.
- **Expected result:** Committed observations survive restart; failed updates roll back; remote access depends on WAN/tunnel, but domain calculations require no external API.
- **Status:** Planned — Not Executed.

### TC-033 — Competing reservations and cash debits

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** Historical superseded profile; baseline 5052b5b.
- **Setup and steps:** Retained historical case; original specification is in baseline 5052b5b.
- **Expected result:** Superseded/deferred; revised paths are tested under TC-053 and TC-058 through TC-073.
- **Status:** Superseded / Deferred — Not Executed.

### TC-034 — Corrupt/incompatible PostgreSQL restore

- **Level / release:** Integration / MVP.
- **Requirements:** FR-030, NFR-011.
- **Setup and steps:** Restore corrupt and unsupported candidates into an isolated rehearsal environment.
- **Expected result:** Live records and ownership remain intact; candidate is rejected before replacement.
- **Status:** Exercised by [TASK-007A](TASK-007A_REVIEW.md) on a disposable PostgreSQL 17; owner accepted 2026-12-22.

### TC-035 — Decimal valuation and rounding

- **Level / release:** Unit / MVP.
- **Requirements:** FR-012, NFR-012.
- **Setup and steps:** Test 0.10+0.20, minor-unit scaling and boundary per-holding products.
- **Expected result:** Exact results match approved OQ-002 policy; no binary floats or silent input rounding.
- **Status:** Executed as a whole case through the tests that [TASK-019](TASK-019_REVIEW.md) lists; owner accepted 2026-12-24. Earlier scoped subset exercised by [TASK-002](TASK-002_REVIEW.md): pure parsing and per-holding half-even rounding with the OQ-002 defaults (0.10+0.20, scales, ties, overflow); persistence and the database scale are covered by the PostgreSQL tests.

### TC-036 — Canceled, stale and replayed Gemini consent

- **Level / release:** Integration / Later Gemini.
- **Requirements:** FR-024, NFR-003.
- **Setup and steps:** Cancel; change context; approve once and replay using a fake adapter.
- **Expected result:** Zero canceled/stale calls; at most one call per exact approval; no financial writes.
- **Status:** Planned — Not Executed.

### TC-037 — Trusted-device unauthenticated LAN boundary

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** Historical superseded profile; baseline 5052b5b.
- **Setup and steps:** Retained historical case; original specification is in baseline 5052b5b.
- **Expected result:** Superseded/deferred; revised paths are tested under TC-053 and TC-058 through TC-073.
- **Status:** Superseded / Deferred — Not Executed.

### TC-038 — Secret and financial-data exclusion

- **Level / release:** System / MVP.
- **Requirements:** FR-001, FR-031, NFR-002.
- **Setup and steps:** Use synthetic sentinel secrets, notes, prompts, exports and backups; inspect tracked paths, ignore rules and logs.
- **Expected result:** No seeded credentials/financial payloads leak into Git or logs; private data paths stay restricted.
- **Status:** Executed as a whole case through the tests that [TASK-019](TASK-019_REVIEW.md) lists; owner accepted 2026-12-24. Earlier scoped subsets were exercised by TASK-001 at `5052b5b`, [TASK-022A](TASK-022A_REVIEW.md) at `18c1066` and [TASK-022B](TASK-022B_REVIEW.md) at `a338168`. [TASK-019](TASK-019_REVIEW.md) adds checks of the tracked files and of the request log; owner accepted 2026-12-24.

### TC-039 — Dashboard and form usability

- **Level / release:** Acceptance / MVP.
- **Requirements:** FR-003, FR-037, NFR-004.
- **Setup and steps:** Owner follows visible navigation and labels to sign in, create a synthetic account and find its balance on a desktop and narrow viewport.
- **Expected result:** Clean readable cards, visible currency/value, clear active navigation, labeled intuitive form, preserved input and understandable errors/empty/success states; no horizontal clipping of essential controls.
- **Status:** Prototype usability subset passed and owner-accepted at `6c937a6`; broader release scenarios remain Planned — Not Executed. See [closure evidence](M-009_CLOSURE.md). The new main screen and page layout are exercised by [TASK-045](TASK-045_REVIEW.md); owner accepted 2026-12-23.

### TC-040 — Atomic update and restart

- **Level / release:** Integration / MVP.
- **Requirements:** FR-037, FR-038, FR-049, NFR-005, FR-032.
- **Setup and steps:** Inject failure between observations/movements/guard writes; separately commit and restart.
- **Expected result:** No partial update; committed exact observations and annotations survive.
- **Status:** Planned — Not Executed as a whole case. Scoped subsets were exercised by [TASK-004A1](TASK-004A1_REVIEW.md) at `6c937a6`. Scoped subset exercised by [TASK-003](TASK-003_REVIEW.md): atomic multi-account update, injected-failure rollback and replay on PostgreSQL; requires PostgreSQL 17. [TASK-019](TASK-019_REVIEW.md) injects a failure into money flow, undo and classified update on PostgreSQL; a restart of the database process stays with TASK-020; owner accepted 2026-12-24.

### TC-041 — Independent financial domain

- **Level / release:** Unit / MVP.
- **Requirements:** FR-012, FR-019, FR-039, NFR-006.
- **Setup and steps:** Run pure calculations with injected dates and no UI/ORM/provider initialization.
- **Expected result:** Deterministic results without Django models, Streamlit, credentials or network.
- **Status:** Executed as a whole case through the tests that [TASK-019](TASK-019_REVIEW.md) lists; owner accepted 2026-12-24. Earlier scoped subsets were exercised by TASK-001 at `5052b5b` and [TASK-022B](TASK-022B_REVIEW.md) at `a338168`; and [TASK-002](TASK-002_REVIEW.md) (scoped subset: the pure `finance_rules` module imports without Django, streamlit, requests, sqlite3, socket, http.client or urllib.request and takes dates and instants as arguments; no persistence, UI or provider path).

### TC-042 — Pi workload performance

- **Level / release:** System / MVP.
- **Requirements:** NFR-007.
- **Setup and steps:** On intended host exercise 10 synthetic users and 3 active sessions with the proposed per-user fixture.
- **Expected result:** Record real host/versions/read/write timings; compare with approved OQ-003 thresholds without claiming unmeasured support.
- **Status:** Planned — Not Executed. [TASK-024](TASK-024_REVIEW.md) recorded host and version facts only (accepted 2026-12-07); no timings were measured there. The thresholds are approved (DEC-056). [TASK-019](TASK-019_REVIEW.md) measured a development computer, which is no evidence for the Pi; the measurement on the Pi belongs to TASK-020.

### TC-043 — Schema, numeric and ownership integrity

- **Level / release:** Integration / MVP.
- **Requirements:** FR-036, FR-037, FR-048, NFR-008, FR-004.
- **Setup and steps:** Against PostgreSQL try orphan/cross-owner references, negative/nonfinite/overflow values and competing goal links.
- **Expected result:** Atomic rejection, exact persistence and unique active account-goal links; SQLite prototype checks do not satisfy PostgreSQL acceptance.
- **Status:** Executed with the subsets below; owner accepted the last one 2026-12-24. Scoped subset exercised by [TASK-003](TASK-003_REVIEW.md): PostgreSQL same-owner composite FKs, append-only triggers, 64-bit boundary and migration from zero and from 0001; requires PostgreSQL 17. Competing goal links, their same-owner composite FKs and the single active link per account exercised by [TASK-029](TASK-029_REVIEW.md). [TASK-019](TASK-019_REVIEW.md) adds nonfinite and negative numbers in every numeric column; owner accepted 2026-12-24.

### TC-044 — Supported deployment rehearsal

- **Level / release:** System / MVP.
- **Requirements:** FR-047, NFR-009.
- **Setup and steps:** After separate authorization follow intended Pi/CasaOS/Compose procedure with synthetic fixtures; restart app/database/jobs.
- **Expected result:** Private persistent volumes, version compatibility, startup, restart and documented limitations have actual evidence; development server is not deployed.
- **Status:** Planned — Not Executed as a whole case. Scoped subsets were exercised by TASK-001 at `5052b5b`. [TASK-024](TASK-024_REVIEW.md) recorded intended-host facts and one synthetic runtime smoke test (accepted 2026-12-07); no deployment or restart was rehearsed.

### TC-045 — External failure matrix

- **Level / release:** Integration / MVP.
- **Requirements:** FR-042, FR-043, FR-024, NFR-010.
- **Setup and steps:** Fake SMTP and later Gemini timeout, auth, quota, transient and ambiguous outcomes.
- **Expected result:** Core and report generation continue; bounded/redacted failures; no blind ambiguous resend or background AI.
- **Status:** The email part is exercised by [TASK-033](TASK-033_REVIEW.md) with fakes, for the reminder; owner accepted 2026-12-24. The Gemini part is later.

### TC-046 — Backup consistency and recovery

- **Level / release:** System / MVP.
- **Requirements:** FR-029, FR-030, NFR-011.
- **Setup and steps:** Back up during synthetic writes; restore after stopping writers with safety backup and rollback path.
- **Expected result:** Coherent values/owners/snapshots restore; revoke sessions and pause jobs; measure approved recovery target and disclose recovery point.
- **Status:** Partly exercised by [TASK-007A](TASK-007A_REVIEW.md): consistency during writes, safety backup, swap and undo. [TASK-007B](TASK-007B_REVIEW.md) repeats it with the newer records and measures the time; owner accepted 2026-12-23. [TASK-032](TASK-032_REVIEW.md) adds paused report schedules; owner accepted 2026-12-24. [TASK-033](TASK-033_REVIEW.md) shows that a restored database does not send an old reminder again. Recovery targets and the recovery point wait for TASK-020.

### TC-047 — Numeric/date boundaries

- **Level / release:** Unit / MVP.
- **Requirements:** FR-002, FR-005, FR-019, NFR-012.
- **Setup and steps:** Exercise currency scales, excess precision, overflow, NaN/infinity, future observations, deadline today and overdue.
- **Expected result:** Reject invalid inputs; approved rounding/opportunity rules apply; no manufactured values.
- **Status:** Executed as a whole case through the tests that [TASK-019](TASK-019_REVIEW.md) lists; owner accepted 2026-12-24. Earlier scoped subsets were exercised by [TASK-004A1](TASK-004A1_REVIEW.md) at `6c937a6`; and [TASK-002](TASK-002_REVIEW.md) (pure currency scales, excess digits, overflow, NaN/infinity, half-even ties, deadline today/next year/overdue, local date across midnight and DST; future observations and persistence not covered). Deadline today, overdue, the owner's local midnight and the supported limit on goals and pages exercised by [TASK-013](TASK-013_REVIEW.md).

### TC-048 — Unauthorized Telegram and inbound commands

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** Historical superseded profile; baseline 5052b5b.
- **Setup and steps:** Retained historical case; original specification is in baseline 5052b5b.
- **Expected result:** Superseded/deferred; revised paths are tested under TC-053 and TC-058 through TC-073.
- **Status:** Superseded / Deferred — Not Executed.

### TC-049 — Untrusted Gemini output and advice boundary

- **Level / release:** Integration / Later Gemini.
- **Requirements:** FR-020, FR-021, FR-022, FR-023, FR-024, NFR-003.
- **Setup and steps:** Fake invented numbers, SQL/tool instructions and requests for specific security buy/sell advice.
- **Expected result:** No authoritative number/write changes; explanation boundary and labels retained; no claim that model text is guaranteed correct.
- **Status:** Planned — Not Executed.

### TC-050 — Historical ledger restatement and Telegram downtime

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** Historical superseded profile; baseline 5052b5b.
- **Setup and steps:** Retained historical case; original specification is in baseline 5052b5b.
- **Expected result:** Superseded/deferred; revised paths are tested under TC-053 and TC-058 through TC-073.
- **Status:** Superseded / Deferred — Not Executed.

### TC-051 — Atomic ledger opening replay

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** Historical superseded profile; baseline 5052b5b.
- **Setup and steps:** Retained historical case; original specification is in baseline 5052b5b.
- **Expected result:** Superseded/deferred; revised paths are tested under TC-053 and TC-058 through TC-073.
- **Status:** Superseded / Deferred — Not Executed.

### TC-052 — Original SQLite/Streamlit first-dashboard acceptance

- **Level / release:** Integration / Historical/deferred.
- **Requirements:** Historical superseded profile; baseline 5052b5b.
- **Setup and steps:** Retained historical case; original specification is in baseline 5052b5b.
- **Expected result:** Superseded/deferred; revised paths are tested under TC-053 and TC-058 through TC-073.
- **Status:** Superseded / Deferred — Not Executed.

### TC-053 — Early Working Prototype end to end

- **Level / release:** System + acceptance / MVP.
- **Requirements:** FR-001, FR-003, FR-034, FR-037, NFR-004, NFR-001.
- **Setup and steps:** Start on loopback without PostgreSQL/cloud credentials; sign in with synthetic identity, navigate, create a savings account, view cards/total, validate an error, log out and restart.
- **Expected result:** All P1-01 through P1-06 checks have evidence and owner demo. Synthetic records persist; anonymous access fails; no external calls; clean usable layout.
- **Status:** Passed — Owner Accepted for P1-01–P1-06 at `6c937a6`; synthetic local prototype only. See [closure evidence](M-009_CLOSURE.md).

### TC-054 — Invitation lifecycle

- **Level / release:** Integration / MVP.
- **Requirements:** FR-033, NFR-013.
- **Setup and steps:** Use valid, expired, revoked and replayed invitations; attempt open enrollment.
- **Expected result:** Only intended email can enroll once through a valid token; hashes/logs do not expose tokens; no public signup.
- **Status:** Executed as a whole case through the tests that [TASK-019](TASK-019_REVIEW.md) lists; owner accepted 2026-12-24. Earlier accepted scoped subset: [TASK-025B](TASK-025B_REVIEW.md) exercised the lifecycle with synthetic identities on SQLite and an operator command; [TASK-026](TASK-026_REVIEW.md) and [TASK-027](TASK-027_REVIEW.md) cover the Admin pages and MFA. [TASK-019](TASK-019_REVIEW.md) adds two parallel acceptances on PostgreSQL; owner accepted 2026-12-24.

### TC-055 — Authentication, recovery and session revocation

- **Level / release:** Integration / MVP.
- **Requirements:** FR-034, NFR-013.
- **Setup and steps:** Test login/logout, suspension, reset, throttling, secure-cookie/CSRF settings and attempted admin-induced takeover.
- **Expected result:** Release controls pass; generic reset goes to existing verified address; revoked identity/session cannot access private data.
- **Status:** Planned — Not Executed as a whole case; not accepted. Accepted scoped subset: [TASK-025B](TASK-025B_REVIEW.md) covers suspension, reset, throttling and cookie/CSRF settings on SQLite; mail delivery is not covered. [TASK-026](TASK-026_REVIEW.md) and [TASK-027](TASK-027_REVIEW.md) cover the Admin pages and MFA. [TASK-019](TASK-019_REVIEW.md) adds parallel resets, suspension during a reset and parallel failed sign-ins on PostgreSQL; owner accepted 2026-12-24. Client-address resolution for the auth throttles is assigned to TASK-020 acceptance by DEC-031. Scoped subset: [TASK-036](TASK-036_REVIEW.md) covers remember-me session lifetime (browser-close, 30-day idle renewal, Admin exclusion, revocation) on SQLite; executed, owner accepted on 2026-12-09 (`v0.7.1`). Earlier subsets were exercised by [TASK-025A](TASK-025A_REVIEW.md) at `d27f06b`.

### TC-056 — Admin MFA and recovery

- **Level / release:** Integration / MVP.
- **Requirements:** FR-051, NFR-013.
- **Setup and steps:** Try Admin operations before enrollment/challenge, after enrollment and after factor recovery.
- **Expected result:** MFA is required; recovery is controlled and invalidates sessions; it grants no financial access.
- **Status:** Executed — Passed for the [TASK-027](TASK-027_REVIEW.md) revision on SQLite with a faked WebAuthn boundary, a software-authenticator library round trip and a headless-browser run with a virtual authenticator; owner accepted and integrated on 2026-12-08 (`v0.7.0`). Physical keys, PostgreSQL and the release origin remain unverified.

### TC-057 — Admin/User access matrix

- **Level / release:** Integration / MVP.
- **Requirements:** FR-035, FR-036, NFR-013.
- **Setup and steps:** Try direct URLs, forged owner/role fields, financial admin registration, password/email replacement and impersonation.
- **Expected result:** Admin and other Users cannot access financial contents or assume another identity; normal permitted administration works.
- **Status:** Executed — Passed for the [TASK-026](TASK-026_REVIEW.md) revision on SQLite; owner accepted and integrated 2026-12-08. [TASK-019](TASK-019_REVIEW.md) covers every later route with an id on PostgreSQL; owner accepted 2026-12-24.

### TC-058 — All financial ownership paths

- **Level / release:** Integration / MVP.
- **Requirements:** FR-036, NFR-008, FR-031, NFR-013.
- **Setup and steps:** Exercise user A/B read/write, report, export, goal link, cache and scheduler paths using guessed IDs and cross-owner references.
- **Expected result:** No cross-user values, existence details or writes; server owner context and database relationships agree.
- **Status:** Executed as a whole case by [TASK-019](TASK-019_REVIEW.md) on PostgreSQL: every route with an id, ids inside forms, pages, export and job rows; owner accepted 2026-12-24. There is no application cache. Earlier scoped subsets were exercised by [TASK-004A1](TASK-004A1_REVIEW.md) at `6c937a6`. Scoped subset exercised by [TASK-003](TASK-003_REVIEW.md): cross-owner raw-insert rejection and foreign-id indistinguishability for balance observations only; requires PostgreSQL 17. [TASK-007B](TASK-007B_REVIEW.md) covers the export path, [TASK-031](TASK-031_REVIEW.md) the report paths and [TASK-032](TASK-032_REVIEW.md) the scheduler path.

### TC-059 — Manual observations and revisions

- **Level / release:** Integration / MVP.
- **Requirements:** FR-037, FR-049.
- **Setup and steps:** Save opening cash/holdings, revise a balance with reason, remove a holding through zero observation and reopen history.
- **Expected result:** No transaction ledger is required; opening adds no contribution, original is retained, account total is not added twice.
- **Status:** Executed as a whole case through the tests that [TASK-019](TASK-019_REVIEW.md) lists; owner accepted 2026-12-24. Earlier scoped subsets were exercised by [TASK-004A1](TASK-004A1_REVIEW.md) at `6c937a6`; [TASK-004A2](TASK-004A2_REVIEW.md) added cash and holding revisions with reason and zero closing; [TASK-004B](TASK-004B_REVIEW.md) shows the revision history with superseded rows and reasons. [TASK-019](TASK-019_REVIEW.md) repeats it on PostgreSQL within one story with figures worked out by hand; owner accepted 2026-12-24.

### TC-060 — Savings classification and internal movements

- **Level / release:** Integration / MVP.
- **Requirements:** FR-038.
- **Setup and steps:** Save balance 11200 with reported contribution 1000 after baseline 10000; also withdraw, transfer between tracked accounts and leave classification absent.
- **Expected result:** Balance is 11200, not 12200; external net flows are signed once; internal net is zero; absent classification remains incomplete.
- **Status:** Executed for [TASK-028](TASK-028_REVIEW.md) — Passed; owner accepted 2026-12-20. `tests/django/test_movements.py` covers the 10000/11200/1000 example, withdrawal, internal transfer between tracked accounts (net zero) and absent classification (attribution unknown). [TASK-019](TASK-019_REVIEW.md) repeats it on PostgreSQL within one story with figures worked out by hand; owner accepted 2026-12-24.

### TC-061 — Known and unknown attribution

- **Level / release:** Integration / MVP.
- **Requirements:** FR-039.
- **Setup and steps:** Compare valid endpoints with complete movements, then omit flows, change scope, stale a price, revise a source and provide an unknown-value in-kind contribution.
- **Expected result:** Only complete comparable data yields supported residual 200 in the 10000/11200/1000 example; other cases show unknown, never automatic profit/return.
- **Status:** Exercised by [TASK-010](TASK-010_REVIEW.md); owner accepted 2026-12-22. [TASK-019](TASK-019_REVIEW.md) repeats it on PostgreSQL within one story with figures worked out by hand; owner accepted 2026-12-24.

### TC-062 — Optional profile estimates

- **Level / release:** Integration / MVP.
- **Requirements:** FR-040, FR-050.
- **Setup and steps:** Omit profile; add estimates; view; confirm unchanged; edit.
- **Expected result:** Core/reports work without profile; views do not refresh review date; estimates never create balances or actual savings.
- **Status:** Exercised by [TASK-030](TASK-030_REVIEW.md); owner accepted 2026-12-23. [TASK-031](TASK-031_REVIEW.md) exercises the report step.

### TC-063 — Scheduler dates, downtime and replay

- **Level / release:** Integration / MVP.
- **Requirements:** FR-041, FR-043.
- **Setup and steps:** Inject month/year/DST boundaries, missed periods, parallel ticks, schedule edits and retry after report commit.
- **Expected result:** Approved OQ-005 occurrence policy holds; unique report per scheduled occurrence; no dependence on reminder success.
- **Status:** Exercised by [TASK-032](TASK-032_REVIEW.md) for reports and by [TASK-033](TASK-033_REVIEW.md) for the reminder; owner accepted 2026-12-24.

### TC-064 — Email content and failure privacy

- **Level / release:** Integration / MVP.
- **Requirements:** FR-042, NFR-003, NFR-010.
- **Setup and steps:** Inspect fake envelope, subject, body, links and logs; fail or ambiguously acknowledge SMTP.
- **Expected result:** Verified destination and generic text only; no financial data or report bearer tokens; reporting continues independently.
- **Status:** Exercised by [TASK-033](TASK-033_REVIEW.md) with fakes; owner accepted 2026-12-24. No real mail server was used.

### TC-065 — HTTPS/private origin boundary

- **Level / release:** System / MVP.
- **Requirements:** FR-047, NFR-001.
- **Setup and steps:** After authorization inspect Compose ports, database reachability, Tunnel ingress, host/proxy settings, session/CSRF behavior and authenticated report URLs.
- **Expected result:** Only intended HTTPS application ingress; database/origin not directly public; tunnel never replaces application authorization.
- **Status:** Planned — Not Executed.

### TC-066 — Saved monthly report with missing information

- **Level / release:** Integration / MVP.
- **Requirements:** FR-043.
- **Setup and steps:** Generate prior-local-month report with no fresh update, absent profile and failed email; reopen after correcting inputs.
- **Expected result:** Report still exists with warnings; prior values remain; optional regeneration creates a distinct revision behind owner authentication.
- **Status:** Exercised by [TASK-031](TASK-031_REVIEW.md), owner accepted 2026-12-23. [TASK-033](TASK-033_REVIEW.md) adds the failed email; owner accepted 2026-12-24.

### TC-067 — Update replay and concurrent edits

- **Level / release:** Integration / MVP.
- **Requirements:** FR-038, FR-049, NFR-005, NFR-008.
- **Setup and steps:** Replay identical and changed payload keys, race updates from two connections and restart between retries.
- **Expected result:** Same intent commits once; changed key reuse or stale version rejects atomically; deliberate equal-valued new updates are not deduplicated.
- **Status:** Planned — Not Executed. Scoped subset exercised by [TASK-003](TASK-003_REVIEW.md): replay, changed payload, stale version, same-key and opposite-order races from separate connections, and reconnect retry; requires PostgreSQL 17. [TASK-004A2](TASK-004A2_REVIEW.md) added holdings to the replay fingerprint and a same-key race that creates new assets. [TASK-028](TASK-028_REVIEW.md) added movement annotations to the fingerprint and showed that stored cash-only, set and add fingerprints still replay.

### TC-068 — Wealth dashboard and recovery acceptance

- **Level / release:** System + acceptance / MVP.
- **Requirements:** FR-011, FR-012, FR-029, FR-030, FR-037.
- **Setup and steps:** Exercise W1-01 through W1-04 using PostgreSQL synthetic fixtures; value, restart, back up and restore.
- **Expected result:** 128-hour milestone scope passes; full security/real-data release gate is still pending.
- **Status:** Planned — Not Executed. [TASK-004A2](TASK-004A2_REVIEW.md) exercised only the incomplete total for an unpriced holding. [TASK-007A](TASK-007A_REVIEW.md) exercised W1-03; [TASK-007B](TASK-007B_REVIEW.md) repeats it with the newer records. [TASK-019](TASK-019_REVIEW.md) adds the exact valuation on PostgreSQL through the web pages; the owner's demonstration of W1-01 to W1-04 stays open.

### TC-069 — Immutable coherent snapshots

- **Level / release:** Integration / MVP.
- **Requirements:** FR-015, FR-044.
- **Setup and steps:** Freeze endpoints/report while another session revises observations; request a date before any observation.
- **Expected result:** One coherent source version; saved values stay unchanged; no future data backfilled; source changes invalidate completeness assertion.
- **Status:** Exercised by [TASK-010](TASK-010_REVIEW.md) for snapshots; owner accepted 2026-12-22. [TASK-031](TASK-031_REVIEW.md) exercises the report steps; owner accepted 2026-12-23.

### TC-070 — CI controls

- **Level / release:** System / MVP.
- **Requirements:** FR-046.
- **Setup and steps:** Review/run applicable CI with synthetic fixtures and no deployment secrets.
- **Expected result:** Applicable tests/checks run; no automatic deploy or production credentials.
- **Status:** Executed — Passed for the TASK-023 revision; owner accepted and integrated at `a728464`. See the [TASK-023 review](TASK-023_REVIEW.md) and [ci.yml](../../.github/workflows/ci.yml). Since [TASK-003](TASK-003_REVIEW.md) the workflow runs the PostgreSQL tests as well and fails without a database. TASK-035 adds the ARM64 container workflow; see the [TASK-035 review](TASK-035_REVIEW.md).

### TC-071 — Goal value without reservations

- **Level / release:** Integration / MVP.
- **Requirements:** FR-018, FR-048, NFR-008.
- **Setup and steps:** Link account to goal; race a second assignment; withdraw/change value; close goal.
- **Expected result:** At most one active goal per account; progress can fall; no blocked withdrawal or new asset; close releases links only.
- **Status:** Exercised by [TASK-029](TASK-029_REVIEW.md); owner accepted 2026-12-23.

### TC-072 — Data freshness propagation

- **Level / release:** Integration / MVP.
- **Requirements:** FR-050, FR-011.
- **Setup and steps:** Carry forward observations, view pages, confirm profile unchanged, omit prices and generate snapshot/report.
- **Expected result:** Independent dates and missing/stale flags persist; only explicit review refreshes review time.
- **Status:** Executed for [TASK-008A](TASK-008A_REVIEW.md) for prices and holdings — Passed; owner accepted 2026-12-22. Snapshots exercised by [TASK-010](TASK-010_REVIEW.md); owner accepted 2026-12-22. The profile step is exercised by [TASK-030](TASK-030_REVIEW.md); owner accepted 2026-12-23. [TASK-031](TASK-031_REVIEW.md) exercises the report step.

### TC-073 — Sanitized health

- **Level / release:** Integration / MVP.
- **Requirements:** FR-045.
- **Setup and steps:** Admin inspects user/job/service/backup status with seeded private balances, filenames and prompts.
- **Expected result:** Only operational metadata appears; no financial contents or sensitive logs.
- **Status:** Executed — Passed for the [TASK-026](TASK-026_REVIEW.md) revision on SQLite; owner accepted and integrated 2026-12-08. Seeded account names and balances only: the backup row is a fixed text until TASK-020, because backups run outside the application; prompts do not exist. [TASK-032](TASK-032_REVIEW.md) replaces the fixed text on jobs with counts; owner accepted 2026-12-24.

### TC-074 — Bilingual Django interface

- **Level / release:** Acceptance / Unscheduled under TASK-034 and DEC-027.
- **Requirements:** NFR-004.
- **Setup and steps:** With synthetic data, open the interface without a stored choice, switch to English and back before and after sign-in, reload and navigate, submit valid and invalid account forms, and trigger error pages in both languages.
- **Expected result:** First visit renders Turkish; the explicit choice persists in the browser; in-scope pages, forms, validation and errors follow it and the HTML language matches; identical financial input yields equivalent persisted values and results in both languages.
- **Status:** Planned — Not Executed.

### TC-075 — Account money flow

- **Level / release:** Integration / MVP.
- **Requirements:** FR-052.
- **Setup and steps:** With two owners and several accounts, open one account holding 1000.00, add 200.00, withdraw 50.00, replay a submission, reuse its key with another amount, withdraw more than the balance, submit against a stale version, add twice concurrently, use an account whose balance is unknown, a USD and a gram-gold account adding and withdrawing in their own unit (DEC-048), and one with a future-dated observation, and request another owner's account.
- **Expected result:** The balance is 1150.00 and the page lists only that account's opening, addition and withdrawal. The opening is not a contribution. The replay changes nothing; every rejected request leaves data unchanged; the other owner's account is not found.
- **Status:** Executed for [TASK-041](TASK-041_REVIEW.md) — Passed; owner accepted 2026-12-20.

### TC-076 — Automatic recurring flows

- **Level / release:** Integration / MVP.
- **Requirements:** FR-053.
- **Setup and steps:** With an explicit clock, define a weekly and a monthly flow, reach due dates across month and year ends and the owner's timezone boundary, open the application late after several due dates, open it concurrently, record a balance dated on a due date, post an inflow and an equal outflow on one date from a zero balance, post an outflow above the balance and one on an unknown balance, undo entries with and without a later recorded balance, change the weekday, then edit and stop a flow and archive its account. Take a snapshot with a flow due.
- **Expected result:** Every due date posts once, in order, dated on its due date, and before the balance is used. The inflow posts before the outflow. An owner-recorded balance on or after the due date makes the occurrence fail. Failed ones change nothing, are not retried and do not stop the page. Undo removes the movement from counts and never changes a later recorded balance; saved snapshots stay and the affected attribution becomes unknown. Automatic entries leave the review date alone. The new weekday creates no past due date. Editing, stopping or archiving changes no recorded movement.
- **Status:** Executed for [TASK-042](TASK-042_REVIEW.md) — Passed; owner accepted 2026-12-22. [TASK-010](TASK-010_REVIEW.md) adds the step with history points.

### TC-077 — In-app notifications

- **Level / release:** Integration / MVP.
- **Requirements:** FR-054.
- **Setup and steps:** With two owners and an Admin, post and fail recurring occurrences, repeat the page load, mark notifications read, and request another owner's notifications.
- **Expected result:** One notification per occurrence; the unread count matches; other owners and the Admin see nothing; no email is sent.
- **Status:** Executed for [TASK-043](TASK-043_REVIEW.md) — Passed; owner accepted 2026-12-22.

### TC-078 — Single-unit accounts and first-run setup

- **Level / release:** Integration / MVP.
- **Requirements:** FR-003, FR-004, FR-037; [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup).
- **Setup and steps:** Sign in as a new synthetic user; skip the first-run step once and complete it once with another user, choosing a reporting currency and TRY, USD, EUR and gram-gold starting amounts. Open accounts of each unit, try to record a second unit or cash on a non-reporting-currency account through the service and on PostgreSQL, and try to change an account's unit.
- **Expected result:** The step appears once and can be skipped; the chosen currency locks after the first record. Each account holds only its unit; other units, coins, karats and unit changes are refused without writing. Non-reporting-currency accounts show their own amount and stay unknown in the total. Labels do not repeat the currency in every field.
- **Status:** Executed for [TASK-044](TASK-044_REVIEW.md) — Passed; owner accepted 2026-12-20.

### TC-079 — Fetched prices

- **Level / release:** Integration / MVP.
- **Requirements:** FR-055, FR-005.
- **Setup and steps:** With a fake provider and fixed clocks, open pages before and after 30 minutes, ask for a refresh, return changed, equal, invalid, late and missing rates, and enter a manual price for a fetched date.
- **Expected result:** One round per interval; only valid rates of the exact date are saved, with their source; a fetched price supersedes a manual one; failures leave pages working on saved prices; requests carry only currency codes and dates.
- **Status:** Exercised by [TASK-010](TASK-010_REVIEW.md); owner accepted 2026-12-22.

## Verification and regressions

Use this plan to select cases, fixtures, environments and verification evidence for the scoped change. Use the [testing guide](TESTING.md) for local commands and the [Definition of Done](../DEFINITION_OF_DONE.md) to report completion evidence. Identify the affected acceptance criterion and the scenario or subset exercised.

Run the prototype end-to-end/usable-layout subset first; full ownership/privacy and PostgreSQL scenarios follow their implementation tasks. Recheck affected exactness, movement/replay, source revision, snapshot immutability and export paths when their logic changes. Owner usability, Pi/proxy/volume and timed recovery checks require actual applicable environment evidence. No coverage percentage replaces financial/privacy invariants.

Document-only revisions use link/identifier/traceability/dependency/estimate/diff checks. They do not require launching the unchanged shell, installing Django/PostgreSQL/Docker/CasaOS, sending email, rendering unavailable diagrams or claiming application tests passed.
