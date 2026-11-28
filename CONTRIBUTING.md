# Contributing to Finance Tracker

Finance Tracker uses a solo-maintainer workflow with human review of AI-generated changes. Start with the [documentation index](docs/README.md), follow [local setup](docs/SETUP.md), and use the [testing guide](docs/testing/TESTING.md) to select checks. Read [agent instructions](AGENTS.md), [security](SECURITY.md), and the [Git workflow](BRANCH.md) before changing the repository.

## Issues and scope

A bug report SHOULD identify the affected revision, environment, synthetic reproduction steps, expected and observed behavior, and impact. A feature request SHOULD describe the problem, desired outcome, and any known requirement or decision impact. Link an existing issue or task when relevant. Sensitive findings MUST follow the private reporting policy.

Start an implementation task with the [preparation protocol](docs/TASK_PREPARATION.md). Use the requested executable [backlog leaf](docs/planning/BACKLOG.md), its dependencies, and its acceptance criteria. Check the recorded task type even when the ID has a suffix. TASK-004A is a rollup, and TASK-004A1 and TASK-004A2 are leaves. Use the [WBS](docs/planning/WBS.md) and [RTM](docs/requirements/RTM.md) for package scope, related requirements, and planned scenarios. For owner-requested documentation or maintenance outside the backlog, cite the request and record that no task ID applies. Wait for explicit owner authorization after preparation.

## Implement and verify

- Follow the [development workflow](docs/DEVELOPMENT_WORKFLOW.md) and work on the appropriate task branch. Preserve unrelated changes, stay within scope, and report conflicts in requirements or design before implementing affected behavior.
- Apply the approved architecture and business rules. Keep exact financial logic deterministic and independent of UI, ORM models, and external clients where the design calls for pure calculations. Preserve ownership, atomic writes, and historical evidence.
- Add or update relevant tests with synthetic fixtures, exact expected values, explicit dates, and fakes. Verify applicable boundaries such as rollback, replay, ownership, and privacy. Documentation-only work requires appropriate documentation checks.
- Update affected usage, configuration, or traceability documents within authorized scope. Get explicit approval before changing protected requirements, Charter constraints, or architecture decisions. DEC-026 applied to an earlier revision.
- Record commands actually run, results, the relevant environment, limitations, and omitted checks with reasons. Cite actual TASK, FR, NFR, BR, and TC identifiers where applicable.

## Human review

Present the diff and acceptance evidence at the Human Review Gate. The owner MUST review AI-generated work. The solo maintainer MAY review their own work with a deliberate final diff and acceptance review. Recheck affected changes if the diff changes after review.

PRs are optional for routine changes and SHOULD be considered for significant features, financial calculations, database schema changes, security-sensitive changes, and external integrations. Use the [PR template](.github/PULL_REQUEST_TEMPLATE.md) when a PR is chosen. If using local review, record the scope or revision, acceptance checklist, outcomes, limitations, and human acceptance. Local diff review and acceptance-criteria verification are mandatory when no PR is used.

Agents MUST obtain explicit authorization for staging, committing, pushing, opening a PR, and merging as applicable. Follow the authorization sequence and Conventional Commit guidance in the Git workflow. The owner selects scope, resolves decisions, supplies private configuration, reviews evidence, and authorizes integration separately.

## Contribution acceptance

- The intended diff satisfies mandatory scoped acceptance criteria and has appropriate requirement and test evidence.
- Actual verification results and remaining limitations are recorded. Unresolved mandatory financial, integrity, privacy, or recovery failures block acceptance.
- Required documentation and traceability are accurate, or any protected updates needed before completion are explicitly raised.
- The reviewed diff is scoped and free of credentials and personal financial data.
- The human maintainer accepts the reviewed scope. Task completion follows the development workflow, including an authorized commit and integration when applicable.

Record review readiness, owner acceptance, and integration as distinct states. Rollups and milestones require evidence for their full documented criteria.
