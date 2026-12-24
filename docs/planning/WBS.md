# Finance Tracker — Work Breakdown Structure

Status: Approved 328-hour remaining planning baseline (DEC-025 with the DEC-039 design port, DEC-040 account money flow, DEC-041 notifications, the DEC-044 TASK-004A2 re-estimate, the DEC-048 single-unit accounts, the DEC-052 TASK-010 re-estimate and the DEC-054 main screen). TASK-001 retains historical acceptance. The M-009 closure recorded acceptance and integration of its three prototype leaves. TASK-022B was accepted and integrated separately at `a338168`. Other status and evidence fields retain their baseline snapshots. WBS leaf budgets include focused tests and notes. Parent/rollup rows are non-additive; completed/deferred/later work is excluded from the MVP total.

## Package accounting

| Package | Executable leaves | Hours |
|---|---|---|
| Django foundation, CI and Pi compatibility | TASK-022A, TASK-022B, TASK-023, TASK-024 | 28 |
| Authentication, invitations, roles and Admin MFA | TASK-025A, TASK-025B, TASK-026, TASK-027 | 48 |
| PostgreSQL observations and ownership | TASK-003 | 20 |
| Design port | TASK-039, TASK-040 | 12 |
| Rules, account updates, movements, valuation and history | TASK-002, TASK-004A1, TASK-004A2, TASK-004B, TASK-028, TASK-008A, TASK-008B, TASK-010 | 50 |
| Account money flow and notifications | TASK-041, TASK-042, TASK-043 | 22 |
| Single-unit accounts and first-run setup (DEC-048) | TASK-044 | 8 |
| Main screen as the hub (DEC-054) | TASK-045 | 8 |
| Goals | TASK-011, TASK-029, TASK-013 | 12 |
| Optional profile | TASK-030 | 8 |
| Reports, scheduling and generic reminder email | TASK-031, TASK-032, TASK-033 | 36 |
| Recovery and exports | TASK-007A, TASK-007B | 16 |
| System verification | TASK-019 | 24 |
| Deployment rehearsal and release documentation | TASK-020, TASK-021 | 36 |

Total: **328 h**, including M-009's **8+4+4=16 h** from existing packages, the 12 h design port added by DEC-039 and the 22 h account money flow and notifications under DEC-040 and DEC-041, the 6 h TASK-004A2 re-estimate under DEC-044, the 8 h single-unit accounts task under DEC-048, the 8 h TASK-010 re-estimate under DEC-052 and the 8 h main screen task under DEC-054. The original allocation after M-009 is 248 h, including TASK-022B's subsequently accepted 8 h; this is not current remaining effort; no separate prototype budget is added. TASK-001's historical 4 h estimate and later Gemini's 24 h are not counted. The earlier seven-phase 152-hour baseline is superseded under DEC-025 and remains historical, not a concurrent budget.

## Executable deliverables

### 1.4.1 — Prototype Django shell and dashboard

- **Backlog / effort:** TASK-022A; 8 h.
- **Deliverable / Definition of Done:** Local Django package, final user-model foundation, Dashboard/Accounts navigation, clean template layout, readable account cards and synthetic-data banner work on loopback. No SPA/frontend framework or deployment. Include startup and navigation checks.
- **Dependencies:** TASK-001; decision gates None.
- **Status / evidence:** Completed — Accepted and Integrated; see the [M-009 closure record](../testing/M-009_CLOSURE.md).

### 1.7.1 — Prototype standard Django authentication

- **Backlog / effort:** TASK-025A; 4 h.
- **Deliverable / Definition of Done:** Locally provisioned synthetic identity can log in/out using Django hashing, sessions and CSRF; protected pages reject anonymous access. No public signup, invitation emails or claim of production security.
- **Dependencies:** TASK-022A; decision gates None.
- **Status / evidence:** Completed — Accepted and Integrated; see the [M-009 closure record](../testing/M-009_CLOSURE.md).

### 2.1.1.1 — Prototype account creation and balances

- **Backlog / effort:** TASK-004A1; 4 h.
- **Deliverable / Definition of Done:** An intuitive form creates an owned savings account with exact nonnegative synthetic opening balance and clear currency; cards show the saved balance and total. Valid input survives errors; empty state explains next action. Refresh/restart retains records; owner demonstrates the complete path.
- **Dependencies:** TASK-025A; decision gates None.
- **Status / evidence:** Completed — Accepted and Integrated; see the [M-009 closure record](../testing/M-009_CLOSURE.md).

### 1.4.2 — Complete Django configuration and boundaries

- **Backlog / effort:** TASK-022B; 8 h.
- **Deliverable / Definition of Done:** Complete separate development/release settings, private secrets handling, redacted configuration errors and service boundaries; retain working prototype UI. No infrastructure deployment.
- **Dependencies:** TASK-004A1; decision gates None.
- **Status / evidence:** Completed — Accepted and Integrated at `a338168` from accepted source `32b58c6`. See the [TASK-022B review](../testing/TASK-022B_REVIEW.md) and integration record for historical verification.

### 1.5 — GitHub Actions CI

- **Backlog / effort:** TASK-023; 6 h.
- **Deliverable / Definition of Done:** Reviewed CI runs applicable synthetic checks without production secrets; add PostgreSQL integration coverage as persistence is introduced. No automatic deployment.
- **Dependencies:** TASK-022B; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 1.6 — Pi and deployment compatibility assessment

- **Backlog / effort:** TASK-024; 6 h.
- **Deliverable / Definition of Done:** Check intended Pi 5 8 GB/CasaOS/Docker Compose/Cloudflare environment, ARM64 Python/dependency/image compatibility and storage assumptions using synthetic data. Record unsupported combinations; no silently selected OS/image versions or deployment.
- **Dependencies:** TASK-022B; decision gates OQ-004, OQ-008 at acceptance, using evidence this task produces.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 1.7.2 — Invite-only release authentication

- **Backlog / effort:** TASK-025B; 16 h.
- **Deliverable / Definition of Done:** Extend existing Django identity model to email/password membership, expiring hashed single-use invitations, verified-email reset, throttling, suspension/session revocation and secure-cookie/CSRF tests. Synthetic tests only.
- **Dependencies:** TASK-025A, TASK-022B; decision gates OQ-010.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 1.8 — Roles, ownership policy and private health

- **Backlog / effort:** TASK-026; 16 h.
- **Deliverable / Definition of Done:** Admin/User access matrix, deny-by-default service guards and sanitized health views pass synthetic checks. No financial admin models, impersonation, arbitrary password changes or takeover through email/role edits. Financial-path isolation is completed by TASK-003 and verified by TASK-019.
- **Dependencies:** TASK-025B; decision gates OQ-010.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 1.9 — Required Admin MFA

- **Backlog / effort:** TASK-027; 12 h.
- **Deliverable / Definition of Done:** Admin enrollment/challenge/recovery and session invalidation work; no Admin operations before MFA; lost-factor process does not grant financial access.
- **Dependencies:** TASK-026; decision gates OQ-010.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 1.2 — Exact wealth, savings and date rules

- **Backlog / effort:** TASK-002; 6 h.
- **Deliverable / Definition of Done:** Pure exact rules cover observation valuation, net contributions, unknown attribution, per-user dates and indicative goal contributions. Reject excess precision/nonfinite/overflow; no expense/trade/reservation engine.
- **Dependencies:** TASK-001; decision gates OQ-002.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 1.10.1 — Tabler foundation, shells, sign-in and Admin pages

- **Backlog / effort:** TASK-039; 6 h.
- **Deliverable / Definition of Done:** Vendored Tabler 1.8.2 and DEC-038 tokens, dark default theme, separate User and Admin shells, and restyled sign-in, reset, WebAuthn, error and Admin pages with unchanged URLs and behaviour. No CDN or Node build.
- **Dependencies:** TASK-037, TASK-027, TASK-036; decision gates DEC-038.
- **Evidence:** Applicable requirement/test links in the backlog; no execution or acceptance claimed.

### 1.10.2 — Overview, Accounts and account form port

- **Backlog / effort:** TASK-040; 6 h.
- **Deliverable / Definition of Done:** Genel Bakış donut by account with vendored Chart.js 4.6.3, unknown arc and table alternative; Hesaplar list rows; restyled account form with unchanged validation.
- **Dependencies:** TASK-039, TASK-004A1; decision gates DEC-038.
- **Evidence:** Applicable requirement/test links in the backlog; no execution or acceptance claimed.

### 1.10.3 — Main screen as the hub

- **Backlog / effort:** TASK-045; 8 h; added by [DEC-054](../DECISION_LOG.md#dec-054-main-screen-as-the-hub).
- **Deliverable / Definition of Done:** The main screen shows the history line, both distributions and the goals together and leads to every section; inner User pages use the top bar and a section band. Admin layout, amounts, calculation and stored data do not change.
- **Dependencies:** TASK-040, TASK-010, TASK-013; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog; no execution or acceptance claimed.

### 1.3 — PostgreSQL observations and ownership

- **Backlog / effort:** TASK-003; 20 h.
- **Deliverable / Definition of Done:** Versioned PostgreSQL schema/repositories enforce owner relationships, atomic update batches, durable replay/version checks and exact persistence. Test actual PostgreSQL constraints/concurrency; disposable prototype data needs no migration.
- **Dependencies:** TASK-002, TASK-022B, TASK-026; decision gates OQ-002, OQ-007.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 2.1.1.2 — Complete balance and holding observations

- **Backlog / effort:** TASK-004A2; 8 h (2 h before DEC-044).
- **Deliverable / Definition of Done:** Extend the existing form/model path to full account holdings and dated observations; exact validation, atomicity, conflict detection and replay service tests use the shared PostgreSQL foundation. Preserve the prototype workflow.
- **Dependencies:** TASK-004A1, TASK-003; decision gates OQ-002, OQ-007.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 2.1.2 — Account lifecycle and observation revision

- **Backlog / effort:** TASK-004B; 4 h.
- **Deliverable / Definition of Done:** Rename/archive and owned asset definitions preserve history; revision reasons and superseded observations remain available; referenced unit changes cannot reinterpret history.
- **Dependencies:** TASK-004A2; decision gates OQ-002.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 2.5 — Classified savings updates

- **Backlog / effort:** TASK-028; 6 h.
- **Deliverable / Definition of Done:** Optional dated contributions/withdrawals/internal movement annotations save with observations once. Starting wealth is excluded; no double addition. Incomplete intervals or changed coverage give unknown attribution; matching replay is idempotent and conflicting key reuse fails.
- **Dependencies:** TASK-004A2, TASK-002; decision gates OQ-007.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 2.6.1 — Account page and money flow

- **Backlog / effort:** TASK-041; 8 h.
- **Deliverable / Definition of Done:** Owned account page with its own flow; add and withdraw save the new balance and its movement once, atomically.
- **Dependencies:** TASK-040, TASK-004B, TASK-028, TASK-044; decision gates OQ-007.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 2.6.2 — Automatic recurring flows

- **Backlog / effort:** TASK-042; 8 h.
- **Deliverable / Definition of Done:** Weekly and monthly account flows posted once on their due date, labelled automatic and undoable.
- **Dependencies:** TASK-041; decision gates OQ-007.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 2.6.3 — In-app notifications

- **Backlog / effort:** TASK-043; 6 h.
- **Deliverable / Definition of Done:** Owner-only notification list and unread count for posted and failed recurring flows.
- **Dependencies:** TASK-042; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 2.7 — Single-unit accounts and first-run setup

- **Backlog / effort:** TASK-044; 8 h; added by [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup).
- **Deliverable / Definition of Done:** Accounts hold one immutable unit (TRY, USD, EUR or gram gold); creation in that unit; skippable first-run step for the reporting currency and starting accounts; labels without a repeated currency suffix.
- **Dependencies:** TASK-028, TASK-004B; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 3.1.1 — Manual prices and current wealth

- **Backlog / effort:** TASK-008A; 6 h.
- **Deliverable / Definition of Done:** Dated prices, cash/holding totals and warnings work in the shared dashboard; missing values are incomplete, not zero; no independently added investment-account total.
- **Dependencies:** TASK-004B, TASK-002; decision gates OQ-003.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 2.4.1 — Essential PostgreSQL backup and restore

- **Backlog / effort:** TASK-007A; 10 h.
- **Deliverable / Definition of Done:** Synthetic round-trip preserves ownership, observations and exact figures; invalid candidate leaves live data intact; verify safety backup, stopped writers, rollback, session invalidation and paused jobs. No personal data admitted yet.
- **Dependencies:** TASK-003, TASK-008A; decision gates OQ-006.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 3.1.2 — Valuation revisions and distribution

- **Backlog / effort:** TASK-008B; 2 h.
- **Deliverable / Definition of Done:** Complete owned price revisions and composition views; per-holding rounded values sum exactly and warnings persist; reuse shared revision/persistence behavior.
- **Dependencies:** TASK-008A, TASK-028; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 3.3 — Historical wealth snapshots

- **Backlog / effort:** TASK-010; 14 h (6 h before DEC-052).
- **Deliverable / Definition of Done:** Fetch dated prices for the MVP assets (DEC-052). Freeze coherent snapshot values and provenance, not a transaction-ledger reconstruction; missing past data stays missing; comparable interval residual only with valid completeness assertion and source revisions.
- **Dependencies:** TASK-008B, TASK-028; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 4.1 — Goal lifecycle

- **Backlog / effort:** TASK-011; 4 h.
- **Deliverable / Definition of Done:** Owned multiple goals with valid targets/deadlines and explicit closure; no cash reservation behavior.
- **Dependencies:** TASK-008A; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 4.4 — Account-linked goal progress

- **Backlog / effort:** TASK-029; 4 h.
- **Deliverable / Definition of Done:** Owned account links have one active goal per account; concurrent assignments cannot duplicate funding; value/withdrawal changes affect progress without locking money.
- **Dependencies:** TASK-011, TASK-003; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 4.3 — Indicative saving projections

- **Backlog / effort:** TASK-013; 4 h.
- **Deliverable / Definition of Done:** Use linked values, remaining target and local deadline; show funded/overdue/incomplete states and upward-rounded amount; do not infer actual income or investment returns.
- **Dependencies:** TASK-029, TASK-002; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 4.5 — Optional profile and review dates

- **Backlog / effort:** TASK-030; 8 h.
- **Deliverable / Definition of Done:** Users manually maintain optional income/expense estimates and explicitly confirm unchanged information; estimated surplus stays separate; no profile requirement for reports.
- **Dependencies:** TASK-025B, TASK-003; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 2.4.2 — Owned export and expanded recovery

- **Backlog / effort:** TASK-007B; 6 h.
- **Deliverable / Definition of Done:** Export only own data with exact values and safe text; repeat recovery with goals, profile, snapshots, identity/session state and job-state safeguards; whole backup remains operator-only.
- **Dependencies:** TASK-007A, TASK-010, TASK-029, TASK-030; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 6.4 — Saved private monthly reports

- **Backlog / effort:** TASK-031; 14 h.
- **Deliverable / Definition of Done:** Previous local calendar-month report contains available month-end values, reported movements and goal state; preserve missing data and source versions. Atomic immutable revisions, owner-only viewing and no automatic AI.
- **Dependencies:** TASK-010, TASK-013, TASK-030, TASK-007B; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 6.5 — Monthly reporting scheduler

- **Backlog / effort:** TASK-032; 12 h.
- **Deliverable / Definition of Done:** Single scheduled management command claims unique occurrences, survives repeated/concurrent invocation and generates reports without fresh user input or SMTP success; test timezone/month/DST/downtime behavior.
- **Dependencies:** TASK-031; decision gate OQ-005, decided in [DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification).
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 6.6 — Generic reminder email

- **Backlog / effort:** TASK-033; 10 h.
- **Deliverable / Definition of Done:** Send approved generic reminders to verified email using fakes; inspect subjects/bodies/links/logs for financial details or bearer report access; failures do not block reports and ambiguity is visible.
- **Dependencies:** TASK-032, TASK-025B; decision gate OQ-005, decided in [DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification); OQ-009 only before the first live email.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 7.1 — System, privacy and owner verification

- **Backlog / effort:** TASK-019; 24 h.
- **Deliverable / Definition of Done:** Run all MVP acceptance scenarios with synthetic multi-user fixtures, direct-ID/job/export/cache attacks, exact wealth/unknown attribution, usability and recovery. Record actual evidence and close mandatory defects.
- **Dependencies:** TASK-007B, TASK-013, TASK-030, TASK-033, TASK-043, TASK-023, TASK-027; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 7.2 — Compose deployment and recovery rehearsal

- **Backlog / effort:** TASK-020; 24 h.
- **Deliverable / Definition of Done:** After separate infrastructure/deployment authorization, validate ARM64 Compose app/database/runner/tunnel lifecycle on intended Pi/CasaOS host, private listeners/volumes, HTTPS/session settings, backup restoration, rollback and sanitized health. No sensitive data before the release gate.
- **Dependencies:** TASK-019, TASK-024; decision gates OQ-003, OQ-006, OQ-008, OQ-009, OQ-010.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

### 7.3 — Release documentation and acceptance

- **Backlog / effort:** TASK-021; 12 h.
- **Deliverable / Definition of Done:** Observed setup, account/profile/report workflows, operations, recovery, limitations and owner acceptance are recorded; no automatic commit/push/merge/deploy. Real users/sensitive data require all release gates and separate authorization.
- **Dependencies:** TASK-020; decision gates None.
- **Evidence:** Applicable requirement/test links in the backlog and RTM; no execution or acceptance claimed.

## Rollups and milestones

| Rollup | Children | Non-additive hours |
|---|---|---|
| TASK-004 | TASK-004A, TASK-004B | 10 |
| TASK-004A | TASK-004A1, TASK-004A2 | 6 |
| TASK-007 | TASK-007A, TASK-007B | 16 |
| TASK-008 | TASK-008A, TASK-008B | 8 |
| TASK-022 | TASK-022A, TASK-022B | 16 |
| TASK-025 | TASK-025A, TASK-025B | 20 |

M-009 requires TASK-022A/025A/004A1 plus P1-01–P1-06 demonstration and TC-053 evidence. M-001 is full secure foundation at 118 remaining hours: 106 h under DEC-025, where moving four account-work hours earlier explains the change from the former 102-hour proposal, plus the 12 h DEC-039 design port. M-002 is 166 h and, under DEC-040, precedes M-001A at 182 h with W1-01–W1-04; M-004 is 232 h; M-007 is 328 h. Milestone gates add no work outside their leaves.

All intermediate work stays synthetic. M-007 requires full authentication, authorization, Admin MFA, privacy, PostgreSQL integrity, backup/recovery, system verification, deployment rehearsal and owner acceptance before real users or sensitive data. No timebox permits removing safeguards. Later Gemini packages 5.1/5.2 map to TASK-014/015 (12 h each); no Telegram or ledger/reservation package is committed. See [backlog](BACKLOG.md) for historical task dispositions.

Historical WBS 1.1 remains accepted TASK-001 and is excluded from remaining effort. Retain original surviving leaf identities (1.2/1.3, 2.1.2, 2.4.1/2, 3.1.1/2, 3.3, 4.1/4.3, 5.1/5.2 and 7.1–7.3). WBS 2.1.1 is now a parent split into 2.1.1.1/2.1.1.2. Retired 2.2/2.3 ledger, 3.2 actual cash-flow, 4.2 reservation and 6.1–6.3 Telegram packages are not recycled. New Django/identity packages use 1.4–1.9, the design port 1.10, movements 2.5, account money flow 2.6.1–2.6.3, single-unit accounts 2.7, goal links/profile 4.4/4.5 and reports/email 6.4–6.6.
