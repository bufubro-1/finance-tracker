# TASK-040 — Overview, Accounts and account form port review

Status: **Implemented; independent review accepted (round 2, 2026-12-10). On 2026-12-10 the owner tried the running application, accepted the task and approved integration into `main` as `v0.10.0`.**

## Authorization and baseline

- Task: TASK-040 (issue #44). The owner approved the plan on 2026-12-10, as relayed by the orchestrator session. Chart.js 4.6.3 vendoring is covered by that approval (DEC-039).
- Baseline: `65e89de` (v0.9.0). Branch `feat/TASK-040-overview-accounts`, worktree `/tmp/finance-tracker-task-040`. The BACKLOG diff and the version belong to the orchestrator.
- Owner decisions: no percentages anywhere (share rounding is undecided); number format stays `USD 1,234.56`; the sample account card is removed; the create button reads "Hesap oluştur".
- Tests ran with `PYTHONPATH=/tmp/finance-tracker-task-040/src` (the editable install resolves to the main checkout).

## Scope

| Area | Change |
|---|---|
| Vendor | `static/vendor/chartjs/chart.umd.min.js` (SHA-256 `aa7281a46b2bee72d57d87f710ff7d4e085b6c44681b0eb79556dd2513c96ea8`) and `LICENSE.md` (`41a84aa2caba645f966a18d9c2056b73e6d3a81d80bc0046bc0011a2634d4cce`), byte-identical to the mockup copies. package-data glob widened to `static/**/LICENSE*`. |
| Service | `recorded_accounts` adds an exact integer `minor` per account (`None` if unknown), a `swatch` index for known accounts, `chart` (`slices` with name, integer minor and server-made text, plus the unknown count) and a server-rendered `chart_summary`. Totals, `format_minor` and ownership are unchanged. |
| Views | `create_account` sets `active_page="create"`; the "Hesap ekle" nav item is current there. |
| Templates | `dashboard.html`: donut card, HTML centre total, "Hesap oluştur", `<details>` table, `json_script`. `accounts.html`/`account_card.html`: list rows (name, amount, opening date), create button on top, total below. `base.html`: `scripts` block, `aria-current` for "Hesap ekle". `account_form.html` changed only its heading and title (see Deviations): TASK-039 already gave it the card style, and the brief asks for no markup change to fields. |
| Script | `static/prototype/overview.js`, loaded only on the Overview (after Chart.js, `defer`). |
| Style | Donut, list and swatch styles; chart tokens `--c1..--c6` and `--cgrey` for both themes; unused card, sample and `.card-grid` rules deleted. |

## Rules applied

- **BR-011**: every amount shown (centre, table, `aria-label`, tooltip) is a server string. JS uses the integers only for arc size (a value of 2^63-1 may round in a JS number; arcs only). No `Intl`, nothing flows back.
- **FR-014**: an unknown account is never in the dataset. The dashed grey outer arc, the note "Değer bilinmiyor — boyut temsilidir", the table row "değer bilinmiyor" and the `aria-label` mention appear only when the unknown count is above zero. The arc is drawn from `chartArea`, not from the first data element, so all-unknown still draws it. All-0.00 draws no arcs and still shows the total.
- No `innerHTML`; no inline scripts besides `json_script` (account names are escaped as `<` there).
- Recolour: a `MutationObserver` on `data-bs-theme` (`theme.js` unchanged). Animation off under `prefers-reduced-motion`.
- Without JS the total and the table still work: the canvas is hidden until `overview.js` adds `ready`, so no empty gap remains.
- Centre total uses three font tiers by text length; the two-maximum-balance total (`184,467,440,737,095,516.14`) fits at 390 px.
- No percent sign or "Pay" column appears on the Overview.

## Edited existing assertions

| File | Change |
|---|---|
| `tests/django/test_shell.py` | Sample-card presence (`Örnek Birikim`, `1,000.00`, `Kaydedilmez`, `hiçbir toplama dahil edilmez`) became absence checks; the `<script>` escape check on `account_card.html` is kept and also asserts the row is an `<li>` |
| `tests/django/test_accounts.py` | `Kaydedilmez` / `hiçbir toplama dahil edilmez` (saved page) and `hiçbir toplama dahil edilmez` / `kaydedilmez` (empty accounts page) became absence checks; the escaping test also checks the dashboard table |
| `tests/django/test_prototype_startup.py` | CSS marker `.card-grid` (deleted) replaced by `.donut-wrap`; added fetches of Chart.js, its LICENSE and `overview.js` |
| `tests/django/test_design_shell.py` | The unused expectation map now asserts which nav item is current (create page: "Hesap ekle") |
| `tests/django/test_packaging.py` | Licence test now covers Tabler and Chart.js |

Removed wording: the dashboard empty state no longer says "örnek kartlar toplama dahil edilmeyecek" (the sample cards are gone).

## Tests added

`tests/django/test_overview.py` (payload with exact ints and owner scope, script-name break-out, unknown/all-unknown/zero/empty, no share text and script scope), `tests/django/test_overview_script.py` (node, stub Chart: dataset equals payload and tooltip is server text; dashed arc only with unknowns, also with no slices; recolour on theme change; missing Chart is harmless; skipped without node, like the theme test), plus the startup, licence and nav cases above.

## Mutation evidence

Each row breaks one source line, runs the named tests and restores the file.

| Broken line | Result |
|---|---|
| payload `minor` as a string | FAILED |
| unknown count forced to 0 | FAILED |
| `json_script` replaced by raw JSON | FAILED (break-out test) |
| table row text "değer bilinmiyor" removed | FAILED |
| a `%100` text added | FAILED |
| `overview.js` loaded in `base.html` | FAILED |
| "Hesap ekle" `aria-current` removed | FAILED |
| create view marks Hesaplar | FAILED |
| arc plugin always on | FAILED |
| arc plugin requires slices | FAILED |
| `chart.update("none")` removed | FAILED |
| recolour assignment removed | FAILED |
| Chart-missing guard removed | FAILED |
| dataset not the payload | FAILED |
| tooltip text from Chart.js value | FAILED (first attempt did not match the source line and survived; re-done and fails) |
| Chart.js directory missing | FAILED (startup test) |
| Chart.js LICENSE and glob removed | FAILED |

## Round 2 (orchestrator checks)

1. All accounts unknown (no slices): the centre shows "Bilinmiyor", not "USD 0.00"; `total_balance` in the context is unchanged. A genuine all-0.00 account set still shows `0.00`. Both are tested (mutants: always amount, never amount: FAILED).
2. The `<summary>` regained a visible disclosure marker (`▸` closed, `▾` open) while staying 44 px tall and centred.
3. `account_card.html`: removed the per-row `aria-label` and the now-constant `saved` flag; "Kaydedildi · Deneme hesabı" stays. The escape test still passes.
4. `overview.js` `unknownArc.afterDraw` is now executed in the node test with a stub chart area and context: dashed `[3, 5]`, `--cgrey` colour, finite radius (150 + 9), save/stroke/restore. Mutants (no dash, wrong colour, NaN radius): each FAILED.
5. Stale "until TASK-040" comment removed from `style.css`.

## Limitations and decisions

- Colours cycle after six accounts (seventh reuses the first). The table swatches and the tooltip distinguish accounts; recorded rather than fixed.
- With only unknown accounts the chart area shows the dashed arc and no ring.
- The unknown-arc note is hidden when JS has not drawn the chart (the table row already says "değer bilinmiyor").
- Account rows have no links, per the brief.

## Verification and not verified

Full suite: 377 passed in 111.57 s (363 baseline + 5 overview + 9 node script tests; startup, licence and nav tests extended). Screenshots (390 and 1280 px, dark and light; no accounts, 1, 3, 8, one unknown, all unknown, all 0.00, two maximum balances; accounts list; account form empty and with errors) are in the orchestrator scratchpad `shots-040/`, taken with headless Firefox 161 and `prefers-reduced-motion` on so the chart is fully drawn at capture time. Not verified: the animated draw, hover tooltips, Chrome/Safari, screen readers, real WebAuthn, hover/focus states of the new list rows.

## Deviations

- The form heading and title now read "Hesap oluştur", matching the button: the owner decided this at the Human Review Gate on 2026-12-10, after Red's review. Submit stays "Hesabı kaydet".
- "Account form restyled" is met by the TASK-039 card styling plus the new nav state ("Hesap ekle" current); the form markup, labels, help text, `aria-describedby`, hidden key and errors are unchanged on purpose.
- The dashboard empty state lost the phrase about sample cards, which no longer exist.

## Red review

Round 1 verdict: **changes required** (small; triaged by the orchestrator).

| # | Finding | Resolution |
|---|---|---|
| 1 | Review record referred to a missing deviations section; restyle claim unexplained | "Deviations" section added above |
| 2 | All-zero balances left an empty square | `zeroRing` plugin draws a neutral `--ft-border` ring (76% geometry) when slices exist and all are 0; not dataset data; not for all-unknown. Node tests for both |
| 3 | Colour order unprotected (`% 6` to `% 5` survived) | 8-account test asserts swatches `sw-1..6,1,2` in order; node test asserts the 7th palette colour equals the 1st |
| 4 | "animation always false" survived | node variant with `matchMedia` false asserts the animation is on |
| 5 | A throwing Chart constructor left an empty box | `try/catch` removes `ready` and stops quietly; node test with a throwing Chart |

Mutants, each FAILED: `% 5` in services and in the palette; animation always false; `ready` kept on throw; ring always, ring with no slices, ring never, ring as dataset, ring in the wrong colour. Refreshed screenshots: `dash-zero-*`.

Round 2 verdict: **ACCEPT**. Red ran the full suite (377 passed), confirmed the surviving mutants now fail, and found no open must-fix.
