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
