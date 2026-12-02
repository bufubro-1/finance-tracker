# Finance Tracker — Development Workflow

**Version:** 1.0  
**Scope:** All implementation tasks  
**Development Model:** Solo Developer + AI Coding Agent  
**Branch Strategy:** Lightweight GitHub Flow

## 1. Purpose

This document defines the standard lifecycle for implementing development tasks in Finance Tracker.

Its purpose is to minimize repetitive instructions while maintaining requirement traceability, code quality, data integrity, and human oversight.

Follow this lifecycle alongside [Agent instructions](../AGENTS.md) and the [Contribution Guide](../CONTRIBUTING.md). [Branch Workflow](../BRANCH.md#operation-authorization) governs Git authorization and operation sequencing.

If these documents conflict, the existing governance rules and approved project decisions take precedence.

## 2. Task Execution

Before implementation starts, complete the read-only preparation process in [TASK_PREPARATION.md](TASK_PREPARATION.md) and present its readiness report. Preparation and implementation are separate authorization phases: after preparation, stop for explicit owner authorization to begin implementation. A Ready classification does not authorize implementation or Git mutations.

When the project owner requests implementation of a backlog task, execute the following stages.

### Stage 1 — Task Discovery

1. Locate the requested task in `docs/planning/BACKLOG.md`.
2. Read linked requirements, business rules, architecture, and test cases.
3. Verify dependencies and approved decisions.
4. Identify blockers before modifying files.
5. Prepare a concise implementation plan.

Do not implement tasks with unresolved blocking decisions.

### Stage 2 — Git Preparation

1. Inspect the current repository state.
2. Identify the reviewed baseline.
3. Check existing branches and worktrees.
4. Preserve uncommitted changes.
5. Obtain authorization for the applicable branch and worktree creation under [Branch Workflow](../BRANCH.md#operation-authorization).
6. Use the authorized task branch and a separate Git worktree when the current working tree contains unrelated changes.

Do not stash, reset, discard, overwrite, or rewrite existing work.

Do not assume a remote exists or is up to date without verification.

### Stage 3 — Implementation

1. Implement only the selected task.
2. Follow the approved architecture and data model.
3. Keep financial calculations deterministic.
4. Preserve applicable financial history and data integrity.
5. Add or update appropriate tests.
6. Update directly affected documentation.

Do not introduce unrelated features or silently modify approved requirements.

### Stage 4 — Automated Verification

Perform relevant checks:

- Unit tests
- Integration tests when applicable
- Configuration validation
- Financial calculation test cases
- Static checks where available
- Git diff and whitespace checks
- Secret and sensitive-data checks
- Documentation and traceability consistency

Use the [Test Plan](testing/TEST_PLAN.md) to select validation and the [testing guide](testing/TESTING.md) for applicable commands.

Do not claim success for unexecuted checks.

Mandatory financial, privacy, and data-recovery acceptance criteria cannot be bypassed by documenting their failure.

### Stage 5 — Review Preparation

Produce a concise report containing:

- Task identifier
- Branch and worktree
- Changed files
- Implementation summary
- Tests executed and results
- Acceptance criteria coverage
- Known limitations
- Security considerations
- Remaining blockers

**Stop at the Human Review Gate.**

Follow [Branch Workflow](../BRANCH.md#operation-authorization) for explicit authorization of each restricted Git operation, including staging and commit.

### Stage 6 — Human Review

The project owner reviews the implementation.

Possible outcomes:

- **Accept:** All mandatory acceptance criteria are satisfied.
- **Accept with Conditions:** Only explicitly accepted non-blocking limitations remain.
- **Request Changes:** Corrections or additional verification are required.

If changes are requested, return to the relevant implementation or verification stage.

Do not treat silence or a passing test suite as human approval.

### Stage 7 — Staging and commit

After the Human Review Gate, apply the separate staging and commit authorizations and staged-diff checks in [Branch Workflow](../BRANCH.md#worktree-and-review-sequence). Commit-only authorization grants no staging or index-edit authority. Report the operations performed, any resulting commit hashes, and remaining worktree changes.

### Stage 8 — Merge

After separate explicit merge authorization:

1. Verify the approved task commit.
2. Confirm the merge target and reviewed baseline.
3. Preserve unrelated work and uncommitted files.
4. Perform appropriate integration checks.
5. Follow `BRANCH.md` merge rules.
6. Verify the result.
7. Report the merge outcome.

Never delete branches or worktrees without separate authorization.

### Stage 9 — Task Closure

Include task-closure documentation updates in the reviewed changes where possible. Otherwise, they require a separately authorized and reviewed documentation change. Do not automatically edit documentation after merging.

After successful integration and verified acceptance:

1. Verify that the development task status follows the repository's documentation rules.
2. Verify that test evidence and known limitations are recorded.
3. Verify that related traceability records are updated when applicable.
4. Identify the next eligible backlog task.

Do not automatically begin the next task.

## 3. Default Automation Boundaries

The AI agent may independently:

- Read documentation and source code
- Prepare implementation plans
- Modify authorized task files
- Write relevant tests
- Execute non-destructive tests
- Inspect diffs
- Produce review reports

Apply the explicit owner authorization requirements in [Branch Workflow](../BRANCH.md#operation-authorization) for file modification and each restricted Git operation, including branch and worktree creation, staging, commit, push, pull request creation, merge, cleanup, and history rewriting.

Explicit authorization is also required for:

- Destructive database operations
- Major architecture changes
- Deployment
- Approved requirement changes

A workflow instruction does not constitute standing authorization for restricted operations.

## 4. Completion Criteria

Apply the [Definition of Done](DEFINITION_OF_DONE.md) to review readiness, owner acceptance, task closure and applicable merge and release evidence. Follow the lifecycle and authorization gates above.

## 5. Usage

To start a task:

`Implement TASK-XXX following AGENTS.md and docs/DEVELOPMENT_WORKFLOW.md.`

To request a review:

`Review the current task against its acceptance criteria.`

To authorize staging:

`I authorize staging only the reviewed changes in the specified task paths.`

To authorize committing:

`I authorize committing the exact reviewed diff already staged for this task.`

To request a merge:

`I authorize merging the accepted task into main after integration checks.`

An authorization may cover multiple operations if it explicitly identifies each operation and its scope.
