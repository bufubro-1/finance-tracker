# Review checklist

Reviewers, including Gemini reviewers run through agy, use this checklist and report format. [AI review](AI_REVIEW.md) sets the review scope and disposition; this file makes them concrete. Review read-only and report findings without fixing them.

## Inputs

Confirm the brief gives the baseline revision, the exact diff or revision range, the task scope and the acceptance criteria. Read the whole diff, including new files, and the code it calls or is called by. Stop and report a gap if an input is missing.

## Checklist

Check each item that applies. Say which items did not apply.

1. **Scope** — The change does what the task asks, nothing else, and nothing asked for is missing.
2. **Money** — Authoritative amounts use Decimal or integer minor units, with no binary float, and rounding follows the [SRS](../requirements/SRS.md) rules.
3. **Ownership** — Every query and write is limited to the owner; Application Admin gets no financial-record access.
4. **Atomicity** — A multi-row write is one transaction and holds the required row lock.
5. **Revision and replay** — Corrections supersede rather than overwrite, and a repeated submission cannot apply twice.
6. **Failure paths** — Invalid input, conflicts and errors fail closed, leave no partial data and show redacted messages.
7. **Security and privacy** — Nothing exposes secrets, real data or new network surfaces; templates escape output; CSRF holds.
8. **Tests** — New behavior has tests, and each would fail without the change. Existing assertions were not weakened. Name a mutation that a test should catch.
9. **UI** — UI work follows [DEC-037](../DECISION_LOG.md#dec-037-uiux-design-skill), the [MVP content](../mvp/MVP.md), the bilingual rules in the [Coding Standards](../CODING_STANDARDS.md) and accessibility basics.
10. **Simplicity** — No unused code, needless abstraction or new dependency.
11. **Records** — Requirements, traceability, the Backlog and the task review record match the change.

## Finding format

List findings by severity as defined in [Audit](../testing/AUDIT.md) (Critical, High, Medium, Low). For each finding give:

- **Title** and severity
- **Status** — Confirmed (evidence shown) or Hypothesis (what would confirm it)
- **Location** — `path:line`
- **Evidence** — the code, command or output that shows it
- **Impact** — what breaks and for whom
- **Fix** — the smallest remedy
- **Verification** — the test or command that proves the fix

## Verdict

End with one verdict: **Approve** or **Fixes required**, followed by the checks you ran and their results, and what you could not check. Write the report in the language the brief names. Repository records follow their own language rules.
