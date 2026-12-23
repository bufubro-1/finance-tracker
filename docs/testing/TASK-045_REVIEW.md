# TASK-045 review — Main screen as the hub

Status: **Accepted by the owner on 2026-12-23 under [DEC-054](../DECISION_LOG.md#dec-054-main-screen-as-the-hub), after trying it locally; independent technical review Approve. Merged to `main` as `c3826ac`; tagged `v0.26.0` after the CI and ARM64 container workflows passed on `c3826ac`, the last of the merges, which were pushed together.**

## Scope

- Task: [TASK-045](../planning/BACKLOG.md), planned `v0.26.0`, FR-014, FR-015 and NFR-004.
- Branch `feat/TASK-045-home-hub`, baseline `e158da8`, on top of [TASK-013](TASK-013_REVIEW.md).
- Pipeline under DEC-054: Claude orchestrator; two implementers (Claude Opus subagents), one for the main screen and one for the inner pages; reviewers fresh read-only Claude Sonnet and Opus subagents.

## Change summary

| Area | Change |
|---|---|
| Main screen | **Ana ekran** replaces Genel Bakış. A band holds the total and the history line. Cards lead to Hesaplar, Hedefler, Fiyatlar, Geçmiş and Bildirimler, each with a short live text. The distribution by asset type, the distribution by account and the goals stand side by side. |
| Limits | The account card shows the five largest accounts and the goal card the first four goals; both link to the full page. The table of all accounts stays below. |
| Distribution | Both groupings are visible together, so the switch and its `dagilim` address value are gone. An old address with it still opens the page. |
| Colors | TL, USD, EUR and gold have one fixed color each, in the donut, the bars, the legend and the account cards. |
| Navigation | From 992 px a top bar with six items replaces the sidebar on User pages. Phones keep the bottom bar. |
| Inner pages | Each opens with a band in its section color with key figures and actions, and uses two columns from 992 px. Goals and accounts are cards. |
| Wording | "Bağlı hesaplar" became "Biriken" on goals. A goal on the main screen says "Aylık öneri", and "Arşivdeki hesap sayılmıyor" when a linked account is archived. The sentence that the suggestion is only indicative stands once under the goals. |
| Unchanged | Admin and signed-out pages, forms, addresses, amounts, calculation, stored data. |
| Records | DEC-054, MVP content, CURRENT_ARCHITECTURE, TC-014, TC-039, SETUP, README, BACKLOG, package version 0.26.0. |

No schema change and no new dependency.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 772 passed. Afterwards only one test fixture changed; its file passed again. |
| Migration check, `git diff --check` | PASSED | No model change; the suite runs the migration check. No whitespace errors. |
| Mutations by the orchestrator | PASSED | 16 of 16 caught. Two survived at first, the count of accounts without a value and the color marker of account cards; both have an assertion now. |
| Old and new inner pages compared | PASSED | The whole review rendered 89 requests with both versions on the same data. Forms, hidden fields, link targets and query counts are the same, and no state or warning is lost. |
| Color separation | PASSED | Every pair of the four asset colors checked in both themes. The dark set is in the band that needs a printed name, which always stands next to the color. |
| Browser check | PASSED | Signed in on the loopback prototype in Chromium with synthetic data and the price provider off. Main screen at 1600×900 with ordinary, many, zero, unknown, too large, missing and archived accounts; with ordinary or many accounts also at 1920×950, 1366×768, 1280, 1024, 375 and 320 px. Main screen, one account, Hedefler, Fiyatlar, Geçmiş and Bildirimler at 320 px without sideways scrolling. The implementers measured all inner pages at 1600, 1024, 375 and 320 px. Not every page was looked at in every width and theme. |
| Without JavaScript | PASSED for the main screen | The implementer checked it at 1600 px: all values, bars and texts are readable, no empty line chart box, and the donut area shows only its center text. The inner pages add no new script. |

Changed assertions follow DEC-054: the page name, the top bar, the grouping switch, the color of a type instead of a position, and the new wording. Their strength was checked in the reviews. One fixture has a target of 3000.50 instead of 3000.00, because the target now stands inside the text that must not contain "0.00".

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| Main screen | Independent review (Claude Sonnet) | **Request changes.** One Important finding: a goal on the main screen did not say that its account is archived. Three Minor findings; the skip link and the footer row are fixed. |
| Whole change | Independent review (Claude Opus) | **Approve** with eight Minor findings. Seven are fixed, most of them missing tests. |
| Fix waves | Independent re-review (Claude Sonnet) | **Approve.** All accepted findings fixed, no new one. |
| Last changes | Same re-reviewer | Product code correct; one new assertion could not fail. Its fixture is corrected, and a mutation now proves it. |

## Limitations

- At 1600×900 the cards end at 885 px, also with a missing-price and a stale-price notice together. More notices, or a total from about ten million, can push them a few pixels below the window. Smaller windows, such as 1366×768 and 1280×900, need scrolling for the lower part of the cards.
- The start colors of the page bands are darker versions of the section colors. DEC-054 does not list them.
- The two distributions round their shares separately, so one account can show 16.1 % in one and 16.2 % in the other.
- At 320 px the axis labels of the history line are cut for totals of many trillions.
- No screen reader, real phone or full keyboard walk was tried. Firefox was tried on a few pages only.
- FR-014 described the donut switch and the 8-hour estimate was outside the baseline at review. The owner approved both changes on 2026-12-23; see [DEC-054](../DECISION_LOG.md#dec-054-main-screen-as-the-hub).
