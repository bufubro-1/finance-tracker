# Contributing to Finance Tracker

Finance Tracker uses a solo-maintainer workflow with human review of AI-generated changes. Start with the [documentation index](docs/README.md), follow [local setup](docs/SETUP.md), and use the [testing guide](docs/testing/TESTING.md) to select checks. Read [agent instructions](AGENTS.md), [security](SECURITY.md), and the [Git workflow](BRANCH.md) before changing the repository.

## Issues and scope

A bug report SHOULD identify the affected revision, environment, synthetic reproduction steps, expected and observed behavior, and impact. A feature request SHOULD describe the problem, desired outcome, and any known requirement or decision impact. Link an existing issue or task when relevant. Sensitive findings MUST follow the private reporting policy.

Start an implementation task with the [preparation protocol](docs/TASK_PREPARATION.md). Use the requested executable [backlog leaf](docs/planning/BACKLOG.md), its dependencies, and its acceptance criteria. Check the recorded task type even when the ID has a suffix. TASK-004A is a rollup, and TASK-004A1 and TASK-004A2 are leaves. Use the [WBS](docs/planning/WBS.md) and [RTM](docs/requirements/RTM.md) for package scope, related requirements, and planned scenarios. For owner-requested documentation or maintenance outside the backlog, cite the request and record that no task ID applies. Wait for explicit owner authorization after preparation.

## Implement and verify

The [Development Workflow](docs/DEVELOPMENT_WORKFLOW.md) is authoritative from task preparation through closure. Follow the [Git workflow](BRANCH.md) for isolation and integration and the [Coding Standards](docs/CODING_STANDARDS.md) for implementation.

Use the [Test Plan](docs/testing/TEST_PLAN.md) to choose relevant verification and the [testing guide](docs/testing/TESTING.md) for local commands. Use isolated synthetic data and keep the change focused. Follow [Governance](docs/GOVERNANCE.md) when a conflict or protected-document change needs an owner decision.

## Human review

Present the current diff and acceptance evidence at the Human Review Gate. Use the [Definition of Done](docs/DEFINITION_OF_DONE.md) to prepare the review record. Apply the Git workflow for optional PRs, local review and separate integration authorization. Where a PR is chosen, use the [PR template](.github/PULL_REQUEST_TEMPLATE.md). For local review, record the evidence in the task review or accompanying report.
