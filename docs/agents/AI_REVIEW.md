# Review of AI-generated changes

Review the full change, including new files, against the approved scope, requirements, architecture and acceptance criteria. Check correctness, regressions, failure and retry handling, security, privacy, test coverage, maintainability, complexity and documentation. Where applicable, check owner isolation, exact financial results, atomicity, replay and recovery using synthetic evidence.

Use an independent review when risk and reviewer availability justify it, especially for financial integrity, permissions, data history or recovery, dependencies and public or release surfaces. Provide the reviewer with the exact baseline, scope, diff and applicable evidence. Follow [Delegation](DELEGATION.md) for delegated reviews. A separate pass by the author is self-review.

Order findings by the severity defined in [Audit](../testing/AUDIT.md). Mark each material finding Confirmed or Hypothesis. Include the file or component, evidence, expected behavior, observed or potential failure, impact, recommended remediation and a verification method. State what would establish a hypothesis. Keep sensitive findings in an authorized private channel under [Security](../../SECURITY.md).

Review the affected evidence again after corrections. Use the [Definition of Done](../DEFINITION_OF_DONE.md) at the Human Review Gate. AI review and automated findings provide evidence for the owner’s decision.
