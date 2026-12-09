# TASK-037 — UI mockups and design selection review

Status: **Mockups reviewed; independent review accepted (round 3). On 2026-12-09 the owner selected direction A with direction B's black dark palette, recorded as [DEC-038](../DECISION_LOG.md#dec-038-selected-ui-design-direction). The owner accepted the task and approved integration into `main` as `v0.7.3`.**

## Authorization and baseline

- Task: TASK-037 (issue #41), design and decision only. The owner approved the plan and chose this task on 2026-12-09, as relayed by the orchestrator session.
- Baseline: `81920eb`. Branch `feat/TASK-037-ui-mockups`, worktree `/tmp/finance-tracker-task-037`.
- Nothing under `src/` or `tests/` changed. The mockups were built outside the repository, as issue #41 requires, and are not committed.
- The implementer used the ui-ux-pro-max skill (DEC-037). Its suggested external font was not applied because external fonts are excluded.

## Deliverable

Three static directions (A calm mobile banking, B dark-first card-dense, C analytic), each with sign-in, Genel Bakış, Hesaplar, account form and an Admin `/yonetim/` page, built on `@tabler/core` 1.8.2 and Chart.js 4.6.3 (both MIT, vendored locally) with synthetic data only. After selection, a `final/` reference combines A's layout with B's dark palette. The token table is recorded in DEC-038.

## Independent review

| Round | Verdict | Summary |
|---|---|---|
| 1 | CHANGES REQUIRED | Must-fix: goal progress showed partial account reservation (FR-018/FR-048); the unknown-value slice implied an invented share and distorted known arcs (FR-014); the Admin page sat inside the User shell (FR-035). Nine nits: category time axis, non-MVP unknown example, real bank names, missing price/rate path, C range-button state, theme toggle state and system preference, B light link contrast 4.43:1, A account table on mobile, unused CSS and remember-me hint. |
| 2 | ACCEPT | All findings fixed. Goals equal their linked accounts; BR-009 monthly figures recomputed. Unknown value drawn as a dashed outer arc outside the dataset. Separate Admin shell. Contrast: 21 pairs × 6 themes with no failure. Non-blocking nits N1–N4 (kuruş ceiling for monthly saving, axis ticks, DST-safe date labels, share rounding footnote) were applied afterwards. |
| 3 | ACCEPT | Owner-selected `final/` reference: every text pair passes AA in both themes (light ≥5.24, dark ≥6.60), unknown grey ≥3.44, focus ring ≥7.78, input borders ≥3.28. The progress track is decorative (see DEC-038). The theme script change affects only `final/`; 0 broken links; network grep clean; round 1–2 fixes and N1–N4 carried over. Text nits: Turkish suffix in the rounding footnote and a superseded figure in the mockup notes. |

## Verification

- Network grep over the pages and shared scripts returned only the SVG namespace; vendor files contain URLs in comments only.
- `href`/`src` resolver: 0 broken links. `node --check` passed for the shared scripts.
- Headless Firefox screenshots of the final dashboard (dark desktop, dark 390 px mobile, light desktop) were inspected.
- Not verified: screen-reader behaviour, Chrome and Safari rendering, runtime console output.

## Open items

- Rounding of displayed shares (a total of 100.1 % is possible) is outside OQ-002 and is escalated when the distribution is implemented.
- Porting the templates to the selected design follows in later tasks on owner direction.
