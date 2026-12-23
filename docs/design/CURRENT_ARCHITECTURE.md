# Current architecture

This document maps the implemented code. The [approved architecture](ARCHITECTURE.md), [data model](DATA_MODEL.md), and [Decision Log](../DECISION_LOG.md) govern the target and remaining decisions.

## Django prototype

The owner-accepted M-009 path is a local, server-rendered Django application using synthetic data and private SQLite. TASK-022B separately adds the development and release configuration split. See the [closure](../testing/M-009_CLOSURE.md) and [configuration review](../testing/TASK-022B_REVIEW.md).

| Component | Responsibility |
|---|---|
| `django_app/__main__.py`, `settings.py`, `settings_common.py` | Guarded loopback development startup, separate SQLite configuration, shared framework and logging settings |
| `django_app/urls.py`, `views.py`, `forms.py`, `templates/`, `static/` | Django routes, Turkish server-rendered pages, validated account form, and browser-local theme preference |
| `django_app/identity/` | Email-based custom user model, invitations and suspension, role guard, and operator commands |
| `django_app/account_rules.py` | Pure account-name normalization, fixed USD and amount validation, and exact amount formatting |
| `django_app/services.py` | Owner checks, atomic account creation and opening, replay protection, and account-card and subtotal queries |
| `django_app/goals.py` | Owner-scoped goals: create, edit, link accounts, close, and list with progress. It uses `services.py`, never the reverse |
| `django_app/financial_profile.py` | Optional monthly income and expense estimates with an explicit review date. No other calculation reads them |
| `django_app/exports.py` | A User's own records as one ZIP of CSV files, built in memory from one committed state. It lists every exported model and column, and every model left out with a reason |
| `django_app/reports.py` | Saved reports of the previous local month: generate, list and read. A report is built from one committed state and its page is drawn from the saved row |
| `django_app/schedule.py`, `management/commands/run_scheduled_jobs.py` | The User's monthly report time and the one command that makes the reports that are due and then sends the reminder emails, outside transactions. It uses `reports.py`, never the reverse; a host timer has to start it. Reminders are off while `REMINDER_EMAIL_FROM` is blank |
| `django_app/models.py` and migrations | User settings, owned accounts, and opening observations via the ORM |
| `django_app/configuration.py`, `settings_release.py` | Redacted input validation, supported secret files, and separate release settings selecting the PostgreSQL backend |
| `django_app/recovery.py`, `management/commands/` | Operator-only encrypted PostgreSQL backup, validated restore, database swap and undo (TASK-007A); no web route |
| `django_app/price_provider.py` | The only outbound request: validated Frankfurter rates, off by default, called by `refresh_prices` outside transactions ([DEC-052](../DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp)) |

All Django paths are under [the Django package](../../src/finance_tracker/django_app/). The development launcher forces its settings and a `127.0.0.1` listener.

1. A synthetic User signs in through Django authentication. Session and CSRF middleware protect the prototype flow.
2. The account form validates the name, fixed USD currency, and opening amount. The view sends the authenticated User and validated intent to the service.
3. The service enforces the owner boundary and transaction scope. SQLite stores the account, exact opening observation in integer minor units, and the submission guard. A matching replay returns the existing account. The opening produces no movement.
4. Owner-scoped reads feed account cards and the dashboard subtotal. Staff and superuser identities are denied access to financial pages.

Under [DEC-032](../DECISION_LOG.md#dec-032-application-admin-boundary), `admin_views.py` serves membership, pending-invitation revocation and sanitized health pages under `/yonetim/` to non-superuser staff, in both settings modes.

Under [DEC-034](../DECISION_LOG.md#dec-034-admin-mfa-with-webauthn), an Admin's correct password stores only a short-lived pending login; Django `login()` runs after a WebAuthn assertion in `mfa_views.py`. Every `/yonetim/` request also requires the key that started the session to still exist. `identity/webauthn_adapter.py` is the only module that imports py_webauthn. Keys and enrollment codes are identity models. Each settings mode names one relying-party ID and origin, and a system check rejects an unusable pair. `reset_admin_mfa` is the operator's lost-factor recovery.

### Prototype schema differences from the data model

The [models](../../src/finance_tracker/django_app/models.py) are a disposable synthetic subset of the [data model](DATA_MODEL.md). The [TASK-004A1 review](../testing/TASK-004A1_REVIEW.md) records the accepted prototype conventions. The differences below are not target contracts.

| Data model entity | Prototype implementation | Difference |
|---|---|---|
| USER_SETTINGS | `UserSettings` | Accepts the currency/scale pairs known to `finance_rules` by database check; the pair cannot change once the owner has an account (service plus PostgreSQL trigger). The UI stays USD-only. No timezone, freshness settings or financial revision. Migration 0011 adds `prices_checked_at` and `prices_succeeded_at`. |
| ACCOUNT | `Account` | `savings` or `investment` kind. Nullable `archived_at` (migration 0004): an archived account leaves the list and totals, refuses updates and renames, and can be restored. `version` (>= 1) is bumped by each committed write; unique (id, owner) is the composite-FK target. |
| UPDATE_BATCH | `UpdateBatch` | Owner, submission key, immutable fingerprint and recorded time; unique (owner, key). Holds the account-creation and balance-update replay guards. |
| BALANCE_OBSERVATION | `BalanceObservation` | Direct owner FK, batch FK, one-to-one `supersedes` and `reason`. One root per account and date; the chain tip is the active revision; a correction needs a reason. On PostgreSQL composite FKs enforce same owner for account and batch and same owner, account and date for the superseded row; rows are append-only. |
| ASSET | `Asset` | Owned currency (TRY, USD, EUR) or gold unit and karat ([DEC-044](../DECISION_LOG.md#dec-044-holdings-scope-and-gold-karats)); unique per owner. On PostgreSQL a referenced asset cannot change kind, currency, unit or karat. No names, rename or archive. |
| HOLDING_OBSERVATION | `HoldingObservation` | Like the balance observation, with one chain per account, asset and date and quantity `NUMERIC(38,8)` (exact text on SQLite). Same composite-FK and append-only rules on PostgreSQL. |
| RECURRING_FLOW | `RecurringFlow` | Migration 0008. A definition only: direction, exact amount in the account's unit, one weekday or month day 1–28, start date and `schedule_after`; unique (owner, submission key). On PostgreSQL a composite FK keeps the account's owner. |
| RECURRING_OCCURRENCE | `RecurringOccurrence` | One row per flow and due date: posted, failed with a code, or undone, with the flow's name, direction and amount frozen. On PostgreSQL triggers check the schedule and the posting batch and allow only one change, posted to undone. |
| NOTIFICATION | `Notification` | Migration 0009. One row per posted or failed occurrence, written in the same transaction. On PostgreSQL a composite FK keeps the owner, and triggers check the kind and allow only `read_at` to be set once. |
| PRICE_OBSERVATION | `PriceObservation` | Migration 0010. Positive price `NUMERIC(38,8)` (exact text on SQLite) for one unit of an asset, in the owner's reporting currency. One root per asset and date; a second price for the date supersedes the first with an automatic reason. Same composite-FK and append-only rules on PostgreSQL. Migration 0011 adds `source`, manual or api. |
| WEALTH_SNAPSHOT | `WealthSnapshot` | Migration 0012. One root per owner and date; a newer revision supersedes it only while the date is the current one. The subtotal is empty above the supported limit. On PostgreSQL composite FKs keep the owner and date of a chain, and rows are append-only. |
| SNAPSHOT_LINE | `SnapshotLine` | Migration 0012. One line per account and asset, with the source balance, holding and price rows. A line has a value or an issue: missing balance, missing price or overflow. On PostgreSQL composite FKs tie each source to the same owner, account, asset and date, and rows are append-only. |
| MOVEMENT_CONFIRMATION | `MovementConfirmation` | Migration 0012. Unique per owner, two points and digest. Append-only on PostgreSQL. |
| GOAL | `Goal` | Migration 0013. Name, positive target in the reporting currency, target date, `closed_at` and `version`; unique (owner, submission key). On PostgreSQL a trigger keeps the owner, key, fingerprint and creation time, freezes a closed goal and refuses deletion. |
| GOAL_ACCOUNT_LINK | `GoalAccountLink` | Migration 0014. One active link per account by a partial unique index. On PostgreSQL composite FKs keep the owner of goal and account, and rows are append-only except setting `released_at` once. |
| FINANCIAL_PROFILE | `FinancialProfile` | Migration 0015. One row per owner with optional amounts in the reporting currency; empty is unknown and 0 is an estimate. Range and version checks, no trigger. |
| MONTHLY_REPORT | `MonthlyReport` | Migration 0016. Values, movements, goals and warnings are one JSON payload of text, integers, booleans and null. One root per owner and month with a chain of revisions. On PostgreSQL composite FKs keep the owner, the month of a chain and the date of the linked point, and rows are append-only. |
| REPORT_SCHEDULE | `ReportSchedule` | Migration 0017. One row per owner: on or off, month day 1–28, local time, `active_from`, `paused_at` and `version`. Range and version checks, no trigger. |
| JOB_OCCURRENCE | `JobOccurrence` | Migration 0017. One row per owner, kind and month: done with its report, or failed. On PostgreSQL a composite FK keeps the owner and the month of the report. Migration 0018 adds the reminder kind with its attempts; checks tie each kind to its statuses. |
| Other entities | None | Not implemented. |

TASK-003 (migration 0002) adds the batch, version and revision shape above. The development application still runs on SQLite; PostgreSQL integrity is proven by the tests in `tests/postgres`. TASK-004A2 (migration 0003) adds assets, holding observations and the `/accounts/<id>/guncelle/` form; an open holding without a price leaves the recorded total incomplete. TASK-004B (migration 0004) adds rename, archive and unarchive at `/accounts/<id>/ad/` and `/accounts/<id>/arsiv/` and a read-only revision history on the update page. TASK-028 (0005) adds movements, TASK-044 (0006) single-unit accounts, and TASK-041 (0007) the owner timezone and the account page that replaces the update page. TASK-042 (0008) adds recurring flows and an `origin` (owner, derived or automatic) on observations; every read or change of a balance first posts the due occurrences, so a GET request may write. TASK-043 (0009) adds notifications at `/bildirimler/` and an unread count in the User navigation; the count is read only when that navigation renders. TASK-008A (0010) adds dated prices at `/fiyatlar/`, one per unit and shared by its accounts. The newest price dated today or earlier values each holding, rounded half-even per account, and the wealth total adds the results; a missing price or an amount out of range stays unknown, and a price older than 7 days still counts but is marked. TASK-010 (0011, 0012) fetches prices and saves the wealth history. Opening a page posts due flows, fetches prices, then saves the points that are due: today, and every missed day with a recorded balance and every missed month end after the first point. On PostgreSQL the points are read in one REPEATABLE READ transaction. The main screen and the history use the same valuation function. `/gecmis/` shows the points and compares two of them; the residual stays unknown until the owner confirms that all money flows of the interval are recorded and no other reason applies. TASK-011 (0013) adds goals at `/hedefler/`. TASK-029 (0014) links whole accounts to a goal at `/hedefler/<id>/hesaplar/`; progress adds the account values that the main screen already computed, and a link changes no total. TASK-013 shows the indicative monthly saving next to the progress; it is computed on reading by `finance_rules.indicative_monthly_saving` and never stored. TASK-045 makes the main screen (**Ana ekran**, `/`) the hub of the User pages under [DEC-054](../DECISION_LOG.md#dec-054-main-screen-as-the-hub): the history line, the distributions by asset type and by account and the first goals stand together, and cards lead to the six sections. From 992 px the other User pages have a top bar; phones keep the bottom bar. The inner pages extend `page_band.html`. It changes no calculation and no stored data. Prototype records are disposable and are not a production migration source.

## Streamlit configuration shell

The [Python package](../../src/finance_tracker/) retains TASK-001's `__main__.py`, `app.py`, and `config.py`. Its entry point runs Streamlit on loopback. The app validates environment inputs, exposes redacted configuration status, and leaves the data path unopened. No provider calls run from this shell; the Django prototype can fetch prices when the operator turns that on ([DEC-052](../DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp)).

## Release boundary

Every response of the application carries `no-store`, also error pages, through one middleware entry; static files stay cacheable. On PostgreSQL migration 0019 refuses `NaN` in every exact number. Pages and reports load only the newest row per account and asset, except the step that saves history points and the start of a price round, which still read the whole history. A scheduled report saves no history point, because its run has no fresh prices; the next visit saves the points that are due.

Release settings define a PostgreSQL configuration contract. The PostgreSQL driver, verified production storage, complete identity lifecycle and authorization, scheduled and off-device backups, and deployment remain later work. The planned production stack uses Raspberry Pi 5 (8 GB), CasaOS, Docker Compose, and Cloudflare Tunnel with HTTPS. Deployment and compatibility remain subject to their task gates. The generic reminder email is built and off until a provider is chosen, Gemini is later and consent-gated, and Telegram is deferred.

See [local setup](../SETUP.md) for the available commands and configuration.
