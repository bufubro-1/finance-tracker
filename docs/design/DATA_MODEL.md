# Finance Tracker — Savings and Wealth Data Model

> **Historical snapshot, 2026-11-05 (`0fdf690`).** The status paragraph records the conceptual model review at that revision. The owner accepted this revision at its integration commit `0fdf690`, so the "pending human review" wording describes the pre-acceptance draft. See [Current Architecture](CURRENT_ARCHITECTURE.md) and the [documentation index](../README.md) for current implementation and acceptance evidence.

Status: Revised conceptual model pending human review; PostgreSQL remains unimplemented. Approved scope is observation-based (DEC-021), with no required detailed ledger, trade records or cash reservations. Exact limits, revision/replay mechanisms and deployment versions retain their gates.

## Representation and authoritative values

Use stable IDs and PostgreSQL relationships. Money uses signed-64-bit integer minor units with explicit currency/scale; cash and goal/flow amounts follow their nonnegative/positive rules. Quantities/prices use exact Decimal-compatible NUMERIC, with validation before any database scale coercion; the proposed 8-digit fractional cap and half-even/ceiling policy require OQ-002 review. Reject nonfinite and out-of-range input; never use floats for authoritative finance. Use native dates and UTC-aware recorded timestamps, interpreting effective financial dates in the User's timezone.

Initial prototype schema uses standard Django user/account/cash-observation models with disposable SQLite and synthetic fixtures. It is a reusable ORM subset, not evidence of PostgreSQL locking/precision/constraints or production suitability. TASK-003 extends the model and verifies PostgreSQL; no financial legacy data migration exists.

## Entity catalog

| Entity | Minimum conceptual attributes | Integrity / purpose |
|---|---|---|
| APP_USER | Django user identity, normalized unique email, active/role flags, password hash; standard sessions remain framework-managed. | Admin/User is application policy; do not expose superuser capability. |
| ADMIN_CREDENTIAL | Admin FK, unique WebAuthn credential id, public key, signature counter, optional nickname, created/last-used times. | Public material only; one Admin may hold several. The last one is removed only by operator recovery ([DEC-034](../DECISION_LOG.md#dec-034-admin-mfa-with-webauthn)). |
| ADMIN_ENROLLMENT_CODE | Admin unique FK, code digest, expiry. | Operator-issued, single-use, 15 minutes; a new code replaces the old one and use deletes it. No plaintext code. |
| USER_SETTINGS | owner unique FK, reporting currency/scale, timezone, first-run completion (in the prototype, the row's existence: first run is pending until it is created), freshness settings, financial revision. | Currency locks after first financial record; per-user settings, not global dataset singleton. TASK-010 adds the times of the last price round and of the last successful one ([DEC-052](../DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp)). |
| INVITATION | intended email, token hash, expiry, used/revoked timestamps, issuing Admin FK. | Single-use; no plaintext token in records/logs. |
| ACCOUNT | id, owner FK, normalized name, savings/investment kind, immutable unit (TRY, USD, EUR or gram gold; [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup)), archive time, version. | Name unique per owner; no authoritative independently editable investment-account total. |
| ASSET | id, owner FK, name/type, declared unit, optional descriptive quoted currency. | Units with observations cannot silently change; no global cross-user instrument sharing required. |
| UPDATE_BATCH | id, owner FK, submission key, immutable request fingerprint, recorded_at. | Unique owner/key; observations and movement annotations commit together. |
| BALANCE_OBSERVATION | id, owner-recorded/derived/automatic origin, owner/account/batch FKs, nonnegative cash_minor, effective_date, recorded_at, supersedes FK, reason, version. | Reporting-currency cash of a reporting-currency account (DEC-048); latest eligible active revision supplies cash. Zero is valid. |
| HOLDING_OBSERVATION | id, owner/account/asset/batch FKs, exact quantity, effective_date, recorded_at, supersedes FK, reason. | Non-cash quantities; zero closes a position; no trade journal is needed. |
| PRICE_OBSERVATION | id, owner/asset/update-batch FKs, exact positive unit price, effective_date, recorded_at, supersedes FK, reason. | Implemented by TASK-008A. Price is in owner reporting currency; preserve revisions and do not use future prices. Append-only, one correction chain per asset and date; a second price for a date supersedes the first with an automatic reason ([DEC-049](../DECISION_LOG.md#dec-049-recurring-flow-notification-and-price-preparation-choices)). TASK-010 adds `source`, manual or api; a fetched price supersedes a manual one of the same date ([DEC-052](../DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp)). |
| SAVINGS_MOVEMENT | id, optional withdrawn_at, owner/batch/account FKs, effective_date, contribution/withdrawal/incoming-transfer/outgoing-transfer kind, positive exact amount in the account's unit, counter-account FK for same-unit transfers only ([DEC-047](../DECISION_LOG.md#dec-047-movement-annotations-money-flow-correction-and-owner-timezone)). | External vs boundary of all tracked accounts; unknown in-kind amount prevents completeness, not an invented value. Amount is required for counted flow; an unknown flow can instead remain an unclassified update. |
| RECURRING_FLOW | id, owner/account FKs, name, direction, positive exact amount in the account's unit ([DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup)), weekly weekday or monthly day 1–28, start date, schedule-after date, stopped date, version, submission key and fingerprint. | Implemented by TASK-042 under [DEC-040](../DECISION_LOG.md#dec-040-account-money-flow-and-recurring-flows). A definition only: it holds no balance. Same owner as its account and in the account's unit. Schedule or direction changes keep earlier due dates (BR-026). Due dates are later than the schedule-after date, which is the local date of creation, last change or leaving the archive ([DEC-049](../DECISION_LOG.md#dec-049-recurring-flow-notification-and-price-preparation-choices)). |
| RECURRING_OCCURRENCE | id, owner/flow FKs, due date, posted/failed/undone status, failure code, resolved_at, frozen name/direction/amount, optional posting and undo update-batch FKs. | Implemented by TASK-042 under [DEC-041](../DECISION_LOG.md#dec-041-automatic-recurring-flows-and-notifications). Unique flow/due date and unique batch. The due date fits the flow's schedule, and the batch has the flow's owner and account. A posted row commits with its batch; a failed row has none. Undo keeps the original rows and sets the movement's withdrawn_at. |
| NOTIFICATION | id, owner FK, kind, occurrence FK, created_at, read_at. | Implemented by TASK-043 under [DEC-041](../DECISION_LOG.md#dec-041-automatic-recurring-flows-and-notifications). Unique occurrence; commits with it. Kind follows the occurrence's first result. Only read_at changes, once. Owner-only, shown in the application. |
| MOVEMENT_CONFIRMATION | owner FK, start/end snapshot FKs, confirmed_at, digest binding both points, the movements of the interval with their prices and later corrections of the sources. | Implemented by TASK-010. Append-only; counts only while the digest of the current records is the same. Explicit all-external-movements declaration for the interval; never inferred from absence. Invalidate on affected revision/scope change. |
| WEALTH_SNAPSHOT | id, owner FK, as_of_date, generated_at, currency/scale, calculation_version, supersedes FK, exact subtotal_minor, number of unknown and stale values, source digest. | Implemented by TASK-010 under [DEC-051](../DECISION_LOG.md#dec-051-recovery-distribution-and-history-preparation-choices). Append-only. A point belongs to its own date and is made from records dated up to it; only the point of the current date gets a newer revision. The residual is computed from two points and a valid confirmation and is not stored. |
| SNAPSHOT_LINE | snapshot/account/optional asset FKs, frozen account name, unit, quantity, price and value_minor, source IDs, observation and price dates, stale flag and issue. | Implemented by TASK-010. Append-only. Frozen values/provenance survive later edits; cash line has no noncash asset requirement. |
| GOAL | id, owner FK, name, target_minor in the reporting currency, target_date, closed_at (empty while active), version, submission key and fingerprint, created_at. | Implemented by TASK-011 under [DEC-053](../DECISION_LOG.md#dec-053-goal-placement-archived-links-and-joint-review). Targets/progress do not create wealth; no reserved amount field. Needs an existing account, because the first account locks the currency. A closed goal never changes. |
| GOAL_ACCOUNT_LINK | id, owner/goal/account FKs, created_at, released_at. | Implemented by TASK-029. Unique active link per account, including concurrent assignments; closure releases links atomically. A row changes once, when released_at is set. Goal, account and link have the same owner. Archiving keeps the link, but the account is not counted until it leaves the archive ([DEC-053](../DECISION_LOG.md#dec-053-goal-placement-archived-links-and-joint-review)). |
| FINANCIAL_PROFILE | owner unique FK, optional estimated monthly income_minor and expenses_minor in the reporting currency, updated_at, reviewed_at, version. | Implemented by TASK-030 under [DEC-055](../DECISION_LOG.md#dec-055-profile-review-owned-export-monthly-report-and-the-sixth-section). Needs an existing account, because the first account locks the currency. No postings; saving refreshes reviewed_at, also with unchanged values; missing values remain missing. |
| REPORT_SCHEDULE | owner unique FK, enabled, month day 1–28, local time, active_from, paused_at, version. | Implemented by TASK-032 under [DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification). Off by default. The time zone is the one of USER_SETTINGS. Only due times after active_from count, and every change moves it to the time of the change. A restore sets paused_at; only the operator clears it. |
| MONTHLY_REPORT | id, owner/wealth_snapshot FKs, period start/end, generated_at, revision_of FK, currency and scale, calculation_version, immutable exact summary/movement/goal values and warnings. | Implemented by TASK-031 under [DEC-055](../DECISION_LOG.md#dec-055-profile-review-owned-export-monthly-report-and-the-sixth-section), made on request or by the schedule of TASK-032; the job row points to the report, so the report has no schedule FK. One root per owner and month; the month-end value is computed when the report is made and the saved point is only linked, when there is one. Owner-only retrieval; separate generation-time goal values from period-end wealth. No public or bearer report link. |
| JOB_OCCURRENCE | id, owner FK, kind, period start, due instant, status done/failed, report FK, resolved_at. | Implemented by TASK-032 under [DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification) for reports. Unique owner/kind/period, so an edited schedule cannot repeat a month. A done report row has its report and a failed one has none; on PostgreSQL the report has the same owner and month. The row is written after the report, so a crash between the two finds the existing report. |
| EMAIL_DELIVERY | id, occurrence FK, verified recipient reference, attempts/status, provider acknowledgement, sanitized error/times. | Generic templates only; no financial body, reset/invitation token or prompt retention. |
| SECURITY_EVENT | id, actor FK optional, event kind, timestamp, sanitized target/account-lifecycle metadata. | No financial values/payloads; necessary membership/MFA/recovery operational audit only. |

The catalog defines conceptual responsibilities, not generated migrations or final field signatures. Django/framework session tables are implementation details.

## Ownership, revisions and concurrency

- All private entities carry owner context directly or through a mandatory owned parent. References among accounts, assets, batches, movements, goals, snapshots and reports must have the same owner. Enforce that relationship at the database boundary as well as services; a simple independent FK alone does not prove same-owner integrity. Review concrete composite constraints/migrations in TASK-003.
- Maintain per-owner/account versions. A write checks expected version, locks relevant rows in deterministic order, validates and commits one batch plus replay key/fingerprint. Identical committed intent returns original result; key reuse with changed payload fails. Rolled-back keys do not consume the intent. Exact locking/replay policy is OQ-007.
- Preserve observations via superseding revisions and reason; only one active revision of an observation and one eligible observation per owner/account/asset/effective date. Corrections cannot change owner, currency or unit meaning. Zero quantity closes a holding without erasing history. Account archive preserves history and changes comparison coverage.
- At an as-of date, select only observations/prices effective on or before that date. Cash is counted once; investment-account total is derived from cash plus priced holdings. A reported aggregate account balance cannot be added to those holdings.
- Coherent snapshot generation freezes its account coverage, values/source versions and flags in one read transaction. Saved snapshots/reports are immutable; originals and later revisions remain distinguishable. Missing history stays missing. Goal generation-time information is labeled independently when no period-end version exists.
- User movement confirmation binds the interval to immutable endpoints and applicable source/flow revisions. Missing classification, unknown valuation or changed coverage yields unknown attribution. A supported residual is never labeled investment profit or a return percentage.
- One active GOAL_ACCOUNT_LINK per account is a database uniqueness rule, independent of target status. End links atomically when closing the goal. There is no financial cash lock or duplicated goal balance.

## Editable ER diagram

```mermaid
erDiagram
    APP_USER ||--o| USER_SETTINGS : configures
    APP_USER ||--o{ INVITATION : issues_as_admin
    APP_USER ||--o{ ADMIN_CREDENTIAL : proves_with
    APP_USER ||--o| ADMIN_ENROLLMENT_CODE : enrolls_with
    APP_USER ||--o{ ACCOUNT : owns
    APP_USER ||--o{ ASSET : defines
    APP_USER ||--o{ UPDATE_BATCH : submits
    UPDATE_BATCH ||--o{ BALANCE_OBSERVATION : records
    UPDATE_BATCH ||--o{ HOLDING_OBSERVATION : records
    UPDATE_BATCH ||--o{ SAVINGS_MOVEMENT : explains
    ACCOUNT ||--o{ BALANCE_OBSERVATION : has
    ACCOUNT ||--o{ RECURRING_FLOW : expects
    RECURRING_FLOW ||--o{ RECURRING_OCCURRENCE : resolves
    UPDATE_BATCH o|--o| RECURRING_OCCURRENCE : posts
    RECURRING_OCCURRENCE ||--o| NOTIFICATION : announces
    ACCOUNT ||--o{ HOLDING_OBSERVATION : has
    ASSET ||--o{ HOLDING_OBSERVATION : identifies
    ASSET ||--o{ PRICE_OBSERVATION : values
    APP_USER ||--o{ WEALTH_SNAPSHOT : owns
    WEALTH_SNAPSHOT ||--o{ SNAPSHOT_LINE : freezes
    WEALTH_SNAPSHOT ||--o{ MOVEMENT_CONFIRMATION : bounds
    APP_USER ||--o{ GOAL : owns
    GOAL ||--o{ GOAL_ACCOUNT_LINK : tracks
    ACCOUNT ||--o{ GOAL_ACCOUNT_LINK : funds_over_time
    APP_USER ||--o| FINANCIAL_PROFILE : reviews
    APP_USER ||--o{ REPORT_SCHEDULE : chooses
    REPORT_SCHEDULE ||--o{ MONTHLY_REPORT : generates
    WEALTH_SNAPSHOT ||--o{ MONTHLY_REPORT : supports
    REPORT_SCHEDULE ||--o{ JOB_OCCURRENCE : claims
    JOB_OCCURRENCE ||--o{ EMAIL_DELIVERY : attempts
    APP_USER o|--o{ SECURITY_EVENT : acts
```

Relationships shown are representative; catalog/service rules additionally constrain ownership, revision chains, source/destination movements and the two confirmation endpoints. No diagram relationship grants Admin financial access. Revisions cannot cycle.

## Historical model and recovery

The earlier DATASET_SETTINGS singleton becomes per-user settings. FINANCIAL_TRANSACTION and POSTING remain deferred ledger proposals; GOAL_ALLOCATION remains a deferred reservation proposal. TELEGRAM_SETTINGS/NOTIFICATION_RULE/NOTIFICATION_DELIVERY are deferred Telegram entities, not aliases for new report/email tables. Their original definitions are retained in Git baseline `5052b5b`; no such deployed tables or migrations need conversion.

PostgreSQL backup/restore is operator-only, consistent and candidate-validated; CSV is User-only portability with exact values/formula neutralization. A restored snapshot preserves ownership, revision/replay and report provenance. Before resumption revoke sessions/tokens as appropriate and pause jobs to reconcile invitation/reset and delivery state; secrets remain externally supplied. Location/cadence/retention/RPO/RTO and physical storage are unresolved operating gates, not implemented controls.
