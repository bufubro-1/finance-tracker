# Finance Tracker task preparation

Use the read-only steps below to assess readiness before implementation. Follow [AGENTS.md](../AGENTS.md) and [Branch Workflow](../BRANCH.md). Preparation grants no authority to mutate files or Git state, install tools, or perform integration or deployment.

## Routine task workflow

1. Identify the requested executable [backlog leaf](planning/BACKLOG.md) or the approved maintenance request. Verify the recorded task type and use the exact ID, including its suffix. For maintenance outside the backlog, cite the request and record that no task ID applies. Clarify an ambiguous task.
2. Inspect affected files, relevant requirements, acceptance criteria and applicable gates. Use the [documentation index](README.md) to find controlling sources.
3. Establish baseline, scope, verification and readiness. Check branch, HEAD, local `main`, working-tree changes, configured remotes, relevant worktrees and branch collisions. Record remote freshness or uncertainty. In a short readiness note, state the expected files, checks, relevant dependencies or decisions, risks, assumptions and blockers. For backlog work include task status, priority, estimate and milestone where applicable using the [WBS](planning/WBS.md) and [schedule](planning/PROJECT_SCHEDULE.md).
4. Obtain explicit owner authorization for implementation and applicable checkout or protected-file operations. Stop after preparation if authorization is pending.
5. Make the smallest sufficient change under [Development Workflow](DEVELOPMENT_WORKFLOW.md).
6. Execute applicable verification and record the results under [Verification](agents/VERIFICATION.md).
7. Review the complete diff, including new files, and apply [AI Review](agents/AI_REVIEW.md) as required.
8. Present one consolidated evidence record against the [Definition of Done](DEFINITION_OF_DONE.md) and stop at the Human Review Gate.

Identify a next eligible task only when requested. Identifying it grants no authority to start it.

## Expanded preparation

Expand preparation when task complexity, dependencies, affected contracts or material risk warrant it. Consult the relevant requirements, business rules, stories, use cases, design, traceability and planned checks through the [index](README.md). Inspect affected code and tests, identify absent dependencies and regression obligations, and describe the planned steps, effort, documentation impact, proposed checkout and alternatives as applicable.

Verify predecessor implementation, test evidence, owner acceptance, integration and required documentation where the task depends on them. Passing tests alone cannot establish acceptance. Use the [Decision Log](DECISION_LOG.md) for applicable open gates. For a blocking decision, state the ID, issue, options, recommendation, rationale and implementation impact for the owner.

## Report readiness

| Status | Meaning |
|---|---|
| Ready | Dependencies and required decisions are satisfied and no material blocker remains. |
| Ready with Conditions | The scope is defined and non-blocking preparation or verification items remain. |
| Blocked | A required dependency, decision, or critical acceptance condition is unresolved. |

State the readiness result and rationale in the preparation note. Escalate unresolved blockers under [Governance](GOVERNANCE.md).
