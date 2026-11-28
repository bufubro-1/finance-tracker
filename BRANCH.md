# Finance Tracker Git workflow

Finance Tracker uses lightweight GitHub Flow with a reviewed `main` and short-lived task branches. Every implementation task MUST use an appropriate task branch. Permanent development or release branches require demonstrated need and owner agreement. Follow the [contribution guide](CONTRIBUTING.md) and [agent instructions](AGENTS.md) for review and authorization.

## Naming and ownership

| Purpose | Pattern | Example |
|---|---|---|
| Feature | `feat/TASK-XXX-short-description` | `feat/TASK-004A2-balance-observations` |
| Fix | `fix/TASK-XXX-short-description` | `fix/TASK-002-savings-rounding` |
| Documentation | `docs/short-description` | `docs/repository-governance` |
| Refactoring | `refactor/TASK-XXX-short-description` | `refactor/TASK-003-repository-boundaries` |
| Tests | `test/TASK-XXX-short-description` | `test/TASK-007A-backup-restore` |
| Maintenance | `chore/short-description` | `chore/local-tooling` |

Use an actual executable [backlog ID](docs/planning/BACKLOG.md), including its suffix, with a short lowercase hyphenated description. For documentation or maintenance outside the backlog, reference the owner request and use a suitable `docs/` or `chore/` branch. The owner approves each task and integration. Use the authorized task checkout and protect unrelated changes.

## Worktree and review sequence

1. Use [task preparation](docs/TASK_PREPARATION.md) to inspect the current branch, reviewed baseline, changes, worktrees, and configured remotes. Use `git remote -v` when needed. Record unverified remote freshness. Fetch only with authorization.
2. After authorization, isolate work on the appropriate task branch from the reviewed local `main`. Use a separate worktree when unrelated changes occupy the current checkout. Report divergence before any action that would update the baseline. Agents MUST NOT discard, overwrite, or automatically stash unrelated work.
3. Follow the [development workflow](docs/DEVELOPMENT_WORKFLOW.md). Review the full intended diff, including new files, and validate acceptance criteria, scope, whitespace, and sensitive-data hygiene.
4. Present the unstaged changes and evidence at the Human Review Gate. The owner reviews the diff and acceptance criteria before agent staging or committing. Record the reviewed scope, actual results, limitations, and owner acceptance. Re-review affected work if it changes.
5. After the applicable authorization, stage only approved files and inspect the staged diff. Commit only with explicit authorization. A push or PR requires its own authorization.
6. Merge only after the owner separately approves integrating the reviewed revision. An agent also needs explicit authorization to execute the merge. Branch deletion, worktree removal, and history rewriting require separate authorization.

## Commits

Use Conventional Commits with an imperative description. Examples include `feat: add asset registration`, `fix: correct savings calculation`, `docs: update requirements traceability`, `test: add validation cases`, `refactor: simplify portfolio service`, and `chore: configure project tooling`. Include actual task and requirement references in the commit body or review record where applicable. Keep unrelated changes out of the commit.

## Pull requests and merges

PRs MAY be used for routine changes and SHOULD be considered for significant features, financial calculations, schema changes, security-sensitive work, and external integrations. Use the [PR template](.github/PULL_REQUEST_TEMPLATE.md). An agent MUST obtain an explicit owner request before creating a PR. If there is no PR, the owner MUST review the local diff and verify acceptance criteria.

Before merging, verify the approved revision, scoped acceptance criteria and evidence, relevant tests and reviewed omissions, required documentation, and the intended secret-free diff. Unresolved mandatory financial-correctness, privacy, integrity, or recovery failures block a merge.

Prefer squash merges through GitHub. An explicitly approved local merge MAY use the owner-approved method. Check applicable remote rules and follow them. Before a remote merge, verify whether it would automatically delete the head branch and obtain separate cleanup authorization if it would. If the behavior cannot be verified, pause and surface the uncertainty before merging. Permission to commit, push, or approve a PR does not authorize an agent merge.

Local rules apply in every checkout. Remote branch protections and settings apply on GitHub. Surface conflicts or enforcement gaps to the owner. Agents MUST obtain explicit authorization before changing repository settings, deleting branches or worktrees, or rewriting history.
