# Contributing to Finance Tracker

Finance Tracker uses a solo-maintainer workflow with human review of AI-generated changes. Start with the [documentation index](docs/README.md), follow [local setup](docs/SETUP.md), and use the [testing guide](docs/testing/TESTING.md) to select checks. Read [agent instructions](AGENTS.md), [security](SECURITY.md), and the [Git workflow](BRANCH.md) before changing the repository.

## Issues and scope

A bug report SHOULD identify the affected revision, environment, synthetic reproduction steps, expected and observed behavior, and impact. A feature request SHOULD describe the problem, desired outcome, and any known requirement or decision impact. Link an existing issue or task when relevant. Sensitive findings MUST follow the private reporting policy.

Use [Task Preparation](docs/TASK_PREPARATION.md) to identify the scope, dependencies and acceptance criteria of the requested backlog leaf or owner-approved maintenance. Wait for explicit owner authorization after preparation.

## Implement and verify

Follow the [Development Workflow](docs/DEVELOPMENT_WORKFLOW.md) from implementation through closure. Follow the [Git workflow](BRANCH.md) for isolation and integration and the [Coding Standards](docs/CODING_STANDARDS.md) for implementation.

Use the [Test Plan](docs/testing/TEST_PLAN.md) to choose relevant verification and the [testing guide](docs/testing/TESTING.md) for local commands. Use isolated synthetic data and keep the change focused. Follow [Governance](docs/GOVERNANCE.md) when a conflict or protected-document change needs an owner decision.

## Human review

Present the current diff and one [verification record](docs/agents/VERIFICATION.md) at the Human Review Gate. Apply the [Definition of Done](docs/DEFINITION_OF_DONE.md) for acceptance criteria. Apply the Git workflow for optional PRs, local review and separate integration authorization. Where a PR is chosen, use the [PR template](.github/PULL_REQUEST_TEMPLATE.md). For local review, record the evidence in the task review or accompanying report.
