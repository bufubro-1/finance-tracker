# Finance Tracker — Project Schedule

Status: **Owner-approved planning baseline DEC-025**, documented 2026-11-05, **extended by DEC-039** on 2026-12-09  and **DEC-040** and **DEC-041** on 2026-12-10 and **DEC-044** on 2026-12-13 and **DEC-048** on 2026-12-20 and **DEC-052** on 2026-12-22 and **DEC-054** on 2026-12-23: **328 remaining development hours / 41 weeks at 8 hours/week**, including a **16-hour Early Working Prototype**. No calendar start/deadline is approved. M-009 is Completed — Accepted; all later milestones remain incomplete. See the [M-009 closure record](../testing/M-009_CLOSURE.md). The approved 264-hour DEC-025 baseline is preserved inside it: 16 hours allocated to accepted prototype leaves and 248 hours originally allocated after M-009, including TASK-022B's separately accepted 8 hours at current main `a338168`. DEC-039 adds 12 hours for TASK-039 and TASK-040. DEC-040 adds 16 hours for TASK-041 and TASK-042. DEC-041 adds 6 hours for TASK-043. DEC-044 re-estimates TASK-004A2 from 2 to 8 hours. DEC-048 adds 8 hours for TASK-044. DEC-052 re-estimates TASK-010 from 6 to 14 hours. DEC-054 adds 8 hours for TASK-045. These are baseline allocations, not current remaining or measured actual effort. Existing TASK-001 acceptance is historical and excluded from remaining effort.

Intended later deployment: Raspberry Pi 5 (8 GB), CasaOS, Docker Compose and Cloudflare Tunnel with HTTPS. Compatibility assessment and authorized infrastructure/recovery rehearsal remain TASK-024/020 work, after the early local prototype.

## Capacity, budgets and relative milestones

| Package | Hours |
|---|---|
| Django foundation, CI and Pi compatibility | 28 |
| Authentication, invitations, roles and Admin MFA | 48 |
| Design port | 12 |
| PostgreSQL observations and ownership | 20 |
| Rules, account updates, movements, valuation and history | 50 |
| Account money flow and notifications | 22 |
| Single-unit accounts and first-run setup (DEC-048) | 8 |
| Main screen as the hub (DEC-054) | 8 |
| Goals | 12 |
| Optional profile | 8 |
| Reports, scheduling and generic reminder email | 36 |
| Recovery and exports | 16 |
| System verification | 24 |
| Deployment rehearsal and release documentation | 36 |

Prototype allocation: TASK-022A 8 h + TASK-025A 4 h + TASK-004A1 4 h =16 h, already in the packages above. Prototype 16 + subsequent work 248 + design port 12 + account money flow and notifications 22 + TASK-004A2 re-estimate 6 + single-unit accounts 8 + TASK-010 re-estimate 8 + main screen 8 =328 h. No parent/rollup, deferred task or later Gemini task is added. Uncertainty range **224–336 h / 28–42 weeks**; dependency/provider/hardware waits can increase elapsed time. Re-estimate after prototype and compatibility evidence; keep safeguards and seek approval for a changed baseline.

| Milestone | Outcome | Remaining cumulative hours | Elapsed weeks at 8 h/week |
|---|---|---|---|
| M-009 | Early Working Prototype | 16 | 2 |
| M-001 | Full secure foundation | 118 | 14.75 |
| M-002 | Savings updates, classification and account money flow | 166 | 20.75 |
| M-001A | Wealth dashboard and basic recovery | 182 | 22.75 |
| M-003 | Historical wealth snapshots | 198 | 24.75 |
| M-004 | Functional core | 232 | 29 |
| M-008 | Monthly reporting and reminders | 268 | 33.5 |
| M-007 | Initial release | 328 | 41 |

M-009 is the new early prototype; M-008 is the new report milestone. M-005 remains the later Gemini milestone, 24 further hours after M-007 if separately selected/authorized (352 remaining hours total including that later package). M-006's Telegram commitment is withdrawn; its ID is not reused.

## Executable serial baseline

One developer, eight hours/week; logical independence does not create extra capacity. All leaf estimates include focused checks and notes. Dependencies on rollups are explicit only; no full-parent completion is inherited by the prototype children.

| Leaf | WBS | Hours | Depends on | Cumulative hours |
|---|---|---|---|---|
| TASK-022A | 1.4.1 | 8 | TASK-001 | 8 |
| TASK-025A | 1.7.1 | 4 | TASK-022A | 12 |
| TASK-004A1 | 2.1.1.1 | 4 | TASK-025A | 16 |
| TASK-022B | 1.4.2 | 8 | TASK-004A1 | 24 |
| TASK-023 | 1.5 | 6 | TASK-022B | 30 |
| TASK-024 | 1.6 | 6 | TASK-022B | 36 |
| TASK-025B | 1.7.2 | 16 | TASK-025A, TASK-022B | 52 |
| TASK-026 | 1.8 | 16 | TASK-025B | 68 |
| TASK-027 | 1.9 | 12 | TASK-026 | 80 |
| TASK-002 | 1.2 | 6 | TASK-001 | 86 |
| TASK-039 | 1.10.1 | 6 | TASK-037, TASK-027, TASK-036 | 92 |
| TASK-040 | 1.10.2 | 6 | TASK-039, TASK-004A1 | 98 |
| TASK-003 | 1.3 | 20 | TASK-002, TASK-022B, TASK-026 | 118 |
| TASK-004A2 | 2.1.1.2 | 8 | TASK-004A1, TASK-003 | 126 |
| TASK-004B | 2.1.2 | 4 | TASK-004A2 | 130 |
| TASK-028 | 2.5 | 6 | TASK-004A2, TASK-002 | 136 |
| TASK-044 | 2.7 | 8 | TASK-028, TASK-004B | 144 |
| TASK-041 | 2.6.1 | 8 | TASK-040, TASK-004B, TASK-028, TASK-044 | 152 |
| TASK-042 | 2.6.2 | 8 | TASK-041 | 160 |
| TASK-043 | 2.6.3 | 6 | TASK-042 | 166 |
| TASK-008A | 3.1.1 | 6 | TASK-004B, TASK-002 | 172 |
| TASK-007A | 2.4.1 | 10 | TASK-003, TASK-008A | 182 |
| TASK-008B | 3.1.2 | 2 | TASK-008A, TASK-028 | 184 |
| TASK-010 | 3.3 | 14 | TASK-008B, TASK-028 | 198 |
| TASK-011 | 4.1 | 4 | TASK-008A | 202 |
| TASK-029 | 4.4 | 4 | TASK-011, TASK-003 | 206 |
| TASK-013 | 4.3 | 4 | TASK-029, TASK-002 | 210 |
| TASK-045 | 1.10.3 | 8 | TASK-040, TASK-010, TASK-013 | 218 |
| TASK-030 | 4.5 | 8 | TASK-025B, TASK-003 | 226 |
| TASK-007B | 2.4.2 | 6 | TASK-007A, TASK-010, TASK-029, TASK-030 | 232 |
| TASK-031 | 6.4 | 14 | TASK-010, TASK-013, TASK-030, TASK-007B | 246 |
| TASK-032 | 6.5 | 12 | TASK-031 | 258 |
| TASK-033 | 6.6 | 10 | TASK-032, TASK-025B | 268 |
| TASK-019 | 7.1 | 24 | TASK-007B, TASK-013, TASK-030, TASK-033, TASK-043, TASK-023, TASK-027 | 292 |
| TASK-020 | 7.2 | 24 | TASK-019, TASK-024 | 316 |
| TASK-021 | 7.3 | 12 | TASK-020 | 328 |

## Milestone acceptance and admission gates

- **M-009:** P1-01–P1-06 in SRS; clean usable Django Dashboard/Accounts navigation, readable account cards and intuitive form, standard development login, synthetic loopback persistence and owner demonstration. SQLite via ORM is development-only; no CI/Pi/PostgreSQL/invitations/MFA completion prerequisite.
- **M-001:** Finish remaining foundation, identity, MFA, financial rules and PostgreSQL ownership foundation. Includes the four account hours already shown, so the DEC-025 target was 106 h rather than the previous proposal's 102 h; the DEC-039 design port moves it to 118 h. No recovery or real-data admission is inferred.
- **M-001A:** W1-01–W1-04 at 182 h: synthetic wealth dashboard, exact dated values/warnings, atomic owned updates and basic validated PostgreSQL recovery.
- **M-002/M-003:** Savings classification/unknown attribution and single-unit accounts and account money flow at 166 h (before M-001A under DEC-040; DEC-048 adds TASK-044), then immutable comparable wealth history. Detailed expense/trade ledgers are not prerequisites.
- **M-004:** Linked goals, indicative projections, the main screen as the hub, optional profile, owned CSV and expanded recovery at 232 h.
- **M-008:** Immutable prior-month reports, configurable scheduling and generic reminder email at 268 h; no fresh-user-input or successful-email prerequisite to generation.
- **M-007:** All mandatory MVP requirements and real-data admission gates have evidence, deployment/recovery rehearsal and owner acceptance at 328 h. Real users/sensitive data and deployment each still require applicable separate authorization. All earlier work remains synthetic.

## Editable relative-week Gantt

Synthetic anchor `2001-01-01` is rendering data only. Bars represent elapsed spacing at 8 effort hours/week: 14d=16 effort hours, 2142h=102 effort hours, 336h=16 effort hours, 1050h=50 effort hours, 1008h=48 effort hours, 756h=36 effort hours and 1260h=60 effort hours. Total spacing is 287 days /41 weeks; these durations are not developer-hour estimates. Tables above control interpretation.

```mermaid
gantt
    title Finance Tracker - approved prototype-first 328-hour planning baseline
    dateFormat YYYY-MM-DD
    axisFormat W%W
    tickInterval 1week
    todayMarker off
    section Local synthetic prototype
    Prototype - 16 effort hours :proto, 2001-01-01, 14d
    M-009 prototype :milestone, p, after proto, 0d
    section Secure synthetic foundation and core
    Remaining foundation - 102 hours :foundation, after proto, 2142h
    M-001 foundation :milestone, f, after foundation, 0d
    Savings and account money flow - 48 hours :flow, after foundation, 1008h
    M-002 money flow :milestone, g, after flow, 0d
    Wealth and basic recovery - 16 hours :wealth, after flow, 336h
    M-001A dashboard :milestone, w, after wealth, 0d
    Remaining core - 50 hours :core, after wealth, 1050h
    M-004 core :milestone, c, after core, 0d
    section Reporting and release
    Reports and reminders - 36 hours :report, after core, 756h
    M-008 reporting :milestone, r, after report, 0d
    Verification operations docs - 60 hours :release, after report, 1260h
    M-007 initial release :milestone, done, after release, 0d
```

## Historical impact and approval boundaries

DEC-015 originally approved 152 total hours, M-001A=32 h and M-004=92 h for a different single-user SQLite/Streamlit scope. That baseline is superseded for future work by DEC-025, not retroactively completed. The earlier 336-hour comprehensive-ledger proposal and pre-prototype 264-hour sequence were proposals, not additional budgets. Revised MVP removes the detailed ledger/reservations and reorders a reusable 16-hour demo without increasing 264 h.

TASK-001 stays accepted with recorded evidence at 5052b5b; no actual elapsed effort is inferred from its old 4-hour estimate. TASK-002 changes from original 4 h to 6 h for wealth/date rules; TASK-003 changes from original 8 h SQLite to 20 h PostgreSQL observations/ownership. Original A/B task identities and new splits remain traceable in the backlog. No infrastructure, commits, pushes, merges or deployment are performed by this schedule revision.
