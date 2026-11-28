# Delegation

Use delegation when independent work or fresh review justifies the coordination cost. Examples include read-only discovery, parallel analysis, implementation in separate components, focused code or security review, and regression tests with distinct file ownership. Follow [Governance](../GOVERNANCE.md) for the explicit owner decision on scope and authority.

Before dispatch, verify the active client has a usable subagent tool and that the tool, context transfer and operation are authorized. Prefer read-only access for investigation and review. Specify the objective, revision, relevant requirements and constraints, allowed tools and data, assigned paths or read-only scope, expected deliverables and required checks.

Coordinate dependencies and assign disjoint write paths. Use approved isolation for parallel edits under [Branch Workflow](../../BRANCH.md). Resolve overlapping work before edits continue. A delegate cannot inherit approval for additional operations.

The primary agent checks delegated evidence against source and the assigned scope, inspects each delegated diff, verifies the integrated result and reports which reviews or tasks actually ran. If delegation is unavailable or unauthorized, use sequential work and identify any review performed by the author. The owner retains the Human Review Gate.
