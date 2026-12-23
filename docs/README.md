# Finance Tracker documentation

The accepted local runtime includes the historical TASK-001 Streamlit shell, the M-009 synthetic Django prototype, and the separately accepted TASK-022B Django configuration. Start at the [project README](../README.md) and the [M-009 closure](testing/M-009_CLOSURE.md) for current behavior and evidence.

## Product and design sources

| Document | Responsibility |
|---|---|
| [Decision Log](DECISION_LOG.md) and [Charter](CHARTER.md) | Approved decisions, constraints, supersessions, and task gates |
| [Decision template](DECISION_TEMPLATE.md) | Format for proposed and accepted decisions in the Decision Log |
| [MVP content](mvp/MVP.md) | Owner MVP screen, asset and content decisions; later additions |
| [SRS](requirements/SRS.md), [user stories](requirements/USER_STORIES.md), and [use cases](requirements/USE_CASES.md) | Requirements, business rules, roles, workflows, and acceptance |
| [Architecture](design/ARCHITECTURE.md) and [data model](design/DATA_MODEL.md) | Approved target direction and proposed details at their recorded gates |
| [Current architecture](design/CURRENT_ARCHITECTURE.md) | Implemented boundaries and data flow |
| [RTM](requirements/RTM.md) | Links among requirements, task scope, and evidence |
| [Backlog](planning/BACKLOG.md), [WBS](planning/WBS.md), and [schedule](planning/PROJECT_SCHEDULE.md) | Executable work, dependencies, allocations, and milestones |
| [Risk register](planning/RISK_REGISTER.md) | Open risks, mitigation, and recovery planning |
| [Test plan](testing/TEST_PLAN.md) | Planned scenarios and release verification |

## Contributor guides

| Document | Responsibility |
|---|---|
| [Local setup](SETUP.md) | Environment installation and runtime configuration |
| [Testing](testing/TESTING.md) | Executable checks and evidence reporting |
| [Task preparation](TASK_PREPARATION.md) | Read-only readiness assessment |
| [Development workflow](DEVELOPMENT_WORKFLOW.md) | Authorized implementation through closure |
| [Governance](GOVERNANCE.md) | Decision ownership, escalation and policy changes |
| [Coding Standards](CODING_STANDARDS.md) | Coding conventions and architecture boundaries |
| [Definition of Done](DEFINITION_OF_DONE.md) | Review evidence and task closure |
| [Audit](testing/AUDIT.md) | Finding records and verification of remediation |
| [Agent instructions](../AGENTS.md), [Git workflow](../BRANCH.md), [contributing](../CONTRIBUTING.md), and [security](../SECURITY.md) | Operational rules, review responsibilities, and handling sensitive information |

## Agent guides

- [Agent workflow](agents/AGENT_WORKFLOW.md) applies task preparation and development gates at the appropriate level of detail.
- [Tool policy](agents/TOOL_POLICY.md) covers permissions, integrations and fallback procedures.
- [Context management](agents/CONTEXT_MANAGEMENT.md) covers instruction discovery, source retrieval and handoff.
- [Delegation](agents/DELEGATION.md) defines authorized task partitioning and accountability.
- [AI review](agents/AI_REVIEW.md) defines review scope and how to report findings.
- [Review checklist](agents/REVIEW.md) gives reviewers, including Gemini agents, the checks and report format.
- [Verification](agents/VERIFICATION.md) defines check selection and evidence reporting.

## Acceptance and history

- [M-009 closure](testing/M-009_CLOSURE.md) and [closure validation](testing/M-009_CLOSURE_REVIEW.md) record owner acceptance of the local synthetic scope at `6c937a6` and its limits.
- [TASK-022A](testing/TASK-022A_REVIEW.md), [TASK-025A](testing/TASK-025A_REVIEW.md), and [TASK-004A1](testing/TASK-004A1_REVIEW.md) retain task-level evidence.
- [TASK-022B](planning/BACKLOG.md#task-022b--complete-django-configuration-and-boundaries) was accepted at source revision `32b58c6` and integrated at `a338168`. See the [TASK-022B review](testing/TASK-022B_REVIEW.md) and integration record for historical verification.
- The DEC-026 revision report, including its original document checks, remains available with `git show 743cbd3:docs/README.md`. One-off authorization and earlier status headings in the SRS, architecture, and review records belong to their original snapshots. Use [Current Architecture](design/CURRENT_ARCHITECTURE.md) and later integration and closure records for current implementation status.
- `5052b5b` records the original TASK-001 acceptance, including 58 pytest passes and a successful dependency check on Linux x86_64 with Python 3.14.8. That evidence covers the historical Streamlit shell on that revision.

DEC-025 records a 264-hour development planning baseline with 16 hours allocated to M-009 (8 + 4 + 4). DEC-039 adds 12 hours for the design port and DEC-040 adds 16 hours for account money flow and DEC-041 adds 6 hours for notifications and DEC-044 adds 6 hours to TASK-004A2 and DEC-048 adds 8 hours for single-unit accounts and DEC-052 adds 8 hours to TASK-010 and DEC-054 adds 8 hours for the main screen, for 328 hours. The schedule owns milestone positions and scope. Use the Decision Log for remaining gates and the closure for accepted coverage. Real users and sensitive data require full release acceptance at M-007 and separate operational authorization.

Identifiers are stable. The SRS defines FR, NFR, and BR. Stories and use cases define US and UC. Architecture defines CMP, the test plan defines TC, the backlog defines TASK and FUT, and the WBS and schedule define packages and milestones. The Decision Log defines DEC, ASM, and OQ. The risk register defines RISK. Superseded identifiers remain historical.
