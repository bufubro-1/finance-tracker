# Finance Tracker audit procedure

Use an audit record when a discrepancy needs evidence, remediation and verification. Keep historical task and milestone reviews intact. Add a linked follow-up when verification or scope changes.

## Record and triage

Use an existing issue reference, restricted record, or stable audit heading as the finding identifier. Record the affected revision or environment and remove private data from evidence. Keep security-sensitive details in an owner-approved private channel and use only a safe reference in public records. Follow the [security policy](../../SECURITY.md).

Label the evidence as Confirmed or Hypothesis. A confirmed finding cites an observed discrepancy. A hypothesis describes what evidence would establish or dismiss it.

- **Critical** — Observed actual exposure, loss, or an immediate risk of severe harm. Raise it promptly with the owner and, where relevant, the authorized operator.
- **High** — A defect or documented conflict that can breach a mandatory privacy, financial integrity, recovery, or approval boundary.
- **Medium** — A material correctness, traceability or verification issue with bounded effects.
- **Low** — A maintainability, clarity or workflow issue with limited immediate effect.

## Finding record

- **Identifier and title**
- **Evidence state, severity and status**
- **Affected revision, component and scope**
- **Expected behavior and governing source**
- **Observed behavior and supporting evidence**
- **Recommended remediation**
- **Applicable requirement, decision, risk, task or test**
- **Verification criteria**
- **Resolution evidence and owner review**

## Follow-up

Use Open, In progress, Ready for verification, Resolved or Dismissed. A resolution needs evidence against the stated criteria and review of the relevant revision. A dismissal records the evidence that removed the concern. Link accepted follow-up work to the [Backlog](../planning/BACKLOG.md) where it already exists, update [traceability](../requirements/RTM.md) when the mapping changes, and use the [Risk Register](../planning/RISK_REGISTER.md) for continuing exposure. Use the [Test Plan](TEST_PLAN.md) when a finding depends on a product acceptance gate.

## Governance finding index

| Identifier | Record | Status |
|---|---|---|
| GOV-AUD-001 | [Main history protection](#gov-aud-001--main-history-protection) | Resolved 2026-12-07 |
| GOV-AUD-002 | [External private reporting](#external-private-reporting) and its [2026-12-02 follow-up](#2026-12-02-follow-up-for-gov-aud-002) | Open |
| GOV-AUD-003, GOV-AUD-004, GOV-AUD-010, GOV-AUD-011 | No record in the repository | Pending owner information |
| GOV-AUD-005 to GOV-AUD-009, GOV-AUD-012, GOV-AUD-013, B2-REV-001 | Scope in [Decision Log governance approval evidence](../DECISION_LOG.md#governance-approval-evidence); Batch 2 integrated at `2a17579` | Owner acceptance and GOV-AUD-005 independent re-review confirmed 2026-12-06 |

## External private reporting

- **Identifier** — `AUDIT.md#external-private-reporting`
- **Evidence state, severity and status** — Confirmed, High, Open.
- **Affected revision, component and scope** — Phase 1 baseline `4245fd8`, external vulnerability intake on the public repository.
- **Expected behavior** — External reporters can reach a verified private reporting route before the project advertises that route.
- **Observed behavior** — The security policy marks the route pending. A read-only GitHub query for `private-vulnerability-reporting` returned `enabled: false` during Phase 2 preparation.
- **Recommended remediation** — Obtain owner approval for a channel, verify that external reporters can reach it and authorized maintainers can access it, then update the security policy and public intake.
- **Related records** — RISK-006 and TC-038 concern exclusion of sensitive material from Git and review evidence.
- **Verification criteria** — The public instructions describe a verified private route and omit confidential contact or infrastructure details. Verify access without submitting sensitive material.
- **Resolution evidence** — Pending channel approval and verification.

### 2026-12-02 follow-up for GOV-AUD-002

- **Reviewed and implemented configuration** — The owner accepted the independently reviewed Operation B, successfully implemented on 2026-12-02. Reviewed configuration SHA-256 `3023de027db577332dcce9d3affe82bf3229ac0a6e5cd9944b9b568d748fafea`. The owner's implementation evidence records HTTP 204 for the enablement request.
- **Read-only verification** — The repository's `private-vulnerability-reporting` API readback returned `enabled: true`. The repository Security Advisories page returned HTTP 200 and showed the **Report a vulnerability** route. Signed-out access to that route returned HTTP 302 to GitHub sign-in. An authenticated, body-free maintainer triage `HEAD` request to the repository's `security-advisories` API returned HTTP 200.
- **Coverage and remaining checks** — Verification comprised read-only requests and omitted advisory contents and report submission. Delivery and notifications remain untested. Signed-in external reporter form access and maintainer web intake remain pending genuine verification evidence. The [security policy](../../SECURITY.md#report-a-vulnerability) keeps public reporting instructions pending until both access checks pass.
- **Status** — Open. Remediation is partial. Closure requires the remaining access checks, independent review, and owner acceptance of the reporting documentation.

## GOV-AUD-001 — Main history protection

- **Evidence state and scope** — Confirmed. GitHub branch history protection for `bufubro-1/finance-tracker`. Follow-up recorded 2026-12-02.
- **Reviewed and implemented configuration** — The owner accepted the independently reviewed Operation A, successfully implemented on 2026-12-02. Reviewed configuration SHA-256 `4bdf5125fccd06adfd8848f33f426d4ef30209f858e7e65e93128ec0bb7fb7be`.
- **Read-only verification** — `GET /repos/bufubro-1/finance-tracker/rulesets/28574772` returned `main-history-protection`, `enforcement: active`, and `target: branch`. The sole included ref was `refs/heads/main`, the exclusion list was empty, and `bypass_actors` was `[]`. `GET /repos/bufubro-1/finance-tracker/rules/branches/main` returned effective `non_fast_forward` and `deletion` rules from repository ruleset `28574772`.
- **Accepted limitation** — Under [DEC-028](../DECISION_LOG.md#dec-028-shared-github-identity), GitHub cannot distinguish actions by the owner and by agents using the same authenticated account. Separate identities and owner-only update restrictions are outside the finding's acceptance requirements. Owner approval for each push still follows the [Git operation authorization](../../BRANCH.md#operation-authorization) process.
- **Post-enablement push** — On 2026-12-06 the normal authorized integration push of the two-parent merge `f288b56` fast-forwarded `main` from `606096a`. GitHub accepted it. No non-fast-forward or deletion attempt was made.
- **CI evidence** — [TASK-023](../planning/BACKLOG.md#task-023--github-actions-ci) was accepted and integrated at `a728464` on 2026-12-07. Hosted CI under [FR-046](../requirements/SRS.md#fr-046--ci-verification) and [TC-070](TEST_PLAN.md#tc-070--ci-controls) passed on `main` in run 47801114129. Closing this finding remains an owner decision. The [M-007 release gate](../planning/PROJECT_SCHEDULE.md#milestone-acceptance-and-admission-gates) remains in force.
- **Status** — Resolved. Live configuration verification passed. On 2026-12-06 the owner confirmed acceptance of this follow-up as integrated at `606096a`. The owner also confirmed its independent review on 2026-12-06. CI evidence was recorded at `bdde8ac`. On 2026-12-07 the owner resolved this finding: the main history ruleset, post-enablement push evidence and hosted CI evidence satisfy its criteria.
