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

Apply these lifecycle steps to the requested task or authorized maintenance.

### Stage 1 — Task Discovery

Use [Task Preparation](TASK_PREPARATION.md) to identify scope, applicable gates and verification. Resolve blockers before implementation.

### Stage 2 — Git Preparation

Set up the authorized checkout from the reviewed baseline using [Branch Workflow](../BRANCH.md#worktree-and-review-sequence). Preserve unrelated work. Do not stash, reset, discard, overwrite, or rewrite existing work. Verify remote freshness before relying on it.

### Stage 3 — Implementation

1. Implement only the selected task.
2. Follow the approved architecture and data model.
3. Keep financial calculations deterministic.
4. Preserve applicable financial history and data integrity.
5. Add or update appropriate tests.
6. Update directly affected documentation.

Do not introduce unrelated features or silently modify approved requirements.

### Stage 4 — Automated Verification

Select appropriate checks under [Verification](agents/VERIFICATION.md), including secrets, sensitive data and diff integrity. Mandatory financial, privacy and data-recovery acceptance failures keep the gate open.

### Stage 5 — Review Preparation

Review the full diff and present one consolidated [verification record](agents/VERIFICATION.md) at the **Human Review Gate**. Apply [AI Review](agents/AI_REVIEW.md) and the applicable [completion criteria](DEFINITION_OF_DONE.md). Stop for owner review. Restricted Git operations require explicit authorization under [Branch Workflow](../BRANCH.md#operation-authorization).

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

After explicit merge authorization, follow [Branch Workflow](../BRANCH.md#pull-requests-and-merges). Verify the reviewed commit, target and baseline, preserve unrelated work and uncommitted files, perform applicable integration checks and report the verified outcome.

### Stage 9 — Task Closure

Include task-closure documentation updates in the reviewed changes where possible. Otherwise, they require a separately authorized and reviewed documentation change. Do not automatically edit documentation after merging.

After successful integration and verified acceptance, apply the [Definition of Done](DEFINITION_OF_DONE.md) and verify task status, recorded evidence, known limitations and applicable traceability. Identify the next eligible task only when requested. Starting it requires separate authorization.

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
