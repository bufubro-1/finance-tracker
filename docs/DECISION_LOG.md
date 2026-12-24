# Finance Tracker — Decision Log

> **Historical snapshot, 2026-11-05 (`0fdf690`).** The following note describes that baseline. The owner accepted the revision at its integration commit `0fdf690`, and OQ-001 is closed. Later sections record subsequent decisions. See [Current Architecture](design/CURRENT_ARCHITECTURE.md) and the [documentation index](README.md) for current implementation and acceptance evidence.

Historical baseline note (2026-11-05): The owner approved the Savings and Wealth MVP, Early Working Prototype strategy and 264-hour remaining development planning baseline, then authorized this documentation revision. Revised document acceptance remains at the Human Review Gate. Only historical TASK-001 is implemented/accepted; no new application, infrastructure or deployment is authorized by this record.

## Current approved revision decisions

| ID | Decision | Status / source | Consequences |
|---|---|---|---|
| DEC-020 | Approve the Savings and Wealth MVP: current balances/holdings, simple contributions/withdrawals, manual updates, qualified valuation/history, goals, optional estimated profile and monthly reports. | Owner-approved product scope, 2026-11-05 | Replaces comprehensive expense/trade-ledger obligations for MVP. FR-006/007/008/009/010/013/017 and related task/story/use-case obligations are deferred, not completed. |
| DEC-021 | Use observation updates plus minimal savings movement history; update and classify together; show unknown attribution when data cannot support the distinction. | Owner-selected and approved, 2026-11-05 | Initial wealth is not a contribution; internal movement has zero external contribution; an annotation never increases entered balance again. Preserve revisions/snapshots rather than introducing a general ledger. |
| DEC-022 | Account-linked goals, per-user currency/timezone, optional manually reviewed profile, and immutable previous-local-calendar-month reports with generic reminder email. | Owner-selected and approved, 2026-11-05 | Each account supports one active goal; funds are not locked. Estimates are not actual flows. Generate reports even without updates; no financial email or bearer report access. Supersedes DEC-005 reservation direction for MVP and DEC-011 no-snapshot proposal. |
| DEC-023 | Django server-rendered monolith/PostgreSQL; invite-only email/password; Admin/User isolation; required Admin MFA; 10 invited users/3 active sessions. | Owner-selected and approved, 2026-11-05 | Supersedes DEC-004 and DEC-009 target. Standard authentication is only the foundation; full object authorization/privacy/recovery are mandatory before real users or sensitive data. Host operator remains a separate trust boundary. |
| DEC-024 | Intended release host: Raspberry Pi 5 (8 GB), CasaOS, Docker Compose, Cloudflare Tunnel with HTTPS; CI and manually authorized deployment. | Owner-approved intended environment, 2026-11-05 | Compatibility, versions, storage, container/runtime setup and deployment verification are later TASK-024/020 work. No infrastructure implemented; no automatic deployment or direct public database/origin. |
| DEC-025 | Approve 264 remaining development hours at 8 h/week, including a 16-hour Early Working Prototype allocated from existing work. | Owner-approved planning baseline and milestone strategy, 2026-11-05 | M-009=16 h using TASK-022A 8 + TASK-025A 4 + TASK-004A1 4. Full foundation=106; M-001A=128; M-002=134; M-003=142; M-004=168; M-008=204; M-007=264. Range 224–336 h; no date guarantee. Supersedes DEC-015 future schedule; its history is preserved. Gemini later 24 h; Telegram uncommitted. Totals after TASK-002 are updated by [DEC-039](#dec-039-design-port-tasks-in-the-baseline) , [DEC-040](#dec-040-account-money-flow-and-recurring-flows) and [DEC-041](#dec-041-automatic-recurring-flows-and-notifications). |
| DEC-026 | Authorize the affected documentation revision, including protected Charter/governance updates, on a dedicated documentation branch and stop at Human Review Gate. | Owner-authorized documentation work, 2026-11-05 | Current work has no backlog task ID. Scope includes prototype clean navigation/cards/form criteria and intended CasaOS/Compose deployment. Does not authorize application/infrastructure work, staging/commit/push/PR/merge or deployment. Historical DEC-019 exclusion is fulfilled and superseded for this explicitly authorized review. |

## DEC-027 Bilingual Django interface

- **Status** — Accepted product direction. Implementation pending.
- **Approval and scope** — On 2026-11-28 the owner approved the bilingual Django proposal and its recording in the Decision Log and backlog. The approved scope covers the current Django sign-in, navigation, account workflows, forms and error pages. The implementation task requires separate authorization.
- **Related records** — [TASK-034](planning/BACKLOG.md), [NFR-004](requirements/SRS.md#nfr-004--simple-usable-interface), [TC-074](testing/TEST_PLAN.md#tc-074--bilingual-django-interface) and the [TASK-004A1 review](testing/TASK-004A1_REVIEW.md). Traceability was added on 2026-12-06. Hours and milestone remain unscheduled.

Turkish is the default on first visit. English is selectable before and after sign-in, and the browser remembers an explicit choice. The selected language applies to the in-scope interface, validation feedback and the HTML language attribute. This adds English as an option while preserving the existing Turkish experience and the Finance Tracker name.

The presentation preference leaves ownership, monetary input, reporting currency and financial calculations unchanged. The historical Streamlit shell is exempt from unrelated localization. The approved DEC-025 hours and milestones remain the scheduling baseline pending a separate planning decision.

Verify both language paths with synthetic data, including first visit, selection and persistence, sign-in, account forms, errors and equivalent results for identical financial input. Django's built-in translation support is the proposed implementation approach. This decision supersedes the Turkish-only interface rule recorded with TASK-004A1 for the approved target and preserves that task's historical acceptance.

## DEC-028 Shared GitHub identity

- **Status** — Accepted governance decision. On 2026-12-06 the owner confirmed final acceptance of the documentation follow-up integrated at `606096a`. On 2026-12-06 the owner also confirmed the independent technical review of that diff.
- **Approval and scope** — In the 2026-12-02 “Phase 5 — Batch 3 Verified Documentation Follow-Up” authorization, the owner accepted the verified implementation of both independently reviewed GitHub administrative operations and explicitly approved continued use of the existing GitHub account and credential mechanism by the owner and authorized coding agents. The follow-up covers the four authorized documentation files at baseline `2a175799ef272d9755496bea471e3bd0e5b68e99`.
- **Related records** — [Git operation authorization](../BRANCH.md#operation-authorization), [GitHub main history protection](../BRANCH.md#github-main-history-protection), [GOV-AUD-001](testing/AUDIT.md#gov-aud-001--main-history-protection), and [GOV-AUD-002](testing/AUDIT.md#2026-12-02-follow-up-for-gov-aud-002).

The owner chose to retain the shared GitHub identity. Separate agent identities, credential isolation infrastructure, and human-only pushes are outside the current governance requirements. `main-update-authorization` is outside this remediation scope.

The owner accepts that GitHub cannot distinguish human-operated and agent-operated actions performed through the same authenticated account. The ruleset protects the history of `main` against non-fast-forward updates and deletion. Authority to act remains limited to the scope of the owner's approval. Existing operation-specific authorization, review requirements, and host restrictions remain mandatory.

Review the exact documentation diff independently before final owner acceptance. Verify the next authorized integration push and retain the applicable CI and release gates.

## DEC-029 Optional Graphify index

- **Status** — Accepted tool-policy decision, 2026-12-06. The owner, who did not author the change, independently reviewed commit `c2d8492` on 2026-12-06 under the [AI review requirements](agents/AI_REVIEW.md#review-disposition).
- **Approval and scope** — The owner chose to keep Graphify as an optional local index rather than a mandatory project dependency. Covers the Graphify section of [Agent instructions](../AGENTS.md#graphify) and the existing Graphify row of the [Tool Policy](agents/TOOL_POLICY.md#optional-workflows).

Agents may use an existing, sufficiently current graph to locate code and documents. They confirm material conclusions against tracked sources and fall back to local search when the graph is missing, stale or incomplete. Generated `graphify-out/` content stays outside task diffs unless the owner authorizes it. Making Graphify mandatory or committing its output requires a new owner decision.

## DEC-030 Django-only release image

- **Status** — Accepted packaging direction, 2026-12-07. Implementation pending.
- **Approval and scope** — During TASK-024 acceptance on 2026-12-07 the owner approved option 1 of the pyarrow and 16K-page assessment: the release image carries the Django dependencies only. Streamlit moves to an optional extra for the historical loopback shell.
- **Related records** — [TASK-024 review](testing/TASK-024_REVIEW.md), [OQ-004](#open-decisions-and-implementation-gates), [RISK-020](planning/RISK_REGISTER.md) and [TASK-020](planning/BACKLOG.md).

The owner-run host test showed pyarrow 26.0.1 working on the Pi 5 16K-page kernel. Removing Streamlit and its native dependencies from the release image removes the need to repeat that check on every upgrade and reduces image size and dependency surface. The 4K-page kernel switch is not adopted.

The change to `pyproject.toml`, the lock and CI is a dependency and packaging change. It needs a separately prepared and authorized task before TASK-020 and adds no hours to the DEC-025 baseline. CI keeps testing both the Django-only set and the development set with Streamlit.

## DEC-031 Interim release identity choices

- **Status** — Accepted owner decisions, 2026-12-07, made at the TASK-025B Human Review Gate before integration. OQ-010 stays open for Admin MFA, bootstrap and last-Admin recovery.
- **Approval and scope** — The owner chose among options presented for the [TASK-025B review](testing/TASK-025B_REVIEW.md). The scope covers invitation issuing, throttle and expiry values, link origin, password wording and the client-address resolution check assigned to TASK-020.
- **Related records** — [TASK-025B](planning/BACKLOG.md), [TASK-020](planning/BACKLOG.md), [TASK-026](planning/BACKLOG.md), [TASK-027](planning/BACKLOG.md), [OQ-010](#open-decisions-and-implementation-gates) and [TASK-034](planning/BACKLOG.md).

The values are approved as implemented: invitations expire after 72 hours and reset links after one hour. Throttles use a 15-minute window: 5 login attempts per email and 30 per client address; 3 reset requests per email and 20 per client address.

Issuing invitations stays a development-only operator command. Release invitations remain closed until the TASK-026 Admin interface and TASK-027 Admin MFA exist. A dedicated public-origin setting for invitation links is introduced when release invitations are enabled. Invitation links no longer derive from the CSRF trusted origins.

Behind Cloudflare Tunnel all clients can share one address, so per-address counters could lock out every member. TASK-020 acceptance therefore implements and verifies client-address resolution for authentication throttles before remote release, trusting a forwarded client address only from the tunnel.

The interface uses "şifre" consistently, including Django validator and mismatch messages, ahead of TASK-034.

## DEC-032 Application Admin boundary

- **Status** — Accepted owner decisions, 2026-12-08, given when authorizing TASK-026 implementation. OQ-010 stays open for Admin MFA and lost-factor recovery (TASK-027).
- **Approval and scope** — The owner decided the Admin identity, Admin surface, release gating, bootstrap and last-Admin rules for TASK-026.
- **Related records** — [TASK-026](planning/BACKLOG.md), [TASK-027](planning/BACKLOG.md), [OQ-010](#open-decisions-and-implementation-gates), [DEC-031](#dec-031-interim-release-identity-choices) and the [TASK-026 review](testing/TASK-026_REVIEW.md).

An Admin is a user with `is_staff` set and is never a superuser. Admin and financial User are separate identities, and Admin has no financial access or bypass.

The Admin surface is custom server-rendered pages under `/yonetim/`: member list, pending invitations with revoke, member suspension and reactivation, and sanitized health. `django.contrib.admin` is not installed. No form edits email, role or password.

The Admin pages work under the prototype settings only. Release settings refuse every `/yonetim/` route until TASK-027 Admin MFA exists. Admin sign-in is refused with the generic invalid-login message while the surface is closed. Release invitations stay closed under DEC-031; the issuing command is development-only.

Admins are created only by an operator management command that reads the password with hidden input. The service layer refuses self-suspension and suspension of the last active Admin. Reactivating an Admin is operator-only; the web pages reactivate ordinary Users.

The web pages do not issue invitations until mail delivery to the invited address exists, so an Admin never sees an invitation link. Invitations are issued by the operator command and create ordinary Users only.

**Single Admin, owner decision of 2026-12-08.** Only one Admin identity may exist, and the owner is that Admin. The owner's personal finances use a separate ordinary User. `create_admin` refuses when any staff or superuser identity exists, active or not; this is enforced in the service, without a database constraint. The only Admin cannot be suspended, so the suspended-Admin reactivation gap does not arise.

**Admin password recovery, owner direction of 2026-12-08.** Password reset by email over SMTP is the target for every identity, including the Admin. Real SMTP stays gated by OQ-009 and TASK-033/020, and the Admin address must be verified first, because `create_admin` leaves it unverified and reset mail goes only to verified addresses. Until then the host operator recovers a password with Django's `changepassword` command. That is host-operator authority outside the application, not an Admin capability. MFA, lost-factor recovery and Admin address verification stay with OQ-010 (TASK-027/033).

## DEC-033 Task release versioning

- **Status** — Accepted owner decisions, 2026-12-08.
- **Approval and scope** — The owner requested Semantic Versioning tags per completed task, approved the version mapping and `pyproject.toml` synchronization, and asked to record the rule in [Branch Workflow](../BRANCH.md#versions-and-tags).
- **Related records** — [Branch Workflow](../BRANCH.md#versions-and-tags) and [schedule](planning/PROJECT_SCHEDULE.md).

Each accepted task integrated into `main` releases the next minor version `v0.N.0`; fixes release patch versions; TASK-021 at M-007 releases `v1.0.0`. Retroactive annotated tags were pushed on 2026-12-08: `v0.1.0` at `743cbd3` (M-009 closure, covering TASK-001, TASK-022A, TASK-025A, TASK-004A1 and TASK-022B), `v0.2.0` TASK-023, `v0.3.0` TASK-024, `v0.4.0` TASK-025B and `v0.5.0` TASK-026. Planned versions follow the schedule order and are adjusted if the order changes. A version number grants no release, deployment or real-data authority.

## DEC-034 Admin MFA with WebAuthn

- **Status** — Accepted owner decisions, 2026-12-08, given when authorizing TASK-027 implementation. Resolves OQ-010 except Admin address verification (TASK-033).
- **Approval and scope** — The owner chose the second factor, lost-factor recovery, enrollment bootstrap and release opening for TASK-027, and approved the new dependency.
- **Related records** — [TASK-027](planning/BACKLOG.md), [OQ-010](#open-decisions-and-implementation-gates), [DEC-032](#dec-032-application-admin-boundary), [DEC-024](#current-approved-revision-decisions) and [DEC-030](#dec-030-django-only-release-image).

The Admin second factor is WebAuthn (security key or passkey). The owner approved the `webauthn==3.0.1` dependency (Duo Labs py_webauthn) and its transitive packages in the release dependency set. The Admin may register more than one key; a second key is recommended, not required.

A password alone never authenticates an Admin. The Admin session starts only after a successful WebAuthn assertion. No `/yonetim/` operation is reachable before it.

First enrollment needs the password and a single-use enrollment code. The operator commands `create_admin` and `reset_admin_mfa` print the code; it expires after 15 minutes and is stored only as a digest.

Lost-factor recovery is operator-only. The host operator runs `reset_admin_mfa`, which removes the Admin's keys, ends every Admin session and issues a new enrollment code. Recovery grants no financial access. There are no backup codes.

The release settings open the `/yonetim/` surface under this MFA, superseding DEC-032's "release refuses every `/yonetim/` route until TASK-027". The WebAuthn relying-party ID and origin come from configuration. Release startup fails when they are unset. Under DEC-024 the release origin is the HTTPS Cloudflare Tunnel hostname. Keys are bound to that hostname. The prototype uses `localhost`. Real users and sensitive data still wait for M-007.

## DEC-035 ARM64 container test job

- **Status** — Accepted owner decisions, 2026-12-08, given when authorizing TASK-035.
- **Approval and scope** — The owner asked for Docker-based testing for the ARM64 images and a second CI workflow for it, and approved the task, its records and feature commit and push.
- **Related records** — [TASK-035](planning/BACKLOG.md), [TASK-023](planning/BACKLOG.md), [DEC-024](#current-approved-revision-decisions), [DEC-030](#dec-030-django-only-release-image) and the [TASK-035 review](testing/TASK-035_REVIEW.md).

`docker/test.Dockerfile` is a test image only, based on `python:3.14.8-slim-trixie` pinned by its multi-arch index digest. It installs `requirements.lock` from binary wheels only and runs the same checks as the CI test job, with no network at run time; the version stays in sync with `.python-version`. The run script adds only `-p no:cacheprovider`, because the source tree is read-only for the test user. The `ARM64 container` workflow builds and runs it on GitHub's native `ubuntu-24.04-arm` runner, so no emulation is involved. The hosted runner uses 4K pages and a newer CPU than the Pi 5. It shows aarch64 wheel, install and test compatibility, not Pi 5 runtime compatibility (16K pages, Cortex-A76), which stays with TASK-024/TASK-020 on-device evidence. The release image, Compose, the PostgreSQL service and deployment stay with TASK-020 under DEC-030. Local ARM64 emulation through QEMU is an optional host step for the owner; agents do not install it.

## DEC-036 MVP content decisions

- **Status** — Accepted owner decisions, 2026-12-08, from the MVP question-and-answer session.
- **Approval and scope** — The owner decided MVP screens, assets, recording, planning, reports, sessions and backup direction, approved the SRS, Decision Log and agent-instruction updates, and asked to keep them in [MVP content](mvp/MVP.md).
- **Related records** — [MVP content](mvp/MVP.md), [SRS](requirements/SRS.md), [TASK-036](planning/BACKLOG.md), [TASK-037](planning/BACKLOG.md), [DEC-020](#current-approved-revision-decisions) and [DEC-022](#current-approved-revision-decisions).

The MVP asset types are TL cash and deposits, USD, EUR and gold. Gold is entered in grams by default, with optional çeyrek, yarım and tam units that ask for the karat, each with its own dated manual price. Stocks, funds, other currencies and precious metals move after the MVP, where they become options with API-fetched prices. This narrows FR-004 and the stock and fund portions of DEC-020. Prices stay manual and dated in the MVP. The reporting currency is chosen per user with TRY as the default.

The dashboard centers on a donut chart of total wealth, sliced by asset type by default or by account at the user's choice, with an account-creation action below it. The interface is mobile first. History points come from every update and every month end. Balance updates, goals, the optional profile, saved monthly reports and generic reminder emails stay in the MVP.

OQ-002 defaults are accepted. OQ-003 is decided for price freshness only: 7 days. OQ-006 is decided as daily encrypted off-device backups kept 30 days with monthly restore rehearsal and a one-day recovery point; the recovery time objective stays open. A remembered User session requires the password again after 30 days without use and ends at sign-out; an Admin session ends when the browser closes.

Estimates in the DEC-025 baseline are not recalculated here. Tasks narrowed by this decision record their reduced scope when prepared.

## DEC-037 UI/UX design skill

- **Status** — Accepted owner policy decision, 2026-12-08.
- **Approval and scope** — The owner required the ui-ux-pro-max skill for UI/UX design work and asked to record the rule in [Agent instructions](../AGENTS.md).
- **Related records** — [Tool Policy](agents/TOOL_POLICY.md#optional-workflows), [TASK-037](planning/BACKLOG.md) and [MVP content](mvp/MVP.md).

Agents that design, review or restyle the Django interface use the ui-ux-pro-max skill when their client provides it. A client without the skill follows the recorded design decisions and reports that the skill was unavailable. The skill's output is design guidance; licensing, security, accessibility, server-rendered architecture and the asset rules of the selected design decision still govern.

## DEC-038 Selected UI design direction

- **Status** — Accepted owner decision, 2026-12-09. The User layout and the distribution colours are superseded in part by [DEC-054](#dec-054-main-screen-as-the-hub).
- **Approval and scope** — In TASK-037 (issue #41) the owner reviewed three Tabler-based static mockup directions. The owner chose direction A (calm mobile-banking layout) recoloured with direction B's black dark palette and accepted the dashed outer arc for unknown values. This decision covers the visual direction only; porting the templates follows in later tasks prepared on owner direction.
- **Related records** — [TASK-037](planning/BACKLOG.md), [TASK-037 review](testing/TASK-037_REVIEW.md), [MVP content](mvp/MVP.md), [DEC-023](#current-approved-revision-decisions), [DEC-027](#dec-027-bilingual-django-interface), [DEC-036](#dec-036-mvp-content-decisions) and [DEC-037](#dec-037-uiux-design-skill).

**Libraries.** `@tabler/core` 1.8.2 (MIT; `tabler.min.css` and `tabler.min.js` only) and Chart.js 4.6.3 (MIT; UMD build). Both are vendored with their license files under the Django `static/` tree. No CDN, no external fonts, no Node build step and no ApexCharts.

**Layout.** Mobile first: below 992 px a single column with a bottom navigation bar; from 992 px a Tabler vertical sidebar. The User shell holds Genel Bakış, Hesaplar and Hesap ekle. The Admin shell under `/yonetim/` is separate, holds only member, invitation, health and sign-out items and shows no financial figures. Cards use a 22 px radius (14 px for inner elements), pill buttons and a soft shadow; the desktop content column is centred. The dashboard centres a large donut (76 % cutout) with the known total in the reporting currency in its middle, the type/account toggle above it and **Hesap oluştur** below it; the history line chart, goal cards with progress bars, the stale-price badge and table alternatives for both charts follow.

**Themes and tokens.** Dark is the default; a stored user choice overrides it and the toggle switches to light. Text pairs meet WCAG AA (at least 4.5:1) and graphics at least 3:1 in both themes.

| Token | Light | Dark |
|---|---|---|
| Background / surface / surface-2 | `#F1F6F7` / `#FFFFFF` / `#E8F0F2` | `#0A0E13` / `#121922` / `#1A232E` |
| Text / muted | `#17262E` / `#4B5C66` | `#E6EDF3` / `#9AA9B7` |
| Border / input border | `#DCE6E9` / `#7C8D96` | `#243040` / `#5A6C80` |
| Primary / hover / on-primary | `#0B6E6E` / `#095858` / `#FFFFFF` | `#3CC4B7` / `#63D6CB` / `#04201E` |
| Primary text | `#0B6E6E` | `#5FD6CB` |
| Focus ring | `#0B3FBF` | `#8CB4FF` |
| Warning background / text | `#FFF3CD` / `#6B4A00` | `#3A2E0A` / `#FFD866` |
| Chart series 1–6 | `#0B6E6E #2F6FD8 #7B4FB0 #B7791F #C2547A #4C8F3A` | `#3CC4B7 #7BA5FF #BB9DF2 #F0C14B #F28DB0 #8BD073` |
| Unknown value | `#78868F` | `#7C8A92` |
| Progress track (decorative) | `#DCE6E9` | `#243040` |

The progress track is below 3:1 against the surface in both themes (1.27 light, 1.32 dark). It is accepted as decorative because the fill reaches 4.77 and 6.22 against the track and every bar prints its amount and percentage.

**Typography and spacing.** System font stack (`system-ui, -apple-system, Segoe UI, Roboto, Helvetica Neue, Arial`), 16 px body, tabular numerals for amounts, Tabler/Bootstrap spacing scale. Touch targets are at least 44 px; focus rings are 3 px and visible.

**Charts.** Chart data is serialized server-side with `json_script` and is presentation-only under BR-011. The donut draws known values only, so arcs equal the printed shares. An unknown or unpriced value never becomes a slice: it is shown as a dashed grey outer arc labelled **Değer bilinmiyor — boyut temsilidir** and as a "değer bilinmiyor" table row (FR-014). The history chart uses a time-proportional axis and leaves gaps where no record exists (FR-015). Each chart has an `aria-label` summary and a table alternative.

**Open items.** The rounding rule for displayed shares (which may sum to 100.1 %) is not covered by OQ-002 and is escalated when the distribution is implemented. The static mockups stay outside the repository.

## DEC-039 Design port tasks in the baseline

- **Status** — Accepted owner planning decision, 2026-12-09.
- **Approval and scope** — After accepting TASK-002, the owner approved two tasks that port the [DEC-038](#dec-038-selected-ui-design-direction) design to the Django templates. The owner scheduled them before TASK-003, added their hours to the baseline and chose minor release versions.
- **Related records** — [DEC-025](#current-approved-revision-decisions), [DEC-033](#dec-033-task-release-versioning), [DEC-038](#dec-038-selected-ui-design-direction), [Backlog](planning/BACKLOG.md), [WBS](planning/WBS.md) and [Project Schedule](planning/PROJECT_SCHEDULE.md).

TASK-039 (Tabler foundation, User and Admin shells, sign-in and Admin pages) and TASK-040 (Genel Bakış, Hesaplar and the account form) are estimated at 6 h each. The baseline grows from 264 h to 276 h, or 34.5 weeks at 8 h/week. Cumulative positions after TASK-002 move by 12 h: M-001 118, M-001A 140, M-002 146, M-003 154, M-004 180, M-008 216 and M-007 276. M-009 is unchanged. The 224–336 h uncertainty range is not re-estimated.

Under DEC-033 the tasks release `v0.9.0` and `v0.10.0`. Later planned minor versions move by two; TASK-021 stays `v1.0.0`. Vendoring Tabler 1.8.2 and Chart.js 4.6.3 is part of the TASK-039 and TASK-040 scope and still requires each task's implementation authorization. Other DEC-025 terms remain in force.

## DEC-040 Account money flow and recurring flows

- **Status** — Accepted owner product and planning decision, 2026-12-10. Implementation pending. [DEC-041](#dec-041-automatic-recurring-flows-and-notifications) supersedes the confirmed recurring option and the later hours, milestones and versions.
- **Approval and scope** — After accepting TASK-040, the owner asked for a per-account page with its own money flow, adding money inside an account, and recurring weekly or monthly flows. The owner approved the confirmed recurring option, two new tasks, their order and the resulting document, issue and project changes. Each task still requires implementation authorization.
- **Related records** — [DEC-020](#current-approved-revision-decisions), [DEC-033](#dec-033-task-release-versioning), [DEC-036](#dec-036-mvp-content-decisions), [DEC-039](#dec-039-design-port-tasks-in-the-baseline), [FR-052, FR-053, BR-025 and BR-026](requirements/SRS.md), [Data Model](design/DATA_MODEL.md), [Backlog](planning/BACKLOG.md) and [Project Schedule](planning/PROJECT_SCHEDULE.md).

Opening an account shows only that account's money flow. Adding or withdrawing money is a shortcut for a balance update: the server saves a new balance observation and the movement that explains it together. This keeps DEC-020 and BR-017: entry of every transaction stays optional and deferred, and a movement never adds to a balance by itself. The first version covers cash in the reporting currency and records on the current date.

A recurring flow is a weekly or monthly inflow or outflow. When one is due, the account page asks the owner, who confirms or skips it. Nothing changes a balance without that confirmation. Automatic posting was the alternative. It was not chosen because a late payment would make the balance wrong and it would depend on the TASK-032 scheduler. This promotes only the recurring part of FUT-004; AI categorization stays deferred.

TASK-041 (account page, add and withdraw) and TASK-042 (recurring flows) are estimated at 8 h each, so the baseline grows from 276 h to 292 h, or 36.5 weeks at 8 h/week. TASK-028, TASK-041 and TASK-042 move ahead of TASK-008A. Cumulative positions become M-001 118, M-002 146, M-001A 162, M-003 170, M-004 196, M-008 232 and M-007 292. M-009 is unchanged. M-002 now precedes M-001A, so basic recovery arrives later; data stays synthetic until M-007. The 224–336 h uncertainty range is not re-estimated.

Under DEC-033 the planned releases are TASK-028 `v0.14.0`, TASK-041 `v0.15.0` and TASK-042 `v0.16.0`. Other later planned minor versions follow the new order, ending with TASK-020 `v0.30.0`; TASK-021 stays `v1.0.0`. Other DEC-025 and DEC-039 terms remain in force.

## DEC-041 Automatic recurring flows and notifications

- **Status** — Accepted owner product and planning decision, 2026-12-10. Implementation pending.
- **Approval and scope** — The owner approved automatic posting and the TASK-043 estimate and order. The owner rejected the DEC-040 confirmation step and asked to add notifications for recurring flows and, later, for stock and currency management. Each task still requires implementation authorization.
- **Related records** — [DEC-040](#dec-040-account-money-flow-and-recurring-flows), [FR-053, FR-054 and BR-026](requirements/SRS.md), [Data Model](design/DATA_MODEL.md), [Backlog](planning/BACKLOG.md) and [Project Schedule](planning/PROJECT_SCHEDULE.md).

A recurring flow is posted automatically on its due date. No scheduler is needed: the application posts every due occurrence before it shows or uses a balance. An automatic entry is labelled, can be undone, and does not count as the owner reviewing the balance. The owner accepts that a late payment makes the recorded balance wrong until the entry is undone.

TASK-043 adds in-app notifications, first for recurring flows. Stock and currency notifications wait for those features. Email and push notifications are not included. Its estimate is 6 h, so the baseline grows from 292 h to 298 h, or 37.25 weeks at 8 h/week. It follows TASK-042 and releases `v0.17.0`; later planned minor versions move by one, ending with TASK-020 `v0.31.0`. Cumulative positions become M-002 152, M-001A 168, M-003 176, M-004 202, M-008 238 and M-007 298. The uncertainty range is not re-estimated.

## DEC-042 PostgreSQL driver, update replay rule and test setup

- **Status** — Accepted owner technical decision, 2026-12-10, relayed by the orchestrating session. Implemented under TASK-003 and accepted in `v0.11.0`.
- **Approval and scope** — The owner approved psycopg 3.3.10 with psycopg-binary 3.3.10, the OQ-007 rule below for TASK-003, and the test setup below.
- **Related records** — OQ-007, [Data Model](design/DATA_MODEL.md), [TASK-003 review](testing/TASK-003_REVIEW.md).

OQ-007 rule: a submission is one `UpdateBatch` with a unique (owner, key) and an immutable canonical fingerprint. A write locks the affected account rows in primary-key order, then checks replay, then ownership and expected versions, then writes observations, bumps versions and the batch in one transaction. The same intent returns the stored result; the same key with another payload is rejected; a rolled-back key is not consumed. A correction supersedes the current chain tip of its date and carries a reason. Equal-valued new updates are not deduplicated.

Test setup: real PostgreSQL 17 (digest-pinned image) from `FINANCE_TRACKER_TEST_POSTGRES_*`, disposable databases only. Without them the tests skip; `FINANCE_TRACKER_REQUIRE_POSTGRES=1` turns that into a failure and CI sets it. The ARM64 job runs without network, so it skips them.

## DEC-043 Security scans in CI

- **Status** — Accepted owner decision, 2026-12-10.
- **Approval and scope** — The owner asked to add CodeQL and pip-audit to the CI workflow. SonarQube and Dependabot are not included.
- **Related records** — FR-046, [Security policy](../SECURITY.md).

The CI workflow gains two jobs. `dependency-audit` runs a pinned pip-audit against `requirements.lock` and fails on a known vulnerability. `codeql` analyses the Python, JavaScript and workflow sources, excluding vendored files, and publishes results to the repository's Security tab; an alert there does not fail the run. Only the `codeql` job may write security events. Scans run on push, pull request and manual start, so a vulnerability published between pushes is found at the next run.

## DEC-044 Holdings scope and gold karats

- **Status** — Accepted owner decision, 2026-12-13, relayed by the orchestrating session. Implemented under TASK-004A2 and accepted in `v0.12.0`.
- **Approval and scope** — TASK-004A2 delivers the observation service and a small account update form; the account page and money in/out stay in TASK-041. All MVP assets are included: TRY, USD and EUR currency assets and gold by gram or as çeyrek, yarım and tam coins. A second account kind, `investment`, is added next to `savings`. The estimate is revised from 2 h to 8 h.
- **Related records** — FR-003, FR-004, FR-037, FR-049, BR-002, [Backlog](planning/BACKLOG.md), [TASK-004A2 review](testing/TASK-004A2_REVIEW.md).

Çeyrek, yarım and tam require a karat from the closed set 14, 18, 22 and 24; the form default is 22. Gram gold has no karat. A currency asset in the reporting currency is rejected because that amount is cash. A holding of zero closes the position. Until prices exist, an account with a nonzero holding makes the recorded total incomplete; its cash stays in the chart.

The owner approved the re-estimate on 2026-12-13. The baseline grows from 298 h to 304 h, or 38 weeks at 8 h/week. Cumulative positions become M-002 158, M-001A 174, M-003 182, M-004 208, M-008 244 and M-007 304; the later Gemini package ends at 328 h. The uncertainty range is not re-estimated.

OQ-002: a referenced asset's kind, currency, unit and karat cannot change, so later edits cannot reinterpret recorded quantities (a PostgreSQL trigger refuses the change; on SQLite no code path edits assets, because the fields are `editable=False` and no service changes them). OQ-007: the DEC-042 rule also covers holdings. One submission saves its cash and holding observations in one batch, the fingerprint includes the holdings, and a correction needs a reason; one reason in a submission covers every correction it makes (per account, asset and date). Assets are resolved or created before the account row locks, inside the same transaction; this is safe because creation is idempotent and runs in sorted order. Movement annotations in TASK-028 still need their own review.

## DEC-045 Account archive, lifecycle replay and holding add mode

- **Status**: Accepted owner decision, 2026-12-20. Implemented under TASK-004B and accepted in `v0.13.0`.
- **Approval and scope**: During planning the owner chose a reversible archive, history on the update page, and no asset rename or archive. During review the owner chose a per-row "Üstüne ekle" / "Yeni toplam" choice. The owner approved this record after acceptance.
- **Related records**: FR-003, FR-004, FR-049, BR-002, BR-016, [DEC-042](#dec-042-postgresql-driver-update-replay-rule-and-test-setup), [DEC-044](#dec-044-holdings-scope-and-gold-karats), [Backlog](planning/BACKLOG.md), [TASK-004B review](testing/TASK-004B_REVIEW.md).

**Archive.** Archive can be undone. An archived account leaves the current list, the total and the chart. It refuses observation updates and renames, keeps its history, and keeps its name reserved under the per-owner unique key. It stays listed under Arşiv with "Arşivden çıkar".

**Rename and archive.** Both are version-checked writes with no submission key. A stale request succeeds without a second write if the state it asks for already holds: the same cleaned name, or the same archived flag. Any other stale request fails. Assets get no name, rename or archive; the DEC-044 identity lock is the FR-004 rule.

**Holding mode.** Each holding row is either "Üstüne ekle" (add, the default) or "Yeni toplam" (set).
- **Add.** The stored total is the active chain tip on or before the effective date plus the entered amount. The server reads the tip after the account row lock and adds in exact Decimal, and the result must pass the quantity limits.
- **A later observation exists.** Add is refused and nothing is written.
- **The date already has an observation.** Add supersedes it with the automatic reason "Ekleme (+amount label)", unless the user gives a reason.
- **Replay.** The DEC-042 fingerprint records the intent: a "+" marker on add amounts. An identical resubmission replays without adding twice. Fingerprints for cash-only and set submissions keep their shape.

## DEC-046 Gemini development agents via agy

- **Status** — Accepted owner decision, 2026-12-20.
- **Approval and scope** — The owner asked for one standing pipeline in which a Claude session orchestrates and Gemini models run through the `agy` CLI implement and review. The owner left the model pairing to the orchestrator, based on the task's risk. This decision covers development agents only; the in-app Gemini feature (FR-024, CMP-007) is unchanged.
- **Related records** — [Agent instructions](../AGENTS.md#gemini-development-agents-agy), [Delegation](agents/DELEGATION.md#gemini-agents-via-agy), [Tool policy](agents/TOOL_POLICY.md#optional-workflows), [Review checklist](agents/REVIEW.md), [DEC-037](#dec-037-uiux-design-skill).

The Claude orchestrator prepares each task, briefs a Gemini implementer (`gemini-4-neon-high` or `gemini-4-hydrogen-high`), then briefs a Gemini reviewer in a fresh read-only run. It checks every finding against source, sends accepted fixes back, and has the fixes reviewed again. Work in the AI review list for independent review gets a reviewer from the other model; lower-risk work may reuse the model but never the conversation. Gemini agents edit only assigned paths in the task worktree and never commit, push, change branches or install anything. Only the orchestrator stages and commits, after owner approval, and the owner keeps the Human Review Gate. Per-run agy settings files in `docs/agents/agy/` enforce these limits: the implementer runs in the terminal sandbox with Git writes, installs, network tools and `.env` access denied, and the reviewer cannot write files and may run only listed read commands. On the owner's machine, agy trusts only `~/Masaüstü` and `/tmp`, not the whole home directory.

Using agy sends repository content to Google. Briefs, prompts and outputs carry only repository content and synthetic data, never `.env` values, credentials or real financial data. An earlier shared brief folder exposed a test database password, which was rotated; any credential that reaches an agent is rotated. All Claude and Gemini agents use superpowers, graphify, ponytail and, for UI work, ui-ux-pro-max where the client provides them; caveman stays for chat.

## DEC-047 Movement annotations, money-flow correction and owner timezone

- **Status** — Accepted owner decision, 2026-12-20, made during preparation of TASK-028, TASK-041 and TASK-042. Implementation pending. Partly superseded by [DEC-048](#dec-048-single-unit-accounts-and-optional-first-run-setup): the update-page movement section and the reporting-currency-only movement amount.
- **Approval and scope** — The owner chose the recommended option for each of the four preparation questions below. Each task still keeps its own Human Review Gate.
- **Related records** — OQ-007, [DEC-042](#dec-042-postgresql-driver-update-replay-rule-and-test-setup), [DEC-044](#dec-044-holdings-scope-and-gold-karats), [DEC-040](#dec-040-account-money-flow-and-recurring-flows), [DEC-041](#dec-041-automatic-recurring-flows-and-notifications), FR-038, FR-052, FR-053, BR-017, BR-023, BR-025, BR-026, [Data Model](design/DATA_MODEL.md), [Backlog](planning/BACKLOG.md).

**Movement annotations (OQ-007, TASK-028).** A submission carries at most one movement per account. The amount is positive, in reporting-currency minor units, and is effective on the date of the observation it explains, so a movement needs a cash value in the same change. The kinds are contribution, withdrawal, and an incoming or outgoing transfer. A transfer names another account of the same owner that is not archived; only the annotated account's version changes. A movement never adds to a balance. It is saved in the observation's batch, and the DEC-042 fingerprint includes it only when present, so stored fingerprints of earlier submissions keep replaying. A correction that supersedes a same-date observation withdraws the movements saved with the superseded rows, so the corrected date is never counted twice.

**Where it is entered (TASK-028).** The existing update page gains an optional "Değişikliğin kaynağı" group. Leaving it at "Belirtme" keeps the update unclassified. Attribution stays unknown until TASK-010 adds snapshots and interval confirmations.

**Correcting a money-flow entry (TASK-041).** A mistaken **Para ekle** or **Para çek** entry is corrected with **Geri al**. Undo marks the movement withdrawn and saves a new observation of the current balance without the amount, effective today. It is a version-checked write that happens at most once and is rejected when the result would be negative. TASK-042 reuses the same undo for automatic entries under BR-026.

**Owner timezone (TASK-041).** `UserSettings` gains a timezone, defaulting to `Europe/Istanbul`, with no picker yet. "Today" for BR-025 and BR-026, and the future-date check of balance updates, use the owner's local date through `finance_rules.local_date` instead of the UTC date.

## DEC-048 Single-unit accounts and optional first-run setup

- **Status** — Accepted owner decision, 2026-12-20, made at the TASK-028 Human Review Gate. Implementation pending in TASK-028, TASK-044 and TASK-041.
- **Approval and scope** — While reviewing TASK-028 on localhost, the owner found the manual "Değişikliğin kaynağı" section and the mixed-holding update page confusing. The owner chose single-unit accounts, removal of the update page, money flow in each account's own unit, a skippable first-run step with the reporting currency defaulting to USD, and labels without a repeated currency suffix. The owner approved the resulting plan, the new TASK-044 and the requirement changes below, and asked for the rule to be recorded so that it does not recur.
- **Related records** — Supersedes parts of [DEC-040](#dec-040-account-money-flow-and-recurring-flows), [DEC-044](#dec-044-holdings-scope-and-gold-karats), [DEC-045](#dec-045-account-archive-lifecycle-replay-and-holding-add-mode) and [DEC-047](#dec-047-movement-annotations-money-flow-correction-and-owner-timezone). FR-003, FR-004, FR-037, FR-038, FR-049, FR-052, BR-017, BR-025, [Data Model](design/DATA_MODEL.md), [MVP content](mvp/MVP.md), [Backlog](planning/BACKLOG.md), [Project Schedule](planning/PROJECT_SCHEDULE.md).

**Accounts.** Every account holds exactly one unit, chosen when it is opened and never changed: TRY, USD, EUR or gram gold. An account in the reporting currency records cash observations; any other account records holding observations of its single asset. Çeyrek, yarım and tam coins, karats and mixed holdings in one account are no longer offered. Existing synthetic rows are not migrated, because prototype data is disposable under TASK-003.

**Changing a balance.** At the TASK-044 review (2026-12-20) the owner asked for the balance form to go at once: TASK-044 removes the "Yeni bakiye" form, leaving that page with rename, archive and history, so a balance is entered only when an account is opened (the starting amount stays required). TASK-041's account page then takes over rename, archive and history and the page is removed. Afterwards a balance changes only through **Para ekle** and **Para çek** in the account's own unit, and a mistaken entry is corrected with **Geri al** (DEC-047). FR-049 keeps earlier values and provenance, but revision with a typed reason no longer has a screen.

**Movements.** TASK-028 keeps the movement model and service without any screen of its own. A movement's amount is an exact decimal in the account's unit. Transfers link accounts of the same unit. Only movements in the reporting currency count towards net contributions; any other movement makes attribution unknown until prices exist (TASK-008A).

**First run.** On first sign-in a new user sees a skippable step to choose the reporting currency (USD by default; it locks after the first financial record, as before) and to add starting accounts with their amounts. It is shown once. Labels no longer repeat the currency in every field.

**Superseded.** DEC-044: coins, karats and several assets in one account. DEC-045: the "Üstüne ekle / Yeni toplam" holding mode in the UI. DEC-047: the update-page movement section and the reporting-currency-only movement amount; its Geri al and owner-timezone parts stay. DEC-040 and BR-025: money flow only for reporting-currency cash.

**Plan.** New TASK-044 (8 h) follows TASK-028. The baseline grows from 304 h to 312 h, or 39 weeks at 8 h/week. Cumulative positions become M-002 166, M-001A 182, M-003 190, M-004 216, M-008 252 and M-007 312; the later Gemini package ends at 336 h. Under DEC-033 TASK-028 releases `v0.14.0`, TASK-044 `v0.15.0`, TASK-041 `v0.16.0`, TASK-042 `v0.17.0`, TASK-043 `v0.18.0` and later minor versions move by one, ending with TASK-020 `v0.32.0`; TASK-021 stays `v1.0.0`. Until TASK-008A, accounts outside the reporting currency appear as unknown in the Overview total.

## DEC-049 Recurring flow, notification and price preparation choices

- **Status** — Accepted owner decision, 2026-12-21, made during joint preparation of TASK-042, TASK-043 and TASK-008A. Implementation pending.
- **Approval and scope** — The owner asked for the three tasks in order with one Human Review Gate at the end, chose the recommended option for each of the four questions below and approved the resulting plan. Merge, push, tags and cleanup still need their own authorization.
- **Related records** — [DEC-036](#dec-036-mvp-content-decisions), [DEC-038](#dec-038-selected-ui-design-direction), [DEC-041](#dec-041-automatic-recurring-flows-and-notifications), [DEC-046](#dec-046-gemini-development-agents-via-agy), [DEC-048](#dec-048-single-unit-accounts-and-optional-first-run-setup), FR-005, FR-053, FR-054, BR-013, BR-026, [Data Model](design/DATA_MODEL.md), [Backlog](planning/BACKLOG.md).

**One review for three tasks.** For these three tasks only, the orchestrator may create the task branches and worktrees, each based on the previous task, and stage and commit locally on them before the owner's review. This is a one-time exception to step 4 of the [Branch Workflow](../BRANCH.md#worktree-and-review-sequence). Independent technical review of each task is unchanged.

**Archived accounts (TASK-042).** A recurring flow resumes after its account leaves the archive. Dates that fell while the account was archived are not posted; the first due date is later than the local date of leaving the archive.

**Frozen occurrences (TASK-042).** Each resolved due date keeps the flow's name, direction and amount as they were, so a later edit does not change what earlier entries and notifications say. The flow form offers one list of weekdays and month days 1–28.

**Notifications (TASK-043).** Notifications become a fourth item of the User navigation, next to the three named in DEC-038.

**Prices (TASK-008A).** Prices are entered on a separate **Fiyatlar** page, one per unit and shared by every account in that unit. Genel Bakış, Hesaplar and the affected account pages link to it; the navigation does not. A second price for the same unit and date replaces the first without asking for a reason. The earlier price is kept, with the automatic reason "Fiyat düzeltmesi".

## DEC-050 Temporary audit exception for Pillow

- **Status** — Accepted owner decision, 2026-12-22. Temporary.
- **Approval and scope** — The owner approved one exception in the `dependency-audit` job for `CVE-2026-137940` only. Every other known vulnerability still fails the job.
- **Related records** — [DEC-043](#dec-043-security-scans-in-ci), [CI workflow](../.github/workflows/ci.yml).

The advisory was found by the first `main` run of TASK-042. An integer divide or modulo in Pillow's ImageMath can crash the process on a crafted image. Pillow 13.0.0 was the newest release on that date and no fixed one existed. Pillow is installed only as a dependency of Streamlit; the source under `src` imports neither Pillow nor any image function, and the Django application does not use it.

Remove the exception when a fixed Pillow release is available and locked, or when Streamlit leaves the lock. Until then the audit does not report this vulnerability, so review it again before any code processes images.

**Tags of the joint release.** The run for the TASK-042 merge stays failed for this reason alone. TASK-043 and TASK-008A were merged locally before the exception and pushed together with it, so their merge commits have no `main` run of their own. The tags `v0.17.0`, `v0.18.0` and `v0.19.0` point to the merge commits and were created after the CI and ARM64 container workflows passed on `d489da1`, the commit that adds this exception. Pushing the tags started runs on the merge commits, whose workflow lacks the exception; `dependency-audit` fails there for the same advisory.

## DEC-051 Recovery, distribution and history preparation choices

- **Status** — Accepted owner decision, 2026-12-22, made during joint preparation of TASK-007A, TASK-008B and TASK-010. Implementation pending.
- **Approval and scope** — The owner asked for the next three Project tasks with Claude subagents and one Human Review Gate at the end, answered the preparation questions below and approved the resulting plan. Push, merge, tags and cleanup still need their own authorization.
- **Related records** — [DEC-036](#dec-036-mvp-content-decisions), [DEC-046](#dec-046-gemini-development-agents-via-agy), [DEC-049](#dec-049-recurring-flow-notification-and-price-preparation-choices), OQ-006, FR-014, FR-015, FR-029, FR-030, FR-039, FR-044, BR-018, BR-019, [Backlog](planning/BACKLOG.md).

**One review for three tasks, Claude subagents.** For these three tasks only, the orchestrator may create the task branches and one worktree, each branch based on the previous task, and stage and commit locally before the owner's review. Claude subagents implement and a separate Claude subagent that did not write the change reviews read-only, instead of the Gemini agents of DEC-046. The limits stay the same: only the orchestrator commits, and no agent pushes, installs or leaves its assigned paths.

**Recovery (TASK-007A, OQ-006).** Backups are encrypted from the start with `gpg` (AES-256, passphrase). The daily schedule, the off-device copy and the 30-day retention are set up with the deployment in TASK-020. The recovery time objective stays open.

**Distribution (TASK-008B).** Genel Bakış groups by asset type by default. The choice of grouping by account is part of the page address and is not saved.

**History (TASK-010).** A point is dated on the day it describes, not the day it was generated; the generation time is recorded separately. After a period without visits, points appear for each day with a recorded balance and for each month end, using only records effective by that day. Nothing is created before the first point, and a saved point of an earlier day never changes. The line chart sits under the donut on Genel Bakış, and a separate **Geçmiş** page holds the table and the comparison of two dates. The navigation keeps four items.

## DEC-052 Fetched prices in the MVP

- **Status** — Accepted owner decision, 2026-12-22, made during preparation of TASK-010. Implementation pending.
- **Approval and scope** — The owner asked for current API prices inside TASK-010, chose the provider, the refresh interval and the priority below, and approved the requirement, security and baseline changes with the plan.
- **Related records** — Amends the manual-price rule of [DEC-036](#dec-036-mvp-content-decisions) and the correction reason of [DEC-049](#dec-049-recurring-flow-notification-and-price-preparation-choices). FR-005, FR-055, BR-013, BR-017, BR-025, BR-027, [Security](../SECURITY.md), [MVP content](mvp/MVP.md), [Data Model](design/DATA_MODEL.md), [Project Schedule](planning/PROJECT_SCHEDULE.md).

**Provider.** Prices of USD, EUR, TRY and gold come from the public Frankfurter service, without a key. A request carries only the two currency codes and the dates. Gold per gram is the troy-ounce rate divided by 31.1034768, so it is a reference value and not a jeweller's price. The service has no availability guarantee. Only assets the MVP already offers are fetched; stocks, funds and other assets stay later work.

**Refresh.** Opening a page fetches prices when the last attempt is older than 30 minutes, and **Şimdi güncelle** asks at once. A row is saved only when the price changed. The owner considers 30 minutes a temporary value for the MVP; review it when TASK-032 adds a scheduler. Nothing is fetched while the application is not used.

**Priority.** For the same date a fetched price replaces a manual one, which stays in the price history. A date that has a fetched price takes no manual price. Manual entry remains for dates without a fetched price and while the provider is off or unreachable.

**Independence.** The provider is off unless the operator turns it on. Calculations use only saved prices, so a slow or failed request leaves the page working and changes no figure. Tests use a fake.

**Contributions in another unit.** A movement outside the reporting currency counts at the saved price in effect on its date. Without one, or with one older than 7 days on that date, attribution is unknown.

**Plan.** TASK-010 grows from 6 h to 14 h and the baseline from 312 h to 320 h, or 40 weeks at 8 h/week. Cumulative positions become M-003 198, M-004 224, M-008 260 and M-007 320; the later Gemini package ends at 344 h. Versions do not move.

## DEC-053 Goal placement, archived links and joint review

- **Status** — Accepted owner decision, 2026-12-22, made during joint preparation of TASK-011, TASK-029 and TASK-013. Implementation pending.
- **Approval and scope** — The owner asked for the next three Project tasks with Claude subagents and one Human Review Gate at the end, answered the preparation questions below and approved the resulting plan. Push, merge, tags and cleanup still need their own authorization.
- **Related records** — [DEC-022](#current-approved-revision-decisions), [DEC-038](#dec-038-selected-ui-design-direction), [DEC-046](#dec-046-gemini-development-agents-via-agy), [DEC-049](#dec-049-recurring-flow-notification-and-price-preparation-choices), [DEC-051](#dec-051-recovery-distribution-and-history-preparation-choices), FR-016, FR-018, FR-019, FR-048, BR-020, [Data Model](design/DATA_MODEL.md), [Backlog](planning/BACKLOG.md).

**One review for three tasks, Claude subagents.** For these three tasks and the test-speed change below only, the terms of the DEC-051 exception apply again: one worktree, stacked task branches, local stage and commit before the owner's review, Claude subagents as implementers and separate Claude subagents as read-only reviewers. Only the orchestrator commits, and no agent pushes, installs or leaves its assigned paths. The owner asked that the orchestrator and the subagents use the superpowers and ponytail skills.

**Placement (TASK-011).** Goal cards appear on Genel Bakış, which links to a separate **Hedefler** page. The navigation keeps four items.

**Goal rules (TASK-011).** A target is an amount in the reporting currency, which locks with the first account, so a goal needs an existing account. A past deadline is accepted and labelled overdue. Closing a goal is final.

**Archived accounts (TASK-029).** Archiving a linked account keeps its link, and the goal shows the account as not counted. Its value counts again when it leaves the archive. An archived account cannot be newly linked.

**Test time.** The CI test job may take 25 minutes instead of 15. The owner also asked for ways to make the suite faster without fewer tests or weaker content; a new development dependency needs separate approval.

## DEC-054 Main screen as the hub

- **Status** — Accepted owner decision, 2026-12-22, made after trying TASK-011, TASK-029 and TASK-013. Built in [TASK-045](testing/TASK-045_REVIEW.md); owner accepted 2026-12-23.
- **Approval and scope** — The owner could not see all charts at once on a computer, found the pages too plain and asked that every page be reachable from the main screen. From three drawn directions the owner chose **B: Ana ekran merkez**, saw it in dark, light, on an inner page and on a phone, and approved building it as TASK-045 (`v0.26.0`). Calculation, stored data and the database do not change, and there is no new dependency. Push, merge, tags and cleanup still need their own authorization.
- **Related records** — [DEC-036](#dec-036-mvp-content-decisions), [DEC-037](#dec-037-uiux-design-skill), [DEC-038](#dec-038-selected-ui-design-direction), [DEC-053](#dec-053-goal-placement-archived-links-and-joint-review), FR-014, FR-015, NFR-004, [MVP content](mvp/MVP.md), [Backlog](planning/BACKLOG.md).

**What it replaces.** For User pages: the DEC-038 desktop sidebar, centred column and large centred donut with the total inside it, and the DEC-053 rule that the navigation keeps four items. The type/account switch of DEC-036 goes, because both distributions are now visible together. The Admin shell keeps its layout and items. All other DEC-038 rules stay, including libraries, themes, contrast, touch targets and the dashed outer arc for unknown values.

**Main screen.** The page is called **Ana ekran**. A coloured band holds the total and the history line chart. Below it, cards lead to Hesaplar, Hedefler, Fiyatlar, Geçmiş and Bildirimler, each with a short live summary. Then come the distribution by asset type, the distribution by account and the goals, side by side. At 1600×900 and larger all of them are visible without scrolling. The account and goal cards show the first few entries and link to the full page.

**Other pages.** On a computer a top bar replaces the sidebar, with **Ana ekran** and the five sections, and each page opens with a band in its section colour. On a phone the bottom bar keeps Ana ekran, Hesaplar, Hesap ekle and Bildirimler, and the main screen leads to the rest.

**Colours.** Each asset type has one fixed colour that does not depend on its size or on which other types exist. Every pair was checked for colour-vision separation, because an owner may hold any combination. The dark Euro and dollar colours are in the band that also needs a printed name, so names and amounts always stand next to the colour. The drawings showed Euro in orange, which was too close to gold; it is purple instead.

| Token | Light | Dark |
|---|---|---|
| TL / USD / EUR / gold | `#0B8F78` / `#257DE0` / `#A838B0` / `#B87D00` | `#00A888` / `#338CED` / `#BE5CCB` / `#D28E05` |
| Hesaplar / Hedefler / Fiyatlar | `#0B6E6E` / `#2F6FD8` / `#9A6500` | `#3CC4B7` / `#7BA5FF` / `#F0C14B` |
| Geçmiş / Bildirimler | `#7B4FB0` / `#B03E68` | `#BB9DF2` / `#F28DB0` |
| Main band, same in both themes | `#0D4F50`, `#123A52`, `#1B2B4D` | `#0D4F50`, `#123A52`, `#1B2B4D` |

**Way of working.** For TASK-045 only, the DEC-053 terms apply again: a local branch stacked on the unreviewed goal branches, local stage and commit before the owner's review, and separate Claude subagents as implementers and read-only reviewers.

**Requirement and plan, decided by the owner on 2026-12-23.** FR-014 in the SRS now says that the main screen shows both distributions together. The 8 hours of TASK-045 join the baseline, which grows from 320 h to 328 h, or 41 weeks at 8 h/week. Cumulative positions become M-004 232, M-008 268 and M-007 328; the later Gemini package ends at 352 h. TASK-045 took `v0.26.0`, so later planned minor versions move by one.

## DEC-055 Profile review, owned export, monthly report and the sixth section

- **Status** — Accepted owner decision, 2026-12-23, made during joint preparation of TASK-030, TASK-007B and TASK-031. Built in [TASK-030](testing/TASK-030_REVIEW.md), [TASK-007B](testing/TASK-007B_REVIEW.md) and [TASK-031](testing/TASK-031_REVIEW.md); owner accepted 2026-12-23.
- **Approval and scope** — The owner asked for the next three Project tasks with Claude subagents and one Human Review Gate at the end, answered the preparation questions below and approved the resulting plan. On 2026-12-23 the owner also authorized the merge, the push, the three tags and closing the issues; cleanup still needs its own authorization.
- **Related records** — [DEC-036](#dec-036-mvp-content-decisions), [DEC-046](#dec-046-gemini-development-agents-via-agy), [DEC-051](#dec-051-recovery-distribution-and-history-preparation-choices), [DEC-053](#dec-053-goal-placement-archived-links-and-joint-review), [DEC-054](#dec-054-main-screen-as-the-hub), OQ-003, FR-029, FR-030, FR-031, FR-040, FR-043, FR-044, FR-050, BR-013, BR-019, BR-021, BR-022, [Data Model](design/DATA_MODEL.md), [MVP content](mvp/MVP.md), [Backlog](planning/BACKLOG.md).

**One review for three tasks, Claude subagents.** For these three tasks only, the terms of the DEC-053 exception apply again: one worktree, stacked task branches, local stage and commit before the owner's review, Claude subagents as implementers and separate Claude subagents as read-only reviewers. Only the orchestrator commits, and no agent pushes, installs or leaves its assigned paths. The owner asked that the orchestrator and the subagents use the superpowers and ponytail skills.

**Profile (TASK-030).** The estimates ask for a review when the last explicit review is more than 30 days old. This settles the profile part of OQ-003. The page opens from a **Profil** link next to the theme and sign-out buttons, for Users only. The amounts are in the reporting currency, so the profile needs an existing account, as goals do.

**Export (TASK-007B).** The download is on the Profil page: one ZIP with a CSV file per record type. It is a copy of the User's own records, not a backup, and cannot be restored.

**Monthly report (TASK-031).** Until TASK-032 adds the schedule, a report is made only when the User asks for it with a button, and only for the previous local calendar month. Making it again keeps the earlier revision and adds a new one. The month-end value is computed from the current records when the report is made, so a report exists although the history point of that day still waits for a price, and a new revision shows corrected records. The report links the saved point when there is one and says when the two were made from different records. Goals are shown as of the generation time.

**Owner's review, 2026-12-23.** During the joint review the owner decided three changes. The Profil page has no separate button to confirm unchanged estimates: saving the form, changed or not, is the explicit review of BR-021, and the 30-day reminder says so. The report shows its goals with the most complete one first and the others folded below it, and overdue goals come last. The report leaves out the profile estimates and their review date. The owner then authorized taking the profile out of the wording too: the FR-043 and TASK-031 acceptance criteria, US-031, the WBS entry of TASK-031 and the report paragraph of the target architecture. The snapshot rule of the data model follows them.

**Export choice, decided by the owner on 2026-12-23.** UC-016 keeps its choice of groups and period. TASK-007B is accepted with the complete ZIP only, and the choice becomes TASK-046. Its 4 hours are proposed and outside the 328-hour baseline until the owner confirms them.

**Tags of this batch.** Two fixes to TASK-007B and TASK-030 were committed on the TASK-031 branch: the total of a history day without a known value, and the profile page. So `v0.27.0`, `v0.28.0` and `v0.29.0` all mark the last of the three merges, and no tag marks a state with the wrong total.

**Sixth section.** **Raporlar** joins the five sections of DEC-054 on the main screen and in the top bar, after Geçmiş. On a phone the main screen shows its cards two by two. All other DEC-054 rules stay, including all charts visible without scrolling at 1600×900.

| Token | Light | Dark | Band |
|---|---|---|---|
| Raporlar | `#4B7318` | `#A3CF5F` | `#38560F` |

## DEC-056 Report schedule, reminder email and system verification

- **Status** — Accepted owner decision, 2026-12-23, made during joint preparation of TASK-032, TASK-033 and TASK-019. Built in [TASK-032](testing/TASK-032_REVIEW.md), [TASK-033](testing/TASK-033_REVIEW.md) and [TASK-019](testing/TASK-019_REVIEW.md); owner accepted 2026-12-24.
- **Approval and scope** — The owner asked for the next three Project tasks with Claude subagents and one Human Review Gate at the end, answered the preparation questions below and approved the resulting plan, including the edits of protected documents that these decisions need. On 2026-12-24 the owner also authorized the merge, the push, the three tags and closing the issues; live email, deployment and cleanup still need their own authorization.
- **Related records** — [DEC-012](#historical-decisions-retained-with-current-disposition), [DEC-036](#dec-036-mvp-content-decisions), [DEC-046](#dec-046-gemini-development-agents-via-agy), [DEC-052](#dec-052-fetched-prices-in-the-mvp), [DEC-055](#dec-055-profile-review-owned-export-monthly-report-and-the-sixth-section), OQ-003, OQ-005, OQ-009, FR-036, FR-041, FR-042, FR-043, NFR-007, NFR-010, BR-022, [Data Model](design/DATA_MODEL.md), [Backlog](planning/BACKLOG.md).

**One review for three tasks, Claude subagents.** For these three tasks only, the terms of the DEC-055 exception apply again: one worktree, stacked task branches, local stage and commit before the owner's review, Claude subagents as implementers and separate Claude subagents as read-only reviewers. Only the orchestrator commits, and no agent pushes, installs or leaves its assigned paths. The owner asked that the orchestrator and the subagents use the superpowers and ponytail skills.

**Schedule (TASK-032).** This settles OQ-005 for reports. The schedule is off until the User turns it on and asks for a day from 1 to 28 and a time. The time zone stays the one of the User's settings, today Europe/Istanbul for everyone; choosing it, as UC-027 describes, stays open. Turning the schedule on or changing it never triggers a time that has already passed. After downtime only the latest due report is made, for the month before its due date, also when a new month has begun since. There is one scheduled report per User and month: a report the User already made for that month counts, and no revision is added.

**Runner.** One management command makes the due reports first and then sends the reminders. The timer that starts it belongs to TASK-020. The command fetches no prices, because DEC-052 fetches them only when a page opens, so the report of a User who stays away can warn about old or missing prices. A restore or its undo pauses every schedule until the operator resumes them, and nothing that fell due before the resumption is made up for.

**Reminder (TASK-033).** This settles OQ-005 for email. The reminder leaves 3 days before the report, at the same local time, and never once the report is due or exists. A definite failure is tried at most 3 times. A send with an unclear result is not repeated and is shown to the User. The email holds generic text and a link to the sign-in protected Raporlar page. An SMTP connection waits at most 15 seconds, which also applies to password reset mail. Live sending stays off: the provider, domain and sender of OQ-009 are chosen before TASK-020.

**System verification (TASK-019).** The thresholds of NFR-007 are approved: p95 at most 2 seconds for a read and 1 second for an ordinary write, with 10 Users and 3 active sessions on the stated fixture. The measurement on the Pi (TC-042) moves to TASK-020. A measurement on a development computer is recorded but is no Pi evidence.

**Owner's review, 2026-12-24.** The owner made an automatic report on the trial server and saw that a repeated run changes nothing. With the acceptance the owner confirmed four behaviors: a User who returns from a suspension gets the latest missed report at the next run; the notice of an unclear email leaves the page when the report is due; there is no pause between the three attempts; and an automatic report saves no history point.

**Tags of this batch.** Fixes to TASK-032, TASK-033 and earlier tasks were committed on the TASK-019 branch, among them the history point with an old price and the password reset. So `v0.30.0`, `v0.31.0` and `v0.32.0` all mark the last of the three merges, and no tag marks a state with these defects.

## Governance approval evidence

**Phase 3 agent harness, 2026-11-28.** In the dated “Phase 3 — Advanced AI Agent Harness Engineering” owner authorization and review, the owner authorized implementation and later accepted the reviewed eight-file diff. The scope was `AGENTS.md`, `docs/README.md`, and the `AGENT_WORKFLOW.md`, `AI_REVIEW.md`, `CONTEXT_MANAGEMENT.md`, `DELEGATION.md`, `TOOL_POLICY.md`, and `VERIFICATION.md` guides under `docs/agents/`. The owner requested integration and push and separately authorized staging and committing. The original private owner messages support the historical authorization and were checked locally. They were unavailable in the independent review evidence. Git revision `34487113a8c1ef52a538152d1cd17999e309a025` corroborates the file scope and integration.

**Phase 5 Batch 2 implementation authorization, recorded 2026-12-02.** The original owner authorization covered documentation remediation and verification against the accepted Batch 1 baseline `17d48596ab947b999bd5debb800ca897c591847a`. Staging, committing, pushing, merging, and external actions require separate authorization.

**Current owner scope confirmation, 2026-12-02.** The owner explicitly confirmed the documentation allowlist and remediation categories below and authorized the approval-traceability correction in `docs/DECISION_LOG.md`. This is the dated confirmation of the current scope. Historical authorization evidence is recorded separately.

- **GOV-AUD-005** — Protected policy ownership and approval traceability.
- **GOV-AUD-006** — Historical status and current-evidence references. Protected historical-status edits, including the Charter and SRS, are authorized only as non-normative annotations preserving approved content.
- **GOV-AUD-007** — Historical bootstrap warning. Retain the script.
- **GOV-AUD-008** — Tool, skill, plugin, MCP, and data-transfer authorization.
- **GOV-AUD-009** — Independent technical review requirements.
- **GOV-AUD-012** — BR-011 and NFR-012 wording alignment solely to clarify existing approved financial rules. Preserve financial semantics and the pending OQ-002 decisions.
- **GOV-AUD-013** — Workflow consolidation and context-efficient preparation.
- **B2-REV-001** — Mandatory independent technical review for material governance changes.

The owner authorizes the following files within those limits. Product requirements, financial calculation rules, architecture contracts, and release criteria remain in force.

| Area | Authorized files |
|---|---|
| Repository root | `AGENTS.md`, `BRANCH.md`, `CONTRIBUTING.md` |
| Governance and workflow | `docs/README.md`, `docs/GOVERNANCE.md`, `docs/DECISION_LOG.md`, `docs/DEVELOPMENT_WORKFLOW.md`, `docs/TASK_PREPARATION.md`, `docs/DEFINITION_OF_DONE.md`, `docs/CODING_STANDARDS.md` |
| Protected historical records | `docs/CHARTER.md`, `docs/requirements/SRS.md`, `docs/requirements/USER_STORIES.md`, `docs/design/ARCHITECTURE.md`, `docs/design/DATA_MODEL.md`, `docs/testing/M-009_CLOSURE.md` |
| Agent guides | `docs/agents/AGENT_WORKFLOW.md`, `docs/agents/TOOL_POLICY.md`, `docs/agents/CONTEXT_MANAGEMENT.md`, `docs/agents/DELEGATION.md`, `docs/agents/AI_REVIEW.md`, `docs/agents/VERIFICATION.md` |

**Independent review and final acceptance.** The owner confirmed that independent technical review of diff SHA-256 `b2aeae8cb7980a866386e11ffb015ee1a3dad144679262350648f0ac51bcc1cb` passed B2-REV-001 and identified the remaining GOV-AUD-005 approval-traceability issue. That issue remains pending independent re-review of the correction. On 2026-12-06 the owner confirmed final acceptance of Batch 2 as integrated at `2a17579`. On 2026-12-06 the owner also confirmed the independent re-review of the GOV-AUD-005 correction.

**Documentation reconciliation, 2026-12-06.** After a read-only documentation audit, the owner accepted the recommended options and authorized file modification on the `docs/documentation-reconciliation` branch from `606096a`. The decisions were: confirm Batch 2 and Batch 3 acceptance; keep Graphify optional under DEC-029; add TASK-034 traceability without hours; close OQ-001; treat the TASK-024 gates as acceptance gates; and record governance work outside the hour baseline. Staging, committing, pushing and merging require separate authorization.

## Historical decisions retained with current disposition

Each original decision below is preserved verbatim in the decision column. Original approval/proposal status and consequences are explicitly historical. Current disposition controls the revised direction; retaining a historical consequence does not make it current. Original complete log is also available at Git baseline `5052b5b`.

| ID | Original decision / proposal | Current disposition | Original status and consequences (historical) |
|---|---|---|---|
| DEC-001 | Name the project **Finance Tracker** consistently. | Retained name. | Confirmed — Matches the existing Charter and repository; do not use Personal Wealth Tracker in new artifacts. |
| DEC-002 | One configurable reporting currency; manually enter all unit prices in it. | Amended to per-user currency by DEC-022. | Confirmed — Foreign currency can be a holding; no initial exchange-rate engine or advanced multi-currency analysis. Select the actual currency at dataset creation. |
| DEC-003 | Track assets only; display an explicitly qualified asset-only net-worth estimate. | Retained assets-only scope. | Confirmed — Liabilities are not captured; the estimate can overstate the user's complete personal net worth. Do not add debt accounting silently. |
| DEC-004 | Restrict dashboard access through trusted-device network rules, without application login. | Superseded by DEC-023/024. | Confirmed — Admitted devices have full read/write access. Loopback is the safe default; LAN binding requires explicit firewall configuration. Public exposure is excluded. |
| DEC-005 | Goals reserve existing base-currency cash; reserved cash must be released before spending it. | Superseded for MVP by DEC-022. | Confirmed — No allocation of gold/stocks/foreign-currency units; an allocation never increases total assets. Transfers/trades/corrections must respect the same bound. |
| DEC-006 | Preview and explicitly approve financial context before every Gemini request. | Retained for later Gemini. | Confirmed — No background AI calls or reusable consent. Any payload/question change requires a new preview. |
| DEC-007 | Assume eight hours of solo development per week. | Eight-hour capacity retained; old estimate superseded by DEC-025. | Confirmed planning capacity — Preliminary effort is 152 hours / 19 development weeks, with an uncertainty range; it is not a delivery commitment. |
| DEC-008 | Telegram initially delivers notifications only. | Telegram deferred by DEC-025; original notifications-only constraint remains if reconsidered. | Confirmed — Configure recipient/content/schedules in the dashboard; no inbound command processing, polling, or webhook. Unauthorized incoming messages cannot trigger financial actions or disclosure. |
| DEC-009 | Modular Python monolith; Streamlit, SQLite, Pandas/Plotly; replaceable API adapters; optional host-scheduled local command. | Target superseded by DEC-023; monolith boundary retained. | Proposed; Charter-aligned — Keeps deployment small and avoids rerun-triggered duplicate schedulers. An in-process UI background scheduler would couple deliveries to Streamlit lifecycle; distributed infrastructure is unjustified. Affects all components. |
| DEC-010 | Integer monetary minor units; exact decimal quantities/prices; per-holding half-even rounding; contribution ceiling; immutable reversal/replacement transaction history. | Exactness retained; ledger reversal mechanism deferred; surviving numeric proposals remain OQ-002. | Exact arithmetic required by approved DEC-015; specific precision, rounding and history policies remain proposed for review before TASK-002/003 — Avoids float drift and hidden history loss. Quantity/price precision cap is 8 fractional digits. Physical deletion of posted history is the rejected alternative. See BR-002, BR-006, BR-010, BR-011 and DATA_MODEL. |
| DEC-011 | Restate history using effective dated postings and corrected manual prices; no original-as-known snapshots in v1. | No-snapshot proposal superseded by DEC-021/022. | Proposed — Historical corrections may change old charts; preserve observation/transaction audit trails and label restated reports. Avoid applying the newest price to all previous dates. Affects FR-009, FR-015 and TC-050. |
| DEC-012 | Configurable stale-price threshold initially 7 calendar days; proposed performance/usability/API/recovery thresholds in the SRS. | Thresholds still proposed, revised OQ-003. | Proposed; owner approval pending — No measured dataset/host baseline exists. Thresholds are test targets awaiting review, not observed performance. Affects NFR-004, NFR-007, NFR-010, NFR-011 and BR-013. |
| DEC-013 | Local runner considers the latest due occurrence only; unique claims; no automatic retry after ambiguous delivery. | Telegram-specific policy deferred; report/email operations reviewed under OQ-005. | Proposed; owner approval pending — Limits stale-report bursts and duplicates. Exactly-once delivery cannot be guaranteed across a local commit and Telegram. See BR-015; uncertain occurrences require an explicit user decision. |
| DEC-014 | Owner-triggered SQLite snapshot backups; stopped-writer restore with validation and a safety backup; CSV is portability only. | SQLite mechanism superseded; essential recovery retained under OQ-006. | Essential backup/restore safeguards approved for M-001A by DEC-015; cadence, location and retention remain proposed — A simple recoverable process fits the Charter. Automatic backup scheduling, application-level encryption, and CSV import are not added features. Recovery point depends on manual backup cadence. |
| DEC-015 | Add **M-001A — First Working Dashboard** at **32 cumulative hours / end of Week 4**, reallocating existing work; preserve M-004 at 92 h and total 152 h at 8 h/week. | Future schedule superseded by DEC-025; no historical completion implied. | **Owner-approved** in the milestone approval message, recorded 2026-11-05 — Split TASK-004/005/007/008 into A/B portions with unchanged 8/12/4/8 h parent budgets. Early portions plus the 16 h foundation total 32 h. M-002 shifts 48 → 54 h; M-003 remains 68 h; M-004 remains 92 h; full release remains 152 h. Mandatory scope includes atomic openings, exact arithmetic, validated inputs, SQLite persistence, replay protection, price warnings, essential tests and safe backup/restore. All work remains Not Started. |
| DEC-016 | For opening submissions, persist a unique submission key and immutable canonical-request fingerprint; replay the same intent once and reject changed-payload key reuse. | Ledger fields deferred; update replay mechanism reviewed under OQ-007. | **Proposed technical mechanism**; approved outcome is duplicate prevention under DEC-015 — Application services and SQLite enforce the guard in the same transaction as the opening. Two nullable metadata attributes are proposed on FINANCIAL_TRANSACTION; no new service/table is needed. Review under OQ-007 before TASK-003/005A. Do not deduplicate legitimate distinct transactions merely because their amounts match. |
| DEC-017 | Use the current Linux development environment, Python **3.14.x** with the locally installed **3.14.8** as the initial target, and **venv**, **pip**, and **pytest**. | Development runtime retained; Pi compatibility unverified. | **Owner-approved** in the TASK-001 Readiness Decisions message, recorded 2026-11-05 — Resolves OQ-004's runtime/platform/tooling selection. Verify dependency compatibility and establish exact compatible dependency versions during TASK-001; none is claimed tested or installed here. Report incompatible dependencies rather than silently changing Python or architecture. Other platforms are not added to the supported scope. |
| DEC-018 | Authorize **TASK-001 only** under the currently documented requirements, architecture, and acceptance criteria. | Execution hold was subsequently lifted; TASK-001 accepted/integrated at 5052b5b. No scope beyond that task approved historically. | **Owner-approved limited scope**, recorded 2026-11-05; execution explicitly held — Partially addresses OQ-001 without approving the entire Charter, remaining baseline, or proposed financial/integration policies. Allows the runtime/package skeleton, configuration loading/validation, minimal local-first Streamlit startup, integrations disabled by default, and relevant setup documentation/tests. Financial calculations, database schemas, asset management, Gemini features, and Telegram features are excluded. Other decisions retain their existing task gates. |
| DEC-019 | Preserve the existing README.md and docs/CHARTER.md edits and exclude them from the proposed **17-file documentation baseline** until separate review. | Original exclusion honored historically; current protected-file edits explicitly authorized by DEC-026. | **Owner-approved exclusion**, recorded 2026-11-05 — Prepare and verify the exact list of 13 new documentation files and four governance files; do not silently include unrelated changes. Approval of this boundary is not permission to stage, commit, push, merge, or change branches. |

## TASK-001 accepted evidence

Integration commit `5052b5b` records accepted source `475492a`, owner acceptance and the limited runtime/configuration/startup scope. It records 58 pytest tests passed in 0.80 s on Linux x86_64/Python 3.14.8 and a successful pip dependency check. The initial sandbox attempt passed 57 and blocked the socket test; an authorized rerun passed all 58. These are **historical recorded results**, not tests rerun during this documentation revision.

Scope: package/configuration, minimal loopback Streamlit shell, adapters disabled and setup instructions. No financial persistence, Django, schemas, Pi/CasaOS/Compose support or broader requirement acceptance follows. Fresh-host installation, physical LAN-device checks and a new manual browser session were not run for that integration. Current task status reconciliation does not rewrite its accepted scope or count its four-hour historical estimate as actual effort.

## Assumptions and their revised status

| ID | Original assumption / current handling |
|---|---|
| ASM-001 | Owner-supplied API/bot credentials were assumed; Telegram is now deferred. SMTP/provider credentials and verified addressing remain operator prerequisites; later Gemini needs separate credentials/consent. |
| ASM-002 | Host availability remains a scheduling/remote-access dependency; no report or email guarantee while off. |
| ASM-003 | Original local-disk SQLite assumption applies only to disposable prototype data. Release PostgreSQL needs verified private persistent Compose storage on the intended host. |
| ASM-004 | Operator must protect backups and rehearse restore; cadence/retention/off-device location remain OQ-006. |
| ASM-005 | Original one-owner timezone assumption is replaced by owner-approved per-user timezone; no personal timezone/currency is invented. |

## Open decisions and implementation gates

| ID | Current decision/status | Options / proposed default | Gate |
|---|---|---|---|
| OQ-001 | **Closed 2026-12-06.** Product direction and baseline approved by DEC-020–025; the owner accepted the revised documentation at integration commit `0fdf690`. | Each implementation task still needs preparation/authorization. | None; no general application start follows. |
| OQ-002 | Surviving financial precision, rounding, monthly opportunities, observation revision and referenced-unit rules remain proposed. Original ledger/cash-reservation semantics deferred. | Integer minor units, <=8 fractional quantity/price digits, half-even per holding, ceiling indicative saving; versioned observations and immutable snapshots. Prototype uses limited exact nonnegative synthetic cash input, not full policy acceptance. | TASK-002/003 before persistent release semantics. Defaults accepted by [DEC-036](#dec-036-mvp-content-decisions). Referenced-unit rule decided by [DEC-044](#dec-044-holdings-scope-and-gold-karats). |
| OQ-003 | Approve freshness/performance/usability/timeout/recovery targets before measurement. | Proposed stale price 7 days, profile review 30 days, p95 read/calculation 2 s/write 1 s on stated fixture; 15 s provider timeout. | Before TASK-008A defaults, TASK-019/020 measurements. Stale price 7 days decided by [DEC-036](#dec-036-mvp-content-decisions) and profile review 30 days by [DEC-055](#dec-055-profile-review-owned-export-monthly-report-and-the-sixth-section). The read and write targets and the 15 s SMTP timeout decided by [DEC-056](#dec-056-report-schedule-reminder-email-and-system-verification), which moves the Pi measurement to TASK-020; recovery targets open. |
| OQ-004 | Linux/Python 3.14.x/venv/pip/pytest selection resolved by DEC-017; TASK-001 x86 compatibility evidenced. | Preserve runtime; verify Django/driver/ARM64/image compatibility rather than silently downgrade Python. | TASK-024, before intended-host acceptance. Evidence, open: [TASK-024 review](testing/TASK-024_REVIEW.md). |
| OQ-005 | Original Telegram scheduling gate deferred; approve report/email recurrence, downtime/retry/ambiguity behavior. | Monthly day 1–28/time in user timezone, 3-day reminder lead, latest due occurrence, unique claims; DST handling and ambiguous-send review per BR-022. | **Decided 2026-12-23** by [DEC-056](#dec-056-report-schedule-reminder-email-and-system-verification); choosing the time zone stays open. |
| OQ-006 | PostgreSQL backup location/cadence/retention/RPO/RTO unresolved. | Protected off-device copy and rehearsal recommended; essential safety backup/validation/rollback mandatory. No zero-data-loss promise. | TASK-007A policy; before M-007 real data. Daily encrypted off-device backup, 30-day retention, monthly rehearsal and one-day RPO decided by [DEC-036](#dec-036-mvp-content-decisions); RTO open. |
| OQ-007 | Original ledger-opening replay fields deferred; review equivalent atomic update/version/replay mechanism. | Owner/key uniqueness plus canonical payload fingerprint and version checks; same intent once, different payload rejected. | TASK-003/004A2/028. Approved for TASK-003 by [DEC-042](#dec-042-postgresql-driver-update-replay-rule-and-test-setup) and extended to TASK-004A2 holdings by [DEC-044](#dec-044-holdings-scope-and-gold-karats) and to TASK-028 movement annotations by [DEC-047](#dec-047-movement-annotations-money-flow-correction-and-owner-timezone). |
| OQ-008 | Verify intended Pi 5/CasaOS/OS/Compose/Tunnel environment and persistent storage. | Record versions/images/ARM64 availability, Docker/socket/network/volume isolation, scheduled command operation and rollback. No compatibility claim yet. | TASK-024 and separately authorized TASK-020. Evidence, open: [TASK-024 review](testing/TASK-024_REVIEW.md). |
| OQ-009 | Select domain, SMTP provider, delivery credentials and verified sender; document provider data transit. | Generic reminders with authenticated application link, no financial details, report attachments or bearer access. | Before TASK-020 and any live sending, by [DEC-056](#dec-056-report-schedule-reminder-email-and-system-verification). |
| OQ-010 | Review release identity/MFA lifecycle and recovery implementation/library. | Standard Django foundations; no Admin superuser/impersonation/password-setting/email-change takeover; safe bootstrap/last-Admin recovery. | TASK-025B/026/027 before release. Interim TASK-025B choices: [DEC-031](#dec-031-interim-release-identity-choices). Admin boundary, bootstrap and last-Admin rules: [DEC-032](#dec-032-application-admin-boundary). One Admin only. Interim lost-password recovery is the host operator's `changepassword`. Admin MFA, enrollment and lost-factor recovery: [DEC-034](#dec-034-admin-mfa-with-webauthn). Open: Admin address verification for mail reset (TASK-033). |
| OQ-011 | Later Gemini configuration, cost and safe explanation acceptance. | Fakes in tests; exact request-specific user consent; no scheduled AI or personalized security buy/sell recommendations. | TASK-014/015, outside MVP. |

## Change control

Keep stable identifiers; amended requirements carry explicit revision status, retired concepts remain mapped to historical IDs and new concepts receive new IDs. Proposed mechanism/threshold approval is never inferred from a lower-level table. Any failed financial/privacy/recovery gate blocks release; a time estimate cannot waive it. Commit/push/PR/merge/deploy and destructive operations retain separate authorization. No task/milestone completion follows from updating documentation.
