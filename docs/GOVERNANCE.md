# Finance Tracker governance

## Scope

This guide defines who makes project decisions and how contributors raise conflicts or propose changes. The [Charter](CHARTER.md) sets product scope and constraints. The [Decision Log](DECISION_LOG.md) records approvals, supersessions and open gates.

## Responsibilities

- The project owner sets priorities, approves changes to scope and policy, reviews acceptance evidence, and authorizes restricted project operations. The owner may review their own implementation under the solo workflow.
- Contributors and agents prepare scoped changes, surface conflicts, verify behavior, and supply evidence. The [Development Workflow](DEVELOPMENT_WORKFLOW.md) defines the Human Review Gate. [Agent instructions](../AGENTS.md) define agent permissions.
- The host/database operator is responsible for authorized hosting and recovery. Application Admin and User permissions follow the [SRS](requirements/SRS.md). Repository oversight and host access confer no additional application permissions.

Delegation requires an explicit owner decision about scope and authority. Record durable delegations in the Decision Log.

## Decisions and approval

| Category | Procedure |
|---|---|
| Routine implementation | Apply approved constraints within the authorized executable task. Explain material implementation choices in the review record. |
| Technical decisions with durable consequences | Record significant design or dependency choices, financial semantics, data changes and trust boundaries using the [decision template](DECISION_TEMPLATE.md). Obtain owner approval before implementing affected behavior. |
| Product and project policy | Obtain owner approval for requirement, prioritization, capacity, workflow or release-policy changes. Link the decision to the affected authoritative documents. |
| Restricted operations | Follow the applicable authorization in [Agent instructions](../AGENTS.md), [Branch Workflow](../BRANCH.md) and the Development Workflow. Use the owner-approved operation and scope. |

Record an unresolved question as open and a candidate decision as proposed. Use the existing identifiers and preserve historical wording. An accepted decision records who approved it, the scope and the evidence or validation required. Link a superseding record to the prior decision.

## Conflict resolution and policy changes

When sources disagree, cite the exact statements and their approval or evidence status. Follow the [source order in AGENTS.md](../AGENTS.md#navigate-the-repository). Ask the owner to resolve any conflict that affects execution. Keep the affected work pending until the decision is recorded.

For a durable policy change, state the reason, alternatives, affected documents and verification. Obtain owner approval for the proposed change, then update the owning document and its references within the authorized scope. Review the exact diff before integration.

Use the [Risk Register](planning/RISK_REGISTER.md) for anticipated exposure and [Audit](testing/AUDIT.md) for observed discrepancies. Apply the [Definition of Done](DEFINITION_OF_DONE.md) when reviewing task evidence.
