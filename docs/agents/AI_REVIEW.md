# Review of AI-generated changes

Review the full change, including new files, against the approved scope, requirements, architecture and acceptance criteria. Check correctness, regressions, failure and retry handling, security, privacy, test coverage, maintainability, complexity and documentation. Where applicable, check owner isolation, exact financial results, atomicity, replay and recovery using synthetic evidence.

## Review disposition

Require independent technical review for material changes involving financial correctness, durable financial data, database integrity or recovery, ownership or access control, authentication or authorization, security or privacy boundaries, production exposure, or release-critical behavior. An independent reviewer did not author the change being reviewed.

Independent technical review is also required for material changes to repository authorization, agent authorization and permission boundaries, tool permissions, external data-transfer authorization, and security-related governance controls. Apply the same requirement to material changes to review, verification or completion gates that protect high-risk areas. The requirement applies to code, configuration and governing documentation.

Use proportionate review for other changes based on actual risk and affected contracts, including editorial edits that preserve normative meaning and control strength.

Give the reviewer the exact baseline, scope, diff and applicable evidence. Delegation and subagent use require separate authorization under [Delegation](DELEGATION.md). Record whether independent review is required and why, reviewer availability, reviewer identity or role, reviewed revision or exact diff, whether only self-review occurred, and remaining acceptance decisions.

When required independent review is unavailable, report the gap to the owner and keep the review gate pending. Label an author's separate pass as self-review. Record technical review separately from explicit owner authorization and final owner acceptance.

## Findings and follow-up

Reviewers use the [review checklist](REVIEW.md) for the checks and the report format.

Order findings by the severity defined in [Audit](../testing/AUDIT.md). Mark each material finding Confirmed or Hypothesis. Include the file or component, evidence, expected behavior, observed or potential failure, impact, recommended remediation and a verification method. State what would establish a hypothesis. Keep sensitive findings in an authorized private channel under [Security](../../SECURITY.md).

Review the affected evidence again after corrections. Use the [Definition of Done](../DEFINITION_OF_DONE.md) at the Human Review Gate. AI review and automated findings provide evidence for the owner’s decision.
