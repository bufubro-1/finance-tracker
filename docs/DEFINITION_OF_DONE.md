# Finance Tracker Definition of Done

Apply this checklist to the authorized scope. The [Development Workflow](DEVELOPMENT_WORKFLOW.md) defines when each step occurs. The [Test Plan](testing/TEST_PLAN.md) defines test cases and verification gates. The [testing guide](testing/TESTING.md) provides executable local checks.

## Ready for human review

- Identify the executable task and applicable requirements, acceptance criteria and decision gates. For owner-requested work outside the backlog, cite the request and state that no task ID applies.
- Deliver the agreed scope and inspect the full in-scope diff, including new files. Explain any deviations. Apply the relevant [Coding Standards](CODING_STANDARDS.md) and preserve existing behavior outside the agreed scope.
- Map the applicable acceptance criteria to actual checks. Add or update focused regression tests where the behavior or risk warrants them. Use document checks for documentation-only work.
- Record the branch and baseline, changed files, environment, synthetic fixture or manual scenario, commands, outcomes, affected test IDs and coverage limits. Record omitted checks and reasons. Keep automated, manual, documentation and owner evidence identifiable.
- Check applicable privacy, ownership, financial integrity and recovery effects. Keep secrets and private records out of the diff and evidence.
- Update affected documentation and traceability within the approved scope. State remaining limitations and identify outstanding decisions or required approvals.

An unresolved mandatory acceptance criterion keeps the work open.

## Acceptance and closure

The owner reviews the current diff and evidence at the Human Review Gate. Record the reviewed scope or revision, decision and any accepted non-blocking conditions. Review affected changes again after the diff changes.

A task can be owner-accepted before the authorized commit or merge. Record task completion after acceptance, the authorized commit, integration where the workflow requires it, and accurate documentation and task status. Report each operation at its observed state.

## Merge and release

Merge readiness applies the review and integration rules in [BRANCH.md](../BRANCH.md). The merge operation requires separate explicit owner authorization. A local diff and its recorded acceptance evidence can serve as the review record under that policy.

Release readiness follows the [Charter](CHARTER.md), [Schedule](planning/PROJECT_SCHEDULE.md) and Test Plan. M-007 requires the applicable financial, authentication, authorization, Admin MFA, privacy, PostgreSQL integrity, recovery, system and deployment evidence and owner acceptance. Real users and sensitive data also require applicable operational authorization.
