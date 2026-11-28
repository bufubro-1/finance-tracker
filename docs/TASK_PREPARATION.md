# Finance Tracker task preparation

Before a new implementation task, perform a read-only readiness assessment. Follow [AGENTS.md](../AGENTS.md) and the [branch workflow](../BRANCH.md). Readiness does not authorize implementation or Git mutations.

## Identify the requested scope

- Match the request to its executable [backlog](planning/BACKLOG.md) leaf by exact ID or unambiguous description. Prefer leaf tasks over rollups. If the request could mean multiple tasks, obtain clarification.
- Report the ID, title, priority, current status, estimate, milestone, and dependencies using the [WBS](planning/WBS.md) and [schedule](planning/PROJECT_SCHEDULE.md) as applicable.
- For owner-requested documentation or maintenance outside the backlog, cite the request and record that no task ID applies. Use a proportionate scope and verification note.
- Identify a next eligible backlog task only when requested. Do not invent IDs or begin the next task automatically.

## Review requirements, dependencies, and gates

- Read the linked [requirements and business rules](requirements/SRS.md), [stories](requirements/USER_STORIES.md), [use cases](requirements/USE_CASES.md), [architecture](design/ARCHITECTURE.md), [data model](design/DATA_MODEL.md), [traceability](requirements/RTM.md), and [planned tests](testing/TEST_PLAN.md). Extract acceptance criteria and surface inconsistencies.
- Check predecessor implementation, actual test evidence, owner acceptance, integration, and required documentation. Passing checks alone do not establish predecessor acceptance.
- Read the [Decision Log](DECISION_LOG.md). For each blocking decision, report the ID, issue, viable options, recommendation, rationale, and implementation impact. The owner resolves decisions.
- Inspect the affected code and tests. Identify absent dependencies and relevant regression obligations.

## Inspect Git and plan

Check branch, HEAD, local `main`, configured remotes, working-tree changes, worktrees, and possible task branch collisions. Record remote freshness when it can be verified and disclose uncertainty when it cannot. Preserve unrelated work.

Prepare a scoped plan covering expected files, implementation steps, tests, documentation impact, risks, assumptions, effort, and a proposed branch and worktree when applicable. Prefer the repository's existing architecture and components.

During preparation, do not fetch, check out another branch, stash, reset, create or delete branches or worktrees, install dependencies, edit files, stage, commit, open a PR, push, merge, or deploy.

## Report readiness

| Status | Meaning |
|---|---|
| Ready | Dependencies and required decisions are satisfied and no material blocker remains. |
| Ready with Conditions | The scope is defined and non-blocking preparation or verification items remain. |
| Blocked | A required dependency, decision, or critical acceptance condition is unresolved. |

Report the task or owner request, requirements and acceptance criteria, dependency and decision evidence, Git state, implementation approach, validation, risks, blockers, and readiness with its rationale. Stop after the report and wait for explicit implementation authorization. If authorized, proceed under the [development workflow](DEVELOPMENT_WORKFLOW.md).
