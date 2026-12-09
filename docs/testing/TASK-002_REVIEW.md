# TASK-002 — Exact wealth, savings and date rules review

Status: **Implemented; independent review accepted (round 2). On 2026-12-09 the owner accepted the task and approved integration into `main` as `v0.8.0`.**

## Authorization and baseline

- Task: TASK-002 (target `v0.8.0`, 6 h). The owner approved the plan on 2026-12-09, as relayed by the orchestrator session. The implementer did not stage, commit or push.
- Baseline: `2f56e29`. Branch `feat/TASK-002-exact-rules`, worktree `/tmp/finance-tracker-task-002`. Baseline suite: 282 passed.
- OQ-002 defaults are applied as accepted in DEC-036: integer minor units, at most 8 fractional digits for quantity and price, half-even per holding, ceiling for the indicative saving.
- `account_rules.py` was used as a style reference and is unchanged. No change to BACKLOG (beyond the orchestrator's), pyproject or the Decision Log.

## Scope

New module `src/finance_tracker/finance_rules.py` (standard library only; no Django, ORM, clock, network or float) and `tests/test_finance_rules.py` (70 tests).

| Area | Rule / source | Public API |
|---|---|---|
| Currency scales | BR-001, FR-002: TRY/USD/EUR/GBP=2, JPY=0, KWD=3; unknown rejected | `currency_scale` |
| Parsing | BR-011, NFR-012: str/Decimal/int only; float, bool, NaN, ±Inf, negatives, excess written fractional digits (zeros count, as in `parse_opening_balance`), ±(2**63−1) overflow rejected; quantity/price ≤8 fractional digits. All Decimal arithmetic runs in a 200-digit context that traps Inexact/Rounded, so nothing rounds silently (round-1 fix) | `parse_decimal`, `parse_money_minor`, `MAX_MINOR` |
| Holding value | BR-002: exact Decimal product, half-even to the minor unit per holding, overflow check; price in major units of the reporting currency (cash price 1) | `holding_value_minor` |
| Totals | BR-005, FR-012: `None` is unknown, never zero; result has `known_minor`, `unknown_count`, `complete`; liabilities and goal links are not inputs | `total_wealth`, `WealthTotal` |
| Contributions | BR-017: contributions − withdrawals; internal adds 0; amounts > 0 | `net_external_contributions`, `MovementKind` |
| Attribution | BR-018: residual only when interval complete and coverage comparable, otherwise `UNKNOWN`; never named profit or return | `attribute_change`, `Attribution`, `AttributionStatus` |
| Local date | NFR-006/DATA_MODEL: aware instant + IANA zone → local date; naive and unknown zones rejected | `local_date` |
| Monthly saving | BR-009/BR-020, FR-019: opportunities = 12·dy+dm+1; FUNDED 0; PLAN ceiling; OVERDUE without division; `qualified` when valuation incomplete | `monthly_opportunities`, `indicative_monthly_saving`, `MonthlySaving`, `SavingStatus` |

Interpretation choices (orchestrator decisions, 2026-12-09): the price is a Decimal in major units of the reporting currency, consistent with the SRS example; an `int` input is a whole major unit, never minor units. A deadline earlier than today by day or month is OVERDUE when underfunded, and FUNDED wins even past the deadline. `monthly_opportunities` raises `ValueError` for an overdue deadline (the saving function returns OVERDUE instead). Fractional digits are counted as written, trailing zeros included: `"1.500"` is rejected for a 2-digit currency and `"1.000000000"` for a quantity; a `Decimal` input uses its own exponent. Surrounding whitespace in a string is stripped (as `account_rules` does); strings are capped at 64 characters; the holding scale is limited to 0..18; `Decimal` inputs may use exponent notation (`Decimal("1E+2")`) but strings may not (`"1e3"` is rejected). The money range is 0..±(2**63−1): `-2**63` is rejected on purpose. Target and progress are nonnegative, and every input stays in ±(2**63−1) range.

## Round-1 orchestrator finding (fixed)

The first version normalized and multiplied under the default 28-digit Decimal context, so `parse_decimal('123456789012345678901234.12345678')` was silently rounded and a product above 28 digits was rounded twice (28 digits, then half-even). All parsing, scaling and multiplication now run in `_EXACT` (precision 200, Inexact/Rounded trapped); the only rounding is the single half-even `quantize`. Regression tests: `test_parse_decimal_round_trips_38_significant_digits_exactly` and `test_product_over_28_digits_is_rounded_once_not_twice` (123456.78901233 × 72234526.00724412 at KWD scale: exact `…001.4999999999996` → `…001`; double rounding gives `…002`).

## Mutation evidence

Each row breaks one source line, runs `tests/test_finance_rules.py` and restores the module (`cmp` against the saved original confirmed the restore).

| Guarded branch | Result |
|---|---|
| unknown currency accepted | FAILED as intended |
| JPY scale 2 / KWD scale 2 | FAILED as intended (both) |
| ±(2**63−1) range check dropped | FAILED as intended |
| float/bool guard dropped | FAILED as intended |
| plain-decimal regex guard dropped | FAILED as intended |
| NaN/infinity guard dropped | FAILED as intended |
| negative guard dropped | FAILED as intended |
| magnitude guard dropped | FAILED as intended |
| 8-digit cap off by one (9) | FAILED as intended |
| money excess-digit guard dropped | FAILED as intended |
| scale validation dropped | FAILED as intended |
| half-even → half-up | FAILED as intended |
| holding overflow check dropped | FAILED as intended |
| unknown not counted (missing as zero) | FAILED as intended |
| total overflow check dropped | FAILED as intended |
| internal movement counted | FAILED as intended |
| withdrawal added instead of subtracted | FAILED as intended |
| movement amount allowed 0 | FAILED as intended |
| movement kind guard dropped | FAILED as intended |
| net overflow guard dropped | FAILED as intended |
| attribution ignores coverage flag / ignores interval flag | FAILED as intended (both) |
| attribution flag type guard dropped | FAILED as intended |
| residual sign wrong | FAILED as intended |
| residual overflow guard dropped | FAILED as intended |
| naive datetime accepted | FAILED as intended |
| `local_date` ignores the zone | FAILED as intended |
| unknown-zone error leaks | FAILED as intended |
| date type guard dropped | FAILED as intended |
| opportunities `+1` dropped / year factor wrong | FAILED as intended (both) |
| overdue not rejected by `monthly_opportunities` | FAILED as intended |
| ceiling → floor | FAILED as intended |
| OVERDUE branch removed | FAILED as intended |
| remaining not floored at zero | FAILED as intended |
| `qualified` inverted | FAILED as intended |
| `valuation_complete` type guard dropped | FAILED as intended |

Added in round 1 (strictness and exactness):

| Guarded branch | Result |
|---|---|
| product moved outside the exact context (double rounding returns) | FAILED as intended |
| `parse_decimal` normalizes at default precision again | FAILED as intended |
| fraction digits counted on the normalized value (trailing zeros allowed) | FAILED as intended |
| `_EXACT` precision lowered to 28 | FAILED as intended |
| `-0` not converted (`copy_abs` dropped) | FAILED as intended |
| `scaleb` in `parse_money_minor` moved outside the exact context | SURVIVED — equivalent mutant: any value wide enough to round at 28 digits exceeds signed 64-bit and is rejected afterwards |

Pinned in Red round 1 (non-equivalent survivors, one assertion each):

| Guarded branch | Result |
|---|---|
| magnitude boundary `_MAX_ADJUSTED` raised or lowered by one (`1`+30 zeros accepted, `1`+31 zeros rejected) | FAILED as intended (both) |
| `strip()` dropped (`" 1.00 "` → 100 at USD) | FAILED as intended |
| 64-character cap removed / moved to 65 (65-character string rejected, 64 accepted) | FAILED as intended (both) |
| currency type check dropped (`currency_scale(["TRY"])` must raise `ValueError`) | FAILED as intended |
| `utcoffset() is None` check dropped in `local_date` | FAILED as intended |

Round 1 also re-ran every earlier mutation against the new code (half-even → half-up is now mutated on the `quantize` context): after the Red pins, 51 mutations in total: 50 killed, 1 equivalent.

## Verification

| Check | Environment | Status | Outcome |
|---|---|---|---|
| `tests/test_finance_rules.py` | Local Linux, Python 3.14 | PASSED | 70 passed |
| TC-041 isolation: subprocess import leaves `django`, `streamlit`, `requests`, `sqlite3`, `socket`, `http.client`, `urllib.request` out of `sys.modules` | Same | PASSED | Included above |
| Full `python -m pytest -q -p no:cacheprovider` (`PYTHONPATH=<worktree>/src`) | Same | PASSED | 352 passed (282 + 70) |
| `git status` | Same | PASSED | New files plus `docs/` only; BACKLOG edit is the orchestrator's |

## Open items

- `target_minor=0` returns FUNDED; a positive target (FR-016) is enforced by goal validation in TASK-011, not here.
- Share-percentage rounding is outside OQ-002; no rule or test covers it.
- Persistence, revisions, observation eligibility, future-observation checks and the reporting-currency lock belong to TASK-003/004B.
- Goal link ownership, the 100% bar cap and excess display (BR-020) belong to the goal tasks; this module only supplies progress-to-saving arithmetic.
- No property-based or fuzz tests; no coverage tool was run (mutation only).
- Tests resolve `finance_tracker` from the editable install in the main checkout unless `PYTHONPATH=<worktree>/src` is set.
