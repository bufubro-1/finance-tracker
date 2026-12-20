# TASK-044 review — Single-unit accounts and first-run setup

Status: **Accepted by the owner on 2026-12-20; independent review Ready in round 2. Feature commit `c146f71`, merged to `main` as `006b666`; CI and ARM64 container workflows passed; tagged `v0.15.0`.**

## Scope

- Task: [TASK-044](../planning/BACKLOG.md), planned `v0.15.0`, under [DEC-048](../DECISION_LOG.md#dec-048-single-unit-accounts-and-optional-first-run-setup).
- Branch `feat/TASK-044-single-unit-accounts`, baseline `9bd9b57` (`v0.14.0`).
- Pipeline (DEC-046): Claude orchestrator; implementer Gemini Neon High; reviewer Gemini Hydrogen High in fresh read-only runs. The models differ because the work changes the schema and financial write rules.

## Change summary

| Area | Change |
|---|---|
| Schema | Migration 0006 adds the immutable `Account.unit` (TRY, USD, EUR or `gold` for gram gold), with existing rows set to USD (the prototype only created USD accounts) and check constraint `account_known_unit`. PostgreSQL triggers: the unit cannot change; a balance observation needs the account's unit to equal the owner's reporting currency; a holding observation needs a non-reporting account and the asset of that account's unit; a transfer's counter-account shares the unit. The Asset check constraint is unchanged so legacy rows still load. |
| Service | `create_savings_account(..., unit=...)`: a reporting-currency account opens with cash; any other unit opens with one holding of its asset and no cash. Settings are created with USD when missing. The reporting-currency opening fingerprint keeps its old shape. Updates refuse cash on a non-reporting account, holdings on a reporting account, a foreign asset, coins and karats, and wrong precision for the unit. Transfers need the same unit. `net_contributions` returns None when a non-reporting movement is in the interval. Reporting currency: TRY, USD or EUR (scale 2). |
| First run | `/baslangic/`: shown after sign-in while the owner has no settings row, and reachable while they have no account. Reporting currency (USD preselected) and optional TL, USD, EUR and gram-gold starting accounts are saved in one transaction with per-unit keys derived from one submission key; "Şimdilik atla" saves USD. |
| UI | Creation form has a unit select and a required "Başlangıç tutarı". After the owner change at review, the former update page is "Hesap ayrıntıları": unit, recorded value, rename, archive and history, with no balance form (a POST returns 405 and writes nothing); the update services stay for TASK-041/042. Holding rows, coin and karat selects, add mode and `holdings.js` are removed. No "(USD)" suffix in labels. Overview counts reporting-currency accounts and lists other units as unpriced amounts. |
| Tests | New `tests/django/test_single_unit_and_onboarding.py`; existing tests adapted to `unit=`, single-unit accounts and the login redirect; removed-feature tests became refusal tests; `test_holdings_script.py` removed with the script; PostgreSQL trigger tests added. |
| Records | BACKLOG status, TC-078, DATA_MODEL note on first-run completion, package version 0.15.0. |

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 446 passed in round 1; 451 passed after the fix rounds. |
| Full suite without PostgreSQL | PASSED | 422 passed, 24 skipped in round 1; 427 passed, 24 skipped after the fix rounds. |
| `makemigrations --check` | PASSED | No changes detected (implementer run). |
| `git diff --check` | PASSED | Clean. |
| Mutations (implementer 4, orchestrator 8) | PASSED | All caught: cash on a non-reporting account, holding on a reporting account, asset match, currency precision of a holding, same-unit transfer, USD default settings, onboarding key derivation, onboarding atomicity, movement amount above zero. |
| Browser check (in-app browser, loopback, synthetic user) | PASSED | Sign-in leads to `/baslangic/`; TRY with TL 1000, EUR 250 and 2.5 g gold creates three accounts; Overview shows TRY 1,000.00 as incomplete and lists 250 EUR and 2.5 Gram altın as unpriced; the gold update page showed one gram field (round 1, before the owner removed the form); the creation form has the unit select and no "(USD)"; no overflow at 375 px; `/baslangic/` redirects once accounts exist. |

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review (Hydrogen High, fresh run) | Changes requested; four findings, all accepted: onboarding answered 500 for an account-name or unit error; "Şimdilik atla" answered 500 when an account appeared concurrently; same-date holding corrections with movements were untested; archived cards lacked the unit. While verifying, the orchestrator found that an add-mode holding change withdrew the same day's earlier movement; fixed so that only set-mode corrections withdraw. The implementer showed both new movement tests fail when the code is broken. |
| Owner change | Owner at review, then implementer (Neon High) | The owner asked that a balance be entered only when an account is opened (starting amount required) and that the balance form go now rather than in TASK-041. DEC-048 and the TASK-044 acceptance were amended; the form, its POST handling and `AccountUpdateForm` were removed, web tests became refusal tests, and the gold, EUR, TRY and USD update checks moved to service tests. |
| 2 | Independent review (Hydrogen High, fresh run) | Verdict: **Ready**, no findings. Fixes confirmed; no web path changes a balance; removed coverage replaced by refusal and service tests; records consistent. The orchestrator then checked the details page on the restarted loopback server: no balance form, only unit, recorded value, rename, archive and history. |

## Limitations

- The first-run redirect applies to sign-ins without a `next` target.
- GBP, JPY and KWD are not offered as reporting currencies yet; FR-002 lists them for later, when non-2-decimal display exists.
- Existing synthetic accounts are set to USD without migrating mixed holdings, because prototype data is disposable (DEC-048).
- Between v0.15.0 and v0.16.0 a balance cannot be changed after opening; money flow and removal of the details page belong to TASK-041.
