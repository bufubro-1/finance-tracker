# TASK-039 — Tabler foundation, shells, sign-in and Admin pages review

Status: **Implemented; independent review accepted (round 2, 2026-12-10). On 2026-12-10 the owner accepted the task after trying the running application and approved integration into `main` as `v0.9.0`.**

## Authorization and baseline

- Task: TASK-039 (issue #43). The owner approved the plan on 2026-12-10, as relayed by the orchestrator session. Tabler 1.8.2 CSS and LICENSE vendoring is covered by that approval (DEC-039).
- Baseline: `a08e30d`. Branch `feat/TASK-039-tabler-foundation`, worktree `/tmp/finance-tracker-task-039`. The BACKLOG diff and the version number belong to the orchestrator.
- Tests ran with `PYTHONPATH=/tmp/finance-tracker-task-039/src` because the editable install resolves to the main checkout.

## Scope

| Area | Change |
|---|---|
| Vendor | `static/vendor/tabler/tabler.min.css` and `LICENSE`, byte-identical copies from the mockups. CSS SHA-256 `aaaf6f11efd416b738da380f6f2239ff51185c4fb9244318b6352f8192b9e023`. No `tabler.min.js` (owner-approved plan: no page uses it). `pyproject.toml` package-data gained `static/**/LICENSE`. |
| Style | `static/prototype/style.css` rewritten: DEC-038 light and dark tokens, shell, and the legacy classes the account pages use (`.card-grid`, `.account-card`, `.summary-card`, `.creation-panel`, `.empty-state`, `.balance`, ...) restyled; inputs styled through `.form-field`. `forms.py` unchanged. |
| Theme | `theme.js`: sets `data-bs-theme`; stored `light`/`dark` wins, otherwise dark; system-preference listener removed; key `finance-tracker-theme` and the storage try/catch kept. |
| Shell | `base.html`: `<html lang="tr" data-bs-theme="dark">`, Tabler before `style.css`, exactly one `<nav>` (fixed bottom bar below 992 px, sidebar from 992 px), one `#theme-toggle`, POST+CSRF logout form in the top bar, inline SVG icons, banner on every page. |
| Templates | Markup only: four `admin_*` tables wrapped in `.table-card`; `error.html` uses the card and a button-styled link. Login, auth, webauthn templates needed no markup change. Texts, URLs, field names and form behaviour are unchanged. |

## Decisions and interpretations

1. **Anahtarlar stays in the Admin nav** (owner-approved): Üyeler, Davetler, Sistem durumu, Anahtarlar. DEC-038 does not list it, but removing it would make the key page unreachable.
2. **User nav** (authenticated and not `is_staff`): Genel Bakış, Hesaplar, Hesap ekle. The account form view sets `active_page="accounts"`, so Hesaplar is the current item there and "Hesap ekle" is never current. No view was changed; TASK-040 owns the account form and may revisit this.
3. **Nav visibility is template-only**: Admin nav iff `admin_nav` (verified Admin); User nav iff authenticated and not staff. A staff session without a verified key and signed-out pages get no nav and a centred card.
4. **Mobile labels**: the theme and logout buttons keep a visually hidden text label below 576 px so they keep an accessible name; text is visible from 576 px.
5. Not copied from the mockup: duplicated nav, the word "parola", logout as a link, masked e-mails, invite button, placeholder health data, HTML comments.
6. `error.html` did not gain `role="alert"`; no role or aria on error output was removed.

7. **Round 2 (orchestrator checks)**: body text is 16 px (`--tblr-body-font-size: 1rem`, DEC-038); Tabler `--tblr-primary`, `--tblr-link-color` and `--tblr-link-hover-color` are mapped to the DEC-038 tokens in both themes, plus `a:hover` and `.brand:hover` rules; dead `active_page == 'create'` condition removed; placeholder colour set to `--ft-muted`.

## Contrast of colours not listed in DEC-038 (computed, WCAG 2.x)

| Pair | Light | Dark |
|---|---|---|
| `--ft-error` on `--ft-error-bg` | 6.75 | 8.61 |
| `--ft-error` on surface | 7.72 | 10.45 |
| `--ft-error` on page background | 7.08 | 11.43 |
| link hover (`--ft-primary-hover`) on surface / background | 8.24 / 7.56 | 10.11 / 11.07 |
| placeholder (`--ft-muted`, DEC-038 pair) on surface | 6.95 | 7.35 |

All meet 4.5:1. Hover colours were set by cascade rules and computed ratios; hover itself was not emulated in a browser.

## Tests added

| Test | File | Guards |
|---|---|---|
| `test_shipped_css_has_no_remote_or_imported_resources` | `tests/django/test_design_shell.py` | No `@import`; every `url()` in shipped CSS is `data:` |
| `test_every_page_loads_only_same_origin_assets` | same | Every `src`/`href`/`action` on login, reset, 404, User and Admin pages is same-origin |
| `test_user_and_admin_shells_stay_separate` | same | One nav and one `aria-current` per page; User pages have no `/yonetim/`; Admin pages no financial link; no nav when signed out or for a staff session without a verified key |
| `test_500_template_renders_with_an_empty_context` | same | `500.html` renders without a request or context |
| `/static/vendor/tabler/tabler.min.css` case | `tests/django/test_prototype_startup.py` | Real loopback server serves the vendored CSS (also catches a wrong checkout) |

The only edited existing assertion: the `<html>` tag string in `tests/django/test_shell.py` is now the full new tag.

| `test_theme_script.py` (6 cases) | `tests/django/test_theme_script.py` | Runs the real `theme.js` under node with stub document/localStorage: empty store, `light`, `dark`, `junk`, throwing `getItem` default to dark unless a valid choice is stored; toggle flips, stores, and still flips when `setItem` throws. Node is a test tool only, not a build step; skipped when node is absent |
| `test_vendored_tabler_license_ships_with_its_css` | `tests/django/test_packaging.py` | `vendor/tabler/LICENSE` exists and is the MIT text (deleting it with its package-data glob was previously unnoticed) |

## Mutation evidence

Each row breaks one source line, runs the named test and restores the file (verified with `diff` against backups; the CSS SHA-256 was unchanged).

| Id | Broken line | Result |
|---|---|---|
| M1 | `@import url(https://...)` appended to `style.css` | FAILED as intended |
| M2 | `url(https://...)` appended to `style.css` | FAILED as intended |
| M3 | remote `<link href="https://cdn...">` in `base.html` | FAILED as intended |
| M4 | `<script src="//cdn...">` in `base.html` | FAILED as intended |
| M5 | `/yonetim/` link added to the User nav | FAILED as intended |
| M6 | financial link added to the Admin nav | FAILED as intended |
| M7 | User nav shown to staff (`and not user.is_staff` removed) | FAILED as intended |
| M8 | second `<nav>` added | FAILED as intended |
| M9 | `base.html` fails only when `user` is undefined (`{% url ... user.pk %}` under `{% if not user %}`) | FAILED as intended (500 test) |
| M10 | vendor directory renamed | FAILED as intended (startup test) |
| T1 | `theme.js` default `"dark"` changed to `"light"` | FAILED (4 cases) |
| T2 | stored-value validation removed | FAILED (`junk` case) |
| T3 | `setItem` try/catch removed | FAILED (toggle case) |
| T4 | `getItem` try/catch removed | FAILED (unreadable-storage case) |
| T5 | `vendor/tabler/LICENSE` deleted together with its package-data glob | FAILED (license test) |

## Verification

| Check | Status | Outcome |
|---|---|---|
| Baseline suite | PASSED | 352 passed before the change |
| Full `python -m pytest -q -p no:cacheprovider` (worktree `PYTHONPATH`) | PASSED | 363 passed in 109.49 s (352 existing + 11 new tests; the startup test was extended) |
| `git diff --check` | PASSED | No whitespace errors |
| Headless Firefox 161, synthetic data, loopback, 390 and 1280 px, dark and light | PASSED | Login, dashboard, accounts, account form, Admin members, 404 page, plus (round 2, dark) password reset, reset-done message, pending-MFA page (`/login/anahtar/`, options only, no real key), Admin keys page and the CSRF error page. Screenshots in the orchestrator scratchpad `shots/`. Signed-in views used a test-only settings module outside the repo that logs in synthetic users. |
| Fixes from screenshots | DONE | Footer was pushed below the fold by `min-height: 100vh` plus the banner (now a flex column); spacing under the summary card and the login links |

## Not verified

- Hover colour was not observed in a browser (no hover emulation available).
- Real WebAuthn key ceremony, Chrome, Safari, screen reader, and keyboard walk-through (focus ring is defined; not exercised by hand).
- Colour contrast was computed from the token values, not measured in a browser.
- The 992 px switch between bottom bar and sidebar is verified only by screenshots (390 and 1280 px); no test asserts the breakpoint.
- Known limitation (Red): on mobile, Tab reaches the bottom nav before the page content because there is one nav element, placed first in the DOM. The skip link is the mitigation.
- Node-based theme test is skipped where `node` is absent. The Python test image (`docker/test.Dockerfile`, `docker/run-checks.sh`) ships no node, so it is skipped there (a skip does not fail pytest); it runs locally and wherever node is installed.
- Theme persistence across reloads and the logout button were not exercised in an interactive browser session (logout POST and CSRF are covered by existing tests).
- Wide Admin tables scroll horizontally below about 600 px; this was accepted rather than redesigned.

## Red review

Round 1 verdict: **changes required** (all small; triaged by the orchestrator).

| # | Finding | Resolution |
|---|---|---|
| 1 | Two `theme.js` mutants survived (default `dark`→`light`, stored-value validation removed) | `test_theme_script.py`; mutations T1-T4 now fail |
| 2 | Deleting the LICENSE with its glob went unnoticed | License existence test; T5 fails |
| 3 | Review record said contrast "not measured" yet had a table | Reworded: computed, not measured in a browser |
| 4 | 992 px switch evidence | Recorded as screenshot-only |
| 5 | `viewport-fit=cover` with only the bottom inset handled | Removed from `base.html` |
| 6 | Focused elements could hide under the sticky bar or fixed nav | `html` `scroll-padding-top`, and `scroll-padding-bottom` below 992 px |

Not done: `:has()` fallback (Tabler 1.8.2 already needs newer CSS); "Hesap ekle" `aria-current` (TASK-040).

Round 2 verdict: **ACCEPT**. The surviving mutants now fail, and Red found no open must-fix. Red inspected six dark screenshots and ran a test subset, not the full suite; the orchestrator ran the full suite (363 passed).
