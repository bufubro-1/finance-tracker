# Agent workflow

Use [Task Preparation](../TASK_PREPARATION.md) before implementation and [Development Workflow](../DEVELOPMENT_WORKFLOW.md) once approved. [Governance](../GOVERNANCE.md) owns decision authority and [Branch Workflow](../../BRANCH.md) owns Git procedure.

## Routine work

Read the applicable instructions and the affected files. Identify the executable backlog leaf or cite the owner’s maintenance request and state that no task ID applies. Give a brief scope, baseline, verification note and readiness result. After implementation and applicable checkout operations are authorized, make the smallest sufficient change, run applicable checks, review the full diff and report at the Human Review Gate.

## Complex work

When changes affect financial behavior, data, security, dependencies, architecture, release paths or several components, identify the controlling requirements, dependencies, risks and failure cases. Compare alternatives when the choice materially affects outcomes. Prepare a scoped change and verification plan with decision and approval needs. After approval, work incrementally and verify affected contracts and regressions. Use a separate review pass for material risk and request independent review when the risk and available reviewers justify it. Follow the [review guide](AI_REVIEW.md).

## Stop and escalate

Complete authorized read-only preparation without routine confirmations. Stop for unresolved controlling conflicts, missing mandatory prerequisites, work outside the approved scope, or an operation requiring authorization. Cite the source, impact and exact decision needed. Pause and report when platform controls block an essential step. Continue independent in-scope work when possible.

High-impact design, security or data changes require applicable owner decisions before affected behavior changes. Destructive, Git integration and release operations follow their separate approvals. Present implementation evidence to the owner at the Human Review Gate and wait for review.
