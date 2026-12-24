# Finance Tracker — Development Backlog

Status: Owner-approved DEC-025 planning baseline. TASK-001, TASK-022A, TASK-025A, TASK-004A1, TASK-022B, TASK-023, TASK-024 and TASK-025B are Completed — Accepted and Integrated within their recorded scopes. M-009 is Completed — Accepted within the scope of the [M-009 closure record](../testing/M-009_CLOSURE.md), which covers its three prototype leaves. TASK-022B was accepted and integrated separately at `a338168`. Deferred/superseded work is not completed.

## Baseline and prototype allocation

Count remaining executable MVP leaves only: **328 hours**, including **16 hours** for M-009, **12 hours** for the design port added by [DEC-039](../DECISION_LOG.md#dec-039-design-port-tasks-in-the-baseline) and **22 hours** for account money flow and notifications under [DEC-040](../DECISION_LOG.md#dec-040-account-money-flow-and-recurring-flows) and [DEC-041](../DECISION_LOG.md#dec-041-automatic-recurring-flows-and-notifications), the **6-hour** TASK-004A2 re-estimate under [DEC-044](../DECISION_LOG.md#dec-044-holdings-scope-and-gold-karats), the **8-hour** TASK-044 under [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup), the **8-hour** TASK-010 re-estimate under [DEC-052](../DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp) and the **8-hour** TASK-045 under [DEC-054](../DECISION_LOG.md#dec-054-main-screen-as-the-hub). TASK-001's historical four-hour estimate is excluded from remaining effort and is not an actual-time claim. Later Gemini TASK-014/015 total 24 hours outside the MVP. Deferred tasks/future candidates and all rollups contribute zero additional hours.

| Package | Early prototype | Remaining portion | Total |
|---|---|---|---|
| Django foundation TASK-022 plus CI TASK-023 and compatibility TASK-024 | TASK-022A: 8 h | TASK-022B: 8 h; TASK-023: 6 h; TASK-024: 6 h | 28 h |
| Identity TASK-025 plus roles TASK-026 and MFA TASK-027 | TASK-025A: 4 h | TASK-025B: 16 h; TASK-026: 16 h; TASK-027: 12 h | 48 h |
| Design port under DEC-039 | — | TASK-039: 6 h; TASK-040: 6 h | 12 h |
| Rules, accounts, movements, valuation and history | TASK-004A1: 4 h | TASK-004A2: 8 h; TASK-004B: 4 h; TASK-002: 6 h; TASK-028: 6 h; TASK-008A/B: 6/2 h; TASK-010: 14 h | 50 h |
| Account money flow and notifications under DEC-040/041 | — | TASK-041: 8 h; TASK-042: 8 h; TASK-043: 6 h | 22 h |
| Single-unit accounts and first-run setup under DEC-048 | — | TASK-044: 8 h | 8 h |
| Main screen as the hub under DEC-054 | — | TASK-045: 8 h | 8 h |

The first three executable leaves are TASK-022A -> TASK-025A -> TASK-004A1. Full infrastructure, PostgreSQL hardening, CI, invitations and Admin MFA are not prerequisites to that local synthetic demonstration. Initial exact cash parsing belongs to that form; complete monetary policy remains TASK-002. Full real-user/sensitive-data admission still waits for M-007.

## Completed historical task

### TASK-001 — Runtime skeleton and local configuration

- **Status:** Completed — Accepted and Integrated, limited historical scope.
- **Priority / historical estimate:** Must / 4 h, not an actual-effort claim; excluded from the 328 h remaining.
- **Dependencies:** None.
- **Requirements (historical wording):** FR-001, FR-002, FR-032; NFR-001, NFR-002, NFR-006, NFR-009, scoped setup portions only.
- **Acceptance/evidence:** Commit `5052b5b` integrates accepted source `475492a`; its record states 58 pytest passes and successful pip check on Linux x86_64/Python 3.14.8. Not rerun in this documentation change. Existing package/configuration/Streamlit shell remains unchanged; no Django/financial/Pi acceptance is inferred.
- **Validation limitations:** Fresh host, physical LAN checks and new browser acceptance were not run for that integration. Replacing the shell is separate authorized work; do not reopen TASK-001 or count it twice.

## MVP executable leaves

### TASK-022A — Prototype Django shell and dashboard

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated.
- **WBS / estimate:** 1.4.1 / 8 h, focused tests and notes included.
- **Dependencies:** TASK-001.
- **Related requirements:** FR-001, FR-032, NFR-001, NFR-004; applicable tests in RTM.
- **Acceptance criteria:** Local Django package, final user-model foundation, Dashboard/Accounts navigation, clean template layout, readable account cards and synthetic-data banner work on loopback. No SPA/frontend framework or deployment. Include startup and navigation checks.
- **Decision gates:** None.
- **Accepted evidence:** Local main integration `18c1066`; see the [M-009 closure record](../testing/M-009_CLOSURE.md) for scoped verification and owner acceptance.

### TASK-025A — Prototype standard Django authentication

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated.
- **WBS / estimate:** 1.7.1 / 4 h, focused tests and notes included.
- **Dependencies:** TASK-022A.
- **Related requirements:** FR-034; applicable tests in RTM.
- **Acceptance criteria:** Locally provisioned synthetic identity can log in/out using Django hashing, sessions and CSRF; protected pages reject anonymous access. No public signup, invitation emails or claim of production security.
- **Decision gates:** None.
- **Accepted evidence:** Local main integration `d27f06b`; see the [M-009 closure record](../testing/M-009_CLOSURE.md) for scoped verification and owner acceptance.

### TASK-004A1 — Prototype account creation and balances

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated.
- **WBS / estimate:** 2.1.1.1 / 4 h, focused tests and notes included.
- **Dependencies:** TASK-025A.
- **Related requirements:** FR-003, FR-037, NFR-004, NFR-012 (prototype input subset only), TC-039, TC-053; applicable tests in RTM.
- **Acceptance criteria:** An intuitive form creates an owned savings account with exact nonnegative synthetic opening balance and clear currency; cards show the saved balance and total. Valid input survives errors; empty state explains next action. Refresh/restart retains records; owner demonstrates the complete path.
- **Decision gates:** None.
- **Accepted evidence:** Local main integration `6c937a6`; see the [M-009 closure record](../testing/M-009_CLOSURE.md) for scoped verification and owner acceptance.

### TASK-022B — Complete Django configuration and boundaries

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated.
- **WBS / estimate:** 1.4.2 / 8 h, focused tests and notes included.
- **Dependencies:** TASK-004A1.
- **Related requirements:** FR-001, NFR-002, NFR-006; applicable tests in RTM.
- **Acceptance criteria:** Complete separate development/release settings, private secrets handling, redacted configuration errors and service boundaries; retain working prototype UI. No infrastructure deployment.
- **Decision gates:** None.
- **Accepted evidence:** The owner accepted source revision `32b58c6`, integrated into local `main` at `a338168`. See the [TASK-022B review](../testing/TASK-022B_REVIEW.md) and integration record for historical verification.

### TASK-023 — GitHub Actions CI

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated.
- **WBS / estimate:** 1.5 / 6 h, focused tests and notes included.
- **Dependencies:** TASK-022B.
- **Related requirements:** FR-046; applicable tests in RTM.
- **Acceptance criteria:** Reviewed CI runs applicable synthetic checks without production secrets; add PostgreSQL integration coverage as persistence is introduced. No automatic deployment.
- **Decision gates:** None.
- **Accepted evidence:** On 2026-12-07 the owner accepted source revisions `c14f19e` and `2232f09` and approved integration into `main` at `a728464`. Hosted CI passed on the branch (run 47799774491) and on `main` (run 47801114129). See the [TASK-023 review](../testing/TASK-023_REVIEW.md). PostgreSQL coverage remains owed when a driver enters the lock.

### TASK-024 — Pi and deployment compatibility assessment

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated.
- **WBS / estimate:** 1.6 / 6 h, focused tests and notes included.
- **Dependencies:** TASK-022B.
- **Related requirements:** FR-047, NFR-007, NFR-009; applicable tests in RTM.
- **Acceptance criteria:** Check intended Pi 5 8 GB/CasaOS/Docker Compose/Cloudflare environment, ARM64 Python/dependency/image compatibility and storage assumptions using synthetic data. Record unsupported combinations; no silently selected OS/image versions or deployment.
- **Decision gates:** OQ-004, OQ-008 as acceptance gates. This task produces their evidence; they need not close before it starts.
- **Accepted evidence:** On 2026-12-07 the owner accepted source revisions `3150fdc` and `c1ee2ec` and approved integration into `main` at `88d72d5`. Hosted CI passed on the branch (runs 47805980519, 47814715525) and on `main` (run 47815345961). See the [TASK-024 review](../testing/TASK-024_REVIEW.md). Cloudflare routes/HTTPS, remaining runtime checks and the storage decision are deferred to TASK-020; driver and server selection to TASK-003/TASK-020. OQ-004 and OQ-008 stay open. Release-image packaging follows [DEC-030](../DECISION_LOG.md#dec-030-django-only-release-image).

### TASK-025B — Invite-only release authentication

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated.
- **WBS / estimate:** 1.7.2 / 16 h, focused tests and notes included.
- **Dependencies:** TASK-025A, TASK-022B.
- **Related requirements:** FR-033, FR-034, NFR-013; applicable tests in RTM.
- **Acceptance criteria:** Extend existing Django identity model to email/password membership, expiring hashed single-use invitations, verified-email reset, throttling, suspension/session revocation and secure-cookie/CSRF tests. Synthetic tests only.
- **Decision gates:** OQ-010.
- **Accepted evidence:** On 2026-12-07 the owner accepted source revisions `961fd6b` and `0c3d53e` and approved integration into `main` at `0a6dfa0`. Hosted CI passed on the branch (runs 47854863809, 47858850066) and on `main` (run 47860116876). Red independent review round 4 approved the whole branch diff. See the [TASK-025B review](../testing/TASK-025B_REVIEW.md). Interim choices follow [DEC-031](../DECISION_LOG.md#dec-031-interim-release-identity-choices): release invitations stay closed until TASK-026/027, and client-address resolution for throttles is TASK-020 acceptance. OQ-010 stays open.

### TASK-026 — Roles, ownership policy and private health

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated.
- **WBS / estimate:** 1.8 / 16 h, focused tests and notes included.
- **Dependencies:** TASK-025B.
- **Related requirements:** FR-035, FR-036, FR-045, NFR-001, NFR-013; applicable tests in RTM.
- **Acceptance criteria:** Admin/User access matrix, deny-by-default service guards and sanitized health views pass synthetic checks. No financial admin models, impersonation, arbitrary password changes or takeover through email/role edits. Financial-path isolation is completed by TASK-003 and verified by TASK-019.
- **Decision gates:** OQ-010.
- **Accepted evidence:** On 2026-12-08 the owner accepted source revisions `26a70f3` and `7db6e25` under DEC-032 and approved integration into `main`. Hosted CI passed at `7db6e25` (run 48077012535). See the [TASK-026 review](../testing/TASK-026_REVIEW.md). OQ-010 stays open for MFA, lost-factor recovery and Admin address verification (TASK-027/033).

### TASK-027 — Required Admin MFA

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.7.0`).
- **WBS / estimate:** 1.9 / 12 h, focused tests and notes included.
- **Dependencies:** TASK-026.
- **Related requirements:** FR-051, NFR-013; applicable tests in RTM.
- **Acceptance criteria:** Admin enrollment/challenge/recovery and session invalidation work; no Admin operations before MFA; lost-factor process does not grant financial access.
- **Decision gates:** OQ-010.
- **Accepted evidence:** On 2026-12-08 the owner accepted source revisions `9ddf859`, `640d427` and `262ac4f` under [DEC-034](../DECISION_LOG.md#dec-034-admin-mfa-with-webauthn) and approved integration into `main`. Hosted CI and the ARM64 container run passed at `6fe7d06` (runs 48090042879, 48090042844; aarch64, 271 passed). See the [TASK-027 review](../testing/TASK-027_REVIEW.md). OQ-010 stays open only for Admin address verification (TASK-033).

### TASK-002 — Exact wealth, savings and date rules

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.8.0`).
- **WBS / estimate:** 1.2 / 6 h, focused tests and notes included.
- **Dependencies:** TASK-001.
- **Related requirements:** FR-002, FR-012, FR-019, NFR-006, NFR-012; applicable tests in RTM.
- **Acceptance criteria:** Pure exact rules cover observation valuation, net contributions, unknown attribution, per-user dates and indicative goal contributions. Reject excess precision/nonfinite/overflow; no expense/trade/reservation engine.
- **Decision gates:** OQ-002.
- **Accepted evidence:** owner accepted on 2026-12-09; Red review accepted in round 2; full suite 352 passed; [review record](../testing/TASK-002_REVIEW.md).

### TASK-039 — Tabler foundation, shells, sign-in and Admin pages

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.9.0`).
- **WBS / estimate:** 1.10.1 / 6 h, focused tests and notes included; added to the baseline by [DEC-039](../DECISION_LOG.md#dec-039-design-port-tasks-in-the-baseline).
- **Dependencies:** TASK-037, TASK-027, TASK-036.
- **Related requirements:** NFR-004, FR-034; [DEC-038](../DECISION_LOG.md#dec-038-selected-ui-design-direction).
- **Acceptance criteria:** Tabler 1.8.2 is vendored with its license under the Django `static/` tree and the DEC-038 tokens live in a local stylesheet. Dark is the default theme and a stored choice overrides it. The User shell has a bottom navigation bar below 992 px and a sidebar from 992 px. The Admin shell under `/yonetim/` is separate and shows no financial items. Sign-in with **Beni hatırla**, password reset, WebAuthn, error and CSRF pages and the Admin pages are restyled. URLs, forms, behaviour and the synthetic-data banner stay the same. Tests show no external asset URLs, shell separation and locally served static files; the full suite passes.
- **Decision gates:** DEC-038; vendoring requires this task's implementation authorization.
- **Accepted evidence:** owner accepted on 2026-12-10; Red review accepted in round 2; full suite 363 passed; [review record](../testing/TASK-039_REVIEW.md).

### TASK-040 — Overview, Accounts and account form port

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.10.0`).
- **WBS / estimate:** 1.10.2 / 6 h, focused tests and notes included; added to the baseline by [DEC-039](../DECISION_LOG.md#dec-039-design-port-tasks-in-the-baseline).
- **Dependencies:** TASK-039, TASK-004A1.
- **Related requirements:** NFR-004, FR-012, FR-014; [DEC-038](../DECISION_LOG.md#dec-038-selected-ui-design-direction).
- **Acceptance criteria:** Genel Bakış shows a donut by account from current saved balances. The server passes chart data with `json_script` and vendored Chart.js 4.6.3 draws it; the values are presentation-only under BR-011. The centre shows the known total in the reporting currency. A value that cannot be stated in the reporting currency yet is never a slice: it appears as the dashed unknown arc and an unknown table row. The chart has an `aria-label` summary and a table alternative. Hesaplar uses list rows and the account form is restyled with unchanged validation and exact input. Grouping by type, history, goals and stale prices stay with TASK-008A, TASK-010, TASK-011 and TASK-029.
- **Decision gates:** DEC-038; the rounding of displayed shares is escalated if shares are shown.
- **Accepted evidence:** owner accepted on 2026-12-10; Red review accepted in round 2; full suite 377 passed; [review record](../testing/TASK-040_REVIEW.md).

### TASK-003 — PostgreSQL observations and ownership

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.11.0`). See the [TASK-003 review](../testing/TASK-003_REVIEW.md) and [DEC-042](../DECISION_LOG.md#dec-042-postgresql-driver-update-replay-rule-and-test-setup).
- **WBS / estimate:** 1.3 / 20 h, focused tests and notes included.
- **Dependencies:** TASK-002, TASK-022B, TASK-026.
- **Related requirements:** FR-002, FR-032, FR-036, NFR-002, NFR-005, NFR-008, NFR-012; applicable tests in RTM.
- **Acceptance criteria:** Versioned PostgreSQL schema/repositories enforce owner relationships, atomic update batches, durable replay/version checks and exact persistence. Test actual PostgreSQL constraints/concurrency; disposable prototype data needs no migration.
- **Decision gates:** OQ-002, OQ-007.
- **Accepted evidence:** owner accepted on 2026-12-10; Red review accepted in round 3; full suite 393 passed with PostgreSQL 17; [review record](../testing/TASK-003_REVIEW.md).

### TASK-004A2 — Complete balance and holding observations

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.12.0`). See the [TASK-004A2 review](../testing/TASK-004A2_REVIEW.md) and [DEC-044](../DECISION_LOG.md#dec-044-holdings-scope-and-gold-karats).
- **WBS / estimate:** 2.1.1.2 / 8 h (2 h before [DEC-044](../DECISION_LOG.md#dec-044-holdings-scope-and-gold-karats)), focused tests and notes included.
- **Dependencies:** TASK-004A1, TASK-003.
- **Related requirements:** FR-003, FR-004, FR-032, FR-037, FR-049, NFR-005; applicable tests in RTM.
- **Acceptance criteria:** Extend the existing form/model path to full account holdings and dated observations; exact validation, atomicity, conflict detection and replay service tests use the shared PostgreSQL foundation. Preserve the prototype workflow.
- **Decision gates:** OQ-002, OQ-007.
- **Accepted evidence:** owner accepted on 2026-12-17; Red review accepted in round 2; full suite 413 passed with PostgreSQL 17; hosted CI and ARM64 passed at `7a74992`; [review record](../testing/TASK-004A2_REVIEW.md).

### TASK-004B — Account lifecycle and observation revision

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.13.0`). See the [TASK-004B review](../testing/TASK-004B_REVIEW.md) and [DEC-045](../DECISION_LOG.md#dec-045-account-archive-lifecycle-replay-and-holding-add-mode).
- **Accepted evidence:** owner accepted on 2026-12-20; independent Neon High review "Ready" in round 3; full suite 446 passed with PostgreSQL 17; hosted CI and ARM64 passed at `5a3adee`; [review record](../testing/TASK-004B_REVIEW.md).
- **WBS / estimate:** 2.1.2 / 4 h, focused tests and notes included.
- **Dependencies:** TASK-004A2.
- **Related requirements:** FR-003, FR-004, FR-049; applicable tests in RTM.
- **Acceptance criteria:** Rename/archive and owned asset definitions preserve history; revision reasons and superseded observations remain available; referenced unit changes cannot reinterpret history.
- **Decision gates:** OQ-002.

### TASK-028 — Classified savings updates

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.14.0`). See the [TASK-028 review](../testing/TASK-028_REVIEW.md) and [DEC-047](../DECISION_LOG.md#dec-047-movement-annotations-money-flow-correction-and-owner-timezone).
- **WBS / estimate:** 2.5 / 6 h, focused tests and notes included.
- **Dependencies:** TASK-004A2, TASK-002.
- **Related requirements:** FR-038, FR-039, NFR-005, NFR-008; applicable tests in RTM.
- **Acceptance criteria:** Optional dated contributions/withdrawals/internal movement annotations save with observations once. Starting wealth is excluded; no double addition. Incomplete intervals or changed coverage give unknown attribution; matching replay is idempotent and conflicting key reuse fails. Under [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup) this is the back-end model and service only: the amount is in the account's unit and no screen enters movements; TASK-041 and TASK-042 create them.
- **Decision gates:** OQ-007, settled for movements by [DEC-047](../DECISION_LOG.md#dec-047-movement-annotations-money-flow-correction-and-owner-timezone) and amended by [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup).

### TASK-044 — Single-unit accounts and first-run setup

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.15.0`). See the [TASK-044 review](../testing/TASK-044_REVIEW.md).
- **WBS / estimate:** 2.7 / 8 h, focused tests and notes included; added to the baseline by [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup).
- **Dependencies:** TASK-028, TASK-004B.
- **Related requirements:** FR-003, FR-004, FR-037, NFR-004, NFR-012; [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup).
- **Acceptance criteria:** An account is opened with one immutable unit, TRY, USD, EUR or gram gold, and its starting amount in that unit. A reporting-currency account records cash; any other account records only its single asset, enforced by the service and by the database on PostgreSQL. The balance-update form is removed (owner change at review, DEC-048): the page keeps only rename, archive and history until TASK-041, and a balance is entered only when an account is opened, with a required starting amount. On first sign-in a skippable step offers the reporting currency (USD by default, locked after the first financial record) and starting accounts, and is shown once. Labels no longer repeat the currency in every field. Accounts outside the reporting currency show their own amount and stay unknown in the total until TASK-008A.
- **Decision gates:** None.

### TASK-041 — Account page and money flow

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.16.0`). See the [TASK-041 review](../testing/TASK-041_REVIEW.md).
- **WBS / estimate:** 2.6.1 / 8 h, focused tests and notes included; added to the baseline by [DEC-040](../DECISION_LOG.md#dec-040-account-money-flow-and-recurring-flows).
- **Dependencies:** TASK-040, TASK-004B, TASK-028, TASK-044.
- **Related requirements:** FR-052, BR-025, NFR-004, NFR-005, NFR-008; TC-075.
- **Acceptance criteria:** Hesaplar rows open an owned account page showing its balance and only its own flow, newest first. **Para ekle** and **Para çek** save the new balance and its movement once, atomically, dated today in the owner's timezone, in the account's own unit ([DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup)). Rename, archive and history move to the account page, and the balance-update page is removed. A mistaken entry is undone with **Geri al**. Excess withdrawals, unknown balances, stale versions and changed-payload replays fail without writing. Another owner's account is not found.
- **Decision gates:** OQ-007. Correction by **Geri al** is settled by [DEC-047](../DECISION_LOG.md#dec-047-movement-annotations-money-flow-correction-and-owner-timezone); re-estimate at preparation if the moved scope exceeds 8 h.

### TASK-042 — Automatic recurring flows

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.17.0`). See the [TASK-042 review](../testing/TASK-042_REVIEW.md).
- **WBS / estimate:** 2.6.2 / 8 h, focused tests and notes included; added to the baseline by [DEC-040](../DECISION_LOG.md#dec-040-account-money-flow-and-recurring-flows) and changed by [DEC-041](../DECISION_LOG.md#dec-041-automatic-recurring-flows-and-notifications).
- **Dependencies:** TASK-041.
- **Related requirements:** FR-053, BR-026, NFR-004, NFR-005, NFR-008; TC-076.
- **Acceptance criteria:** On an account page the owner defines, edits and stops weekly or monthly inflows and outflows. Each due occurrence is posted once through TASK-041, without asking, before a balance is shown or used. Entries are labelled automatic and can be undone. A rejected posting is shown as failed. No background job or email.
- **Decision gates:** OQ-007.

### TASK-043 — In-app notifications

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.18.0`). See the [TASK-043 review](../testing/TASK-043_REVIEW.md).
- **WBS / estimate:** 2.6.3 / 6 h, focused tests and notes included; added to the baseline by [DEC-041](../DECISION_LOG.md#dec-041-automatic-recurring-flows-and-notifications).
- **Dependencies:** TASK-042.
- **Related requirements:** FR-054, NFR-004, NFR-008; TC-077.
- **Acceptance criteria:** The User shell shows an unread count and the owner's own notification list. Each posted or failed recurring occurrence creates one notification. The owner can mark them read. No email or push, and no Admin access. Stock and currency notifications are separate later work.
- **Decision gates:** None.

### TASK-008A — Manual prices and current wealth

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.19.0`). See the [TASK-008A review](../testing/TASK-008A_REVIEW.md).
- **WBS / estimate:** 3.1.1 / 6 h, focused tests and notes included.
- **Dependencies:** TASK-004B, TASK-002.
- **Related requirements:** FR-005, FR-011, FR-012, FR-050, NFR-012; applicable tests in RTM.
- **Acceptance criteria:** Dated prices, cash/holding totals and warnings work in the shared dashboard; missing values are incomplete, not zero; no independently added investment-account total.
- **Decision gates:** OQ-003.

### TASK-007A — Essential PostgreSQL backup and restore

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.20.0`). See the [TASK-007A review](../testing/TASK-007A_REVIEW.md).
- **WBS / estimate:** 2.4.1 / 10 h, focused tests and notes included.
- **Dependencies:** TASK-003, TASK-008A.
- **Related requirements:** FR-029, FR-030, NFR-011; applicable tests in RTM.
- **Acceptance criteria:** Synthetic round-trip preserves ownership, observations and exact figures; invalid candidate leaves live data intact; verify safety backup, stopped writers, rollback, session invalidation and paused jobs. No personal data admitted yet.
- **Decision gates:** OQ-006.

### TASK-008B — Valuation revisions and distribution

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.21.0`). See the [TASK-008B review](../testing/TASK-008B_REVIEW.md).
- **WBS / estimate:** 3.1.2 / 2 h, focused tests and notes included.
- **Dependencies:** TASK-008A, TASK-028.
- **Related requirements:** FR-005, FR-011, FR-012, FR-014, FR-049; applicable tests in RTM.
- **Acceptance criteria:** Complete owned price revisions and composition views; per-holding rounded values sum exactly and warnings persist; reuse shared revision/persistence behavior.
- **Decision gates:** None.

### TASK-010 — Historical wealth snapshots

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.22.0`). See the [TASK-010 review](../testing/TASK-010_REVIEW.md).
- **WBS / estimate:** 3.3 / 14 h (6 h before DEC-052), focused tests and notes included.
- **Dependencies:** TASK-008B, TASK-028.
- **Related requirements:** FR-005, FR-011, FR-015, FR-039, FR-044, FR-050, FR-055; applicable tests in RTM.
- **Acceptance criteria:** Current prices for the held assets are fetched and saved as dated prices with their source; a failed fetch changes nothing. Freeze coherent snapshot values and provenance, not a transaction-ledger reconstruction; missing past data stays missing; comparable interval residual only with valid completeness assertion and source revisions.
- **Decision gates:** None. History dates, movement conversion and fetched prices are settled by [DEC-051](../DECISION_LOG.md#dec-051-recovery-distribution-and-history-preparation-choices) and [DEC-052](../DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp).

### TASK-011 — Goal lifecycle

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.23.0`). See the [TASK-011 review](../testing/TASK-011_REVIEW.md).
- **WBS / estimate:** 4.1 / 4 h, focused tests and notes included.
- **Dependencies:** TASK-008A.
- **Related requirements:** FR-016; applicable tests in RTM.
- **Acceptance criteria:** Owned multiple goals with valid targets/deadlines and explicit closure; no cash reservation behavior.
- **Decision gates:** None.

### TASK-029 — Account-linked goal progress

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.24.0`). See the [TASK-029 review](../testing/TASK-029_REVIEW.md).
- **WBS / estimate:** 4.4 / 4 h, focused tests and notes included.
- **Dependencies:** TASK-011, TASK-003.
- **Related requirements:** FR-018, FR-048, NFR-008; applicable tests in RTM.
- **Acceptance criteria:** Owned account links have one active goal per account; concurrent assignments cannot duplicate funding; value/withdrawal changes affect progress without locking money.
- **Decision gates:** None.

### TASK-013 — Indicative saving projections

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.25.0`). See the [TASK-013 review](../testing/TASK-013_REVIEW.md).
- **WBS / estimate:** 4.3 / 4 h, focused tests and notes included.
- **Dependencies:** TASK-029, TASK-002.
- **Related requirements:** FR-019; applicable tests in RTM.
- **Acceptance criteria:** Use linked values, remaining target and local deadline; show funded/overdue/incomplete states and upward-rounded amount; do not infer actual income or investment returns.
- **Decision gates:** None.

### TASK-045 — Main screen as the hub

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.26.0`). See the [TASK-045 review](../testing/TASK-045_REVIEW.md).
- **WBS / estimate:** 1.10.3 / 8 h, focused tests and notes included; added to the baseline by [DEC-054](../DECISION_LOG.md#dec-054-main-screen-as-the-hub).
- **Dependencies:** TASK-040, TASK-010, TASK-013.
- **Related requirements:** FR-014, FR-015, NFR-004; [DEC-054](../DECISION_LOG.md#dec-054-main-screen-as-the-hub).
- **Acceptance criteria:** The main screen shows the history line, both distributions and the goals together without scrolling at 1600×900 and leads to every section; inner User pages use the top bar and a section band; phones keep the bottom bar; every existing warning and unknown-value state stays; Admin pages keep their layout; amounts, calculation and stored data do not change; everything works without JavaScript, at 320 px and in both themes.
- **Decision gates:** None. Design approved in DEC-054.

### TASK-030 — Optional profile and review dates

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.27.0`). See the [TASK-030 review](../testing/TASK-030_REVIEW.md).
- **WBS / estimate:** 4.5 / 8 h, focused tests and notes included.
- **Dependencies:** TASK-025B, TASK-003.
- **Related requirements:** FR-040, FR-050; applicable tests in RTM.
- **Acceptance criteria:** Users manually maintain optional income/expense estimates and explicitly confirm unchanged information; estimated surplus stays separate; no profile requirement for reports.
- **Decision gates:** None. The review threshold is settled by [DEC-055](../DECISION_LOG.md#dec-055-profile-review-owned-export-monthly-report-and-the-sixth-section).

### TASK-007B — Owned export and expanded recovery

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.28.0`). See the [TASK-007B review](../testing/TASK-007B_REVIEW.md).
- **WBS / estimate:** 2.4.2 / 6 h, focused tests and notes included.
- **Dependencies:** TASK-007A, TASK-010, TASK-029, TASK-030.
- **Related requirements:** FR-029, FR-030, FR-031, NFR-011; applicable tests in RTM.
- **Acceptance criteria:** Export only own data with exact values and safe text; repeat recovery with goals, profile, snapshots, identity/session state and job-state safeguards; whole backup remains operator-only.
- **Decision gates:** None.

### TASK-031 — Saved private monthly reports

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted and Integrated (`v0.29.0`). See the [TASK-031 review](../testing/TASK-031_REVIEW.md).
- **WBS / estimate:** 6.4 / 14 h, focused tests and notes included.
- **Dependencies:** TASK-010, TASK-013, TASK-030, TASK-007B.
- **Related requirements:** FR-043, FR-044, FR-050; applicable tests in RTM.
- **Acceptance criteria:** Previous local calendar-month report contains available month-end values, reported movements and goal state; preserve missing data and source versions. Atomic immutable revisions, owner-only viewing and no automatic AI.
- **Decision gates:** None.

### TASK-046 — Choice of groups and period in the export

- **Type / priority / status:** Executable leaf / Must / Not Started. Added by the owner's decision of 2026-12-23 in [DEC-055](../DECISION_LOG.md#dec-055-profile-review-owned-export-monthly-report-and-the-sixth-section).
- **WBS / estimate:** 2.4.3 / 4 h proposed, focused tests and notes included. Outside the 328-hour baseline until the owner confirms it.
- **Dependencies:** TASK-007B, TASK-031.
- **Related requirements:** FR-031, UC-016; applicable tests in RTM.
- **Acceptance criteria:** Before the download the User can choose record groups and a period; the complete download of TASK-007B stays possible; the choice keeps owner isolation, exact values, formula neutralization and one consistent read.
- **Decision gates:** At preparation the owner decides which groups there are and which date of a record the period uses.

### TASK-032 — Monthly reporting scheduler

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted (`v0.30.0`); integration evidence follows the merge. See the [TASK-032 review](../testing/TASK-032_REVIEW.md).
- **WBS / estimate:** 6.5 / 12 h, focused tests and notes included.
- **Dependencies:** TASK-031.
- **Related requirements:** FR-041, FR-043; applicable tests in RTM.
- **Acceptance criteria:** Single scheduled management command claims unique occurrences, survives repeated/concurrent invocation and generates reports without fresh user input or SMTP success; test timezone/month/DST/downtime behavior.
- **Decision gates:** None. OQ-005 is settled by [DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification).

### TASK-033 — Generic reminder email

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted (`v0.31.0`); integration evidence follows the merge. See the [TASK-033 review](../testing/TASK-033_REVIEW.md).
- **WBS / estimate:** 6.6 / 10 h, focused tests and notes included.
- **Dependencies:** TASK-032, TASK-025B.
- **Related requirements:** FR-042, NFR-003, NFR-010; applicable tests in RTM.
- **Acceptance criteria:** Send approved generic reminders to verified email using fakes; inspect subjects/bodies/links/logs for financial details or bearer report access; failures do not block reports and ambiguity is visible.
- **Decision gates:** OQ-009 before live sending only; OQ-005 is settled by [DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification).

### TASK-019 — System, privacy and owner verification

- **Type / priority / status:** Executable leaf / Must / Completed — Accepted (`v0.32.0`) with listed conditions; integration evidence follows the merge. See the [TASK-019 review](../testing/TASK-019_REVIEW.md).
- **WBS / estimate:** 7.1 / 24 h, focused tests and notes included.
- **Dependencies:** TASK-007B, TASK-013, TASK-030, TASK-033, TASK-043, TASK-023, TASK-027.
- **Related requirements:** FR-036, NFR-004, NFR-007, NFR-013; applicable tests in RTM.
- **Acceptance criteria:** Run all MVP acceptance scenarios with synthetic multi-user fixtures, direct-ID/job/export/cache attacks, exact wealth/unknown attribution, usability and recovery. Record actual evidence and close mandatory defects.
- **Decision gates:** None.

### TASK-020 — Compose deployment and recovery rehearsal

- **Type / priority / status:** Executable leaf / Must / Not Started.
- **WBS / estimate:** 7.2 / 24 h, focused tests and notes included.
- **Dependencies:** TASK-019, TASK-024.
- **Related requirements:** FR-001, FR-029, FR-030, FR-032, FR-045, FR-047, NFR-001, NFR-002, NFR-009, NFR-011; applicable tests in RTM.
- **Acceptance criteria:** After separate infrastructure/deployment authorization, validate ARM64 Compose app/database/runner/tunnel lifecycle on intended Pi/CasaOS host, private listeners/volumes, HTTPS/session settings, backup restoration, rollback and sanitized health. Implement and verify client-address resolution for authentication throttles behind the tunnel, trusting forwarded addresses only from the tunnel, per [DEC-031](../DECISION_LOG.md#dec-031-interim-release-identity-choices). Measure TC-042 on the Pi against the approved NFR-007 thresholds and choose the OQ-009 email provider first ([DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification)). Start `run_scheduled_jobs` from the host timer without overlapping runs and watch its exit code, which is the only sign of a report that keeps failing. Include in the Pi measurement the first visit after a long absence and a visit that starts a price round. Restart the application and the database process, and show the real backup status on the Admin health page ([TASK-019 review](../testing/TASK-019_REVIEW.md#open-conditions)). No sensitive data before the release gate.
- **Decision gates:** OQ-003, OQ-006, OQ-008, OQ-009, OQ-010.

### TASK-021 — Release documentation and acceptance

- **Type / priority / status:** Executable leaf / Must / Not Started.
- **WBS / estimate:** 7.3 / 12 h, focused tests and notes included.
- **Dependencies:** TASK-020.
- **Related requirements:** FR-047, NFR-009; applicable tests in RTM.
- **Acceptance criteria:** Observed setup, account/profile/report workflows, operations, recovery, limitations and owner acceptance are recorded; no automatic commit/push/merge/deploy. Real users/sensitive data require all release gates and separate authorization.
- **Decision gates:** None.

## Approved additions pending scheduling

### TASK-034 — Turkish and English Django interface

- **Status:** Approved product direction, not started. Priority, estimate and milestone await owner scheduling under [DEC-027](../DECISION_LOG.md). This task adds no hours to the DEC-025 baseline.
- **Dependencies:** Accepted Django shell, sign-in and accounts (TASK-022A, TASK-025A and TASK-004A1).
- **Related requirement:** NFR-004 language criterion; TC-074 in the [test plan](../testing/TEST_PLAN.md#tc-074--bilingual-django-interface) and [RTM](../requirements/RTM.md#non-functional-coverage).
- **Acceptance criteria:** First visit renders in Turkish. Users can choose English or return to Turkish before and after sign-in. The browser remembers the choice. In-scope pages, forms, validation and error messages follow the selected language, and the HTML language matches. Identical financial inputs produce equivalent persisted values and results in both languages.
- **Scope:** Current Django sign-in, navigation, account pages and forms, and error pages. Implementation requires separate owner authorization.

### TASK-035 — ARM64 container test job

- **Type / priority / status:** Executable leaf / Should / Completed — Accepted and Integrated (`v0.6.0`).
- **Estimate:** 3 h, outside the DEC-025 baseline; it adds no hours to it.
- **Dependencies:** TASK-023, TASK-024.
- **Related requirements:** FR-046; TC-070.
- **Acceptance criteria:** A test-only image pinned by digest runs the locked install, `pip check`, pytest and the Django checks with synthetic data and no network. A second hosted workflow runs it on a native ARM64 runner with read-only permissions, SHA-pinned actions and no secrets, registry push or deployment. A missing ARM64 wheel fails the build instead of compiling. Not the release image (TASK-020, DEC-030).
- **Decision gates:** None.
- **Accepted evidence:** On 2026-12-08 the owner accepted source revisions `e345828`, `c1ccfba`, `5fd38c4` and `422c237` under [DEC-035](../DECISION_LOG.md#dec-035-arm64-container-test-job) and approved integration into `main`. Hosted ARM64 runs 48084381041 and 48086173891 passed on `aarch64` (4K pages). See the [TASK-035 review](../testing/TASK-035_REVIEW.md). Pi 5 runtime compatibility stays with TASK-024/TASK-020.

### TASK-036 — Remember-me sign-in and session lifetime

- **Status:** Completed — Accepted and Integrated (`v0.7.1`). Issue #40; adds no hours to the DEC-025 baseline (3 h estimate).
- **Dependencies:** TASK-025B, TASK-027.
- **Related requirements:** FR-034, NFR-013.
- **Acceptance criteria:** Under [DEC-036](../DECISION_LOG.md#dec-036-mvp-content-decisions), a checked **Beni hatırla** keeps the User signed in until sign-out with a 30-day inactivity limit renewed on each visit; unchecked sessions and every Admin session end when the browser closes. Password change, suspension and `reset_admin_mfa` still end sessions. Tests cover each case.
- **Accepted evidence:** owner accepted on 2026-12-09; Red review accepted in round 2; full suite 273 passed; [review record](../testing/TASK-036_REVIEW.md).

### TASK-037 — UI mockups and Tabler-based design selection

- **Status:** Completed — Accepted and Integrated (`v0.7.3`). Issue #41; adds no hours to the DEC-025 baseline; design and decision only, no source change. Owner selected direction A with the black dark palette, recorded as [DEC-038](../DECISION_LOG.md#dec-038-selected-ui-design-direction).
- **Dependencies:** [MVP content](../mvp/MVP.md).
- **Related requirements:** NFR-004; FR-012, FR-014, FR-015.
- **Acceptance criteria:** Two or three Tabler-based static mockup directions built with the ui-ux-pro-max skill ([DEC-037](../DECISION_LOG.md#dec-037-uiux-design-skill)) against the MVP content. The owner selects one in the issue, and the choice is recorded as a DEC covering the Tabler version, an MIT or Apache-2.0 chart library, tokens and components. Server-rendered, no CDN and no Node build unless approved. Implementation follows in later tasks.
- **Accepted evidence:** owner accepted on 2026-12-09; Red review accepted in round 3; full suite 282 passed; [review record](../testing/TASK-037_REVIEW.md).

### TASK-038 — Test hardening for untested branches

- **Status:** Completed — Accepted and Integrated (`v0.7.2`). Issue #42; adds no hours to the DEC-025 baseline; test-only, no source change.
- **Dependencies:** TASK-025B, TASK-027, TASK-004A1.
- **Related requirements:** FR-034, FR-037, NFR-004.
- **Acceptance criteria:** Tests cover six previously untested branches: invitation refused for an existing member; the CSRF failure page is private and not cached; the concurrent-commit replay and conflict paths of account creation; naive-clock rejection and non-lock `OperationalError` re-raise; `format_minor` input rejection; `reset_admin_mfa` refusing a non-Admin or unknown address. Each new assertion is shown to fail against a deliberately broken source line. Full suite passes.
- **Accepted evidence:** owner accepted on 2026-12-09; Red review accepted in round 2; full suite 282 passed; [review record](../testing/TASK-038_REVIEW.md).

## Documentation and governance work outside the baseline

Owner-requested documentation and governance batches, such as "Phase 3" and "Phase 5 Batch N", are owner request labels, not backlog tasks or WBS packages. They carry zero hours in the DEC-025 baseline and consume the same weekly capacity. Their scope, authorization and acceptance are recorded in the [Decision Log](../DECISION_LOG.md#governance-approval-evidence) and their integration commits. A batch that changes product scope, hours or milestones requires a separate planning decision.

## Non-additive completion rollups

A rollup depends on completion of its named children. Its completion dependency is not inherited by an early child; only each leaf's explicit dependency list controls execution. TASK-004, TASK-004A, TASK-008, TASK-022 and TASK-025 are Completed because all their children are accepted and integrated. TASK-007 is In Progress because TASK-007A is integrated and TASK-007B is Not Started. TASK-004A was formerly an executable leaf and is now a six-hour rollup; its original role is explicitly split, not counted again.

| ID | Title | Children | Rollup budget, not extra |
|---|---|---|---|
| TASK-004 | Account and asset workflows | TASK-004A, TASK-004B | 10 h |
| TASK-004A | Basic accounts and observations | TASK-004A1, TASK-004A2 | 6 h |
| TASK-007 | Backup, restore and CSV | TASK-007A, TASK-007B | 16 h |
| TASK-008 | Manual prices and valuation | TASK-008A, TASK-008B | 8 h |
| TASK-022 | Django foundation | TASK-022A, TASK-022B | 16 h |
| TASK-025 | Authentication | TASK-025A, TASK-025B | 20 h |

## Historical deferred or superseded tasks

Original task descriptions/estimates remain in baseline `5052b5b`. No original ID is reassigned to a different feature. No remaining budget or completion claim is attached here.

| ID | Original purpose | Disposition / new coverage |
|---|---|---|
| TASK-005 | Financial ledger workflows | Deferred ledger/reservation/Telegram work. Observation replay uses TASK-003/004A2/028; goal links use TASK-029; reports/email use TASK-031/032/033; composition uses TASK-008B. |
| TASK-005A | Atomic opening transactions and replay protection | Deferred ledger/reservation/Telegram work. Observation replay uses TASK-003/004A2/028; goal links use TASK-029; reports/email use TASK-031/032/033; composition uses TASK-008B. |
| TASK-005B | Income, expense and trading ledger | Deferred ledger/reservation/Telegram work. Observation replay uses TASK-003/004A2/028; goal links use TASK-029; reports/email use TASK-031/032/033; composition uses TASK-008B. |
| TASK-006 | Ledger corrections and transfers | Deferred ledger/reservation/Telegram work. Observation replay uses TASK-003/004A2/028; goal links use TASK-029; reports/email use TASK-031/032/033; composition uses TASK-008B. |
| TASK-009 | Monthly cash-flow dashboard and distribution | Actual cash-flow dashboard deferred; current wealth composition follows TASK-008B and historical snapshots TASK-010. |
| TASK-012 | Atomic cash reservations | Deferred ledger/reservation/Telegram work. Observation replay uses TASK-003/004A2/028; goal links use TASK-029; reports/email use TASK-031/032/033; composition uses TASK-008B. |
| TASK-016 | Telegram recipient and preferences | Deferred ledger/reservation/Telegram work. Observation replay uses TASK-003/004A2/028; goal links use TASK-029; reports/email use TASK-031/032/033; composition uses TASK-008B. |
| TASK-017 | Scheduled Telegram summaries | Deferred ledger/reservation/Telegram work. Observation replay uses TASK-003/004A2/028; goal links use TASK-029; reports/email use TASK-031/032/033; composition uses TASK-008B. |
| TASK-018 | Telegram goal notifications | Deferred ledger/reservation/Telegram work. Observation replay uses TASK-003/004A2/028; goal links use TASK-029; reports/email use TASK-031/032/033; composition uses TASK-008B. |

## Later Gemini release — outside 328 hours

### TASK-014 — Later Gemini adapter and consent

- **Type / priority / release / status:** Executable leaf / Must if later Gemini release is selected / Later Gemini / Not Started.
- **Estimate / WBS:** 12 h / 5.1.
- **Dependencies:** TASK-021.
- **Requirements:** FR-024.
- **Acceptance criteria:** Immutable minimized exact preview, single-use consent, bounded fake-tested adapter, redacted failures and no financial tools; provider configuration separate.
- **Decision gates:** OQ-011; separate task authorization.

### TASK-015 — Later savings and goal explanations

- **Type / priority / release / status:** Executable leaf / Must if later Gemini release is selected / Later Gemini / Not Started.
- **Estimate / WBS:** 12 h / 5.2.
- **Dependencies:** TASK-014.
- **Requirements:** FR-020, FR-021, FR-022, FR-023.
- **Acceptance criteria:** Explain approved wealth/savings/projections with warnings; no fabricated authoritative data or personalized security buy/sell advice; provider failure preserves core.
- **Decision gates:** OQ-011; separate task authorization.

## Future candidates

| ID | Candidate | Priority / estimate / status | Selection criteria |
|---|---|---|---|
| FUT-001 | Automatic prices and provider costs | Could / Not estimated / Deferred | Owner selects scope and approves requirements, dependencies and tests before work. FUT-006 does not defer the clean usable prototype layout. |
| FUT-002 | Advanced multi-currency/FX analysis | Could / Not estimated / Deferred | Owner selects scope and approves requirements, dependencies and tests before work. FUT-006 does not defer the clean usable prototype layout. |
| FUT-003 | Inflation adjustment and advanced portfolio analytics | Could / Not estimated / Deferred | Owner selects scope and approves requirements, dependencies and tests before work. FUT-006 does not defer the clean usable prototype layout. |
| FUT-004 | AI categorization (recurring flows moved to TASK-042 by DEC-040) | Could / Not estimated / Deferred | Owner selects scope and approves requirements, dependencies and tests before work. FUT-006 does not defer the clean usable prototype layout. |
| FUT-005 | Forecasting and scenarios | Could / Not estimated / Deferred | Owner selects scope and approves requirements, dependencies and tests before work. FUT-006 does not defer the clean usable prototype layout. |
| FUT-006 | Advanced responsive layouts | Could / Not estimated / Deferred | Owner selects scope and approves requirements, dependencies and tests before work. FUT-006 does not defer the clean usable prototype layout. |

Telegram remains deferred under TASK-016/017/018; detailed ledgers, expense categorization, advanced trades and cash reservations remain deferred under their original IDs. None is a hidden MVP dependency. Use the [schedule](PROJECT_SCHEDULE.md) for serial order/milestones and [RTM](../requirements/RTM.md) for requirement coverage.

## Closure boundary

The M-009 closure recorded acceptance within the synthetic prototype scope. TASK-022B was accepted and integrated separately at `a338168`. The closure did not change parent rollups, select or start another task, or authorize Git or deployment operations. Later financial, identity, PostgreSQL, recovery and release decisions remain at their recorded gates.
