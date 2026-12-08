# Finance Tracker Git workflow

Finance Tracker uses lightweight GitHub Flow with a reviewed `main` and short-lived task branches. Every implementation task MUST use an appropriate task branch. Permanent development or release branches require demonstrated need and owner agreement. This document is the authoritative procedure for Git authorization and operation sequencing. Follow the [contribution guide](CONTRIBUTING.md) and [agent instructions](AGENTS.md) for the applicable project rules.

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

## Operation authorization

Each operation below requires explicit owner authorization for its scope. One approval may cover multiple operations when it names each operation and its scope.

| Operation | Authorization scope |
|---|---|
| File modification | The task files and work to perform. |
| Branch creation | The branch and its starting revision. |
| Worktree creation | The isolated checkout and its task branch. |
| Checkout switch | The branch or worktree to switch to. |
| Staging | The reviewed paths and changes to add to the index. |
| Commit | The exact reviewed staged diff. |
| Push | The remote and refs to update. |
| Pull request creation | The head and base of the PR. |
| Merge | The reviewed revision and target. The owner approves integration and explicitly authorizes any agent execution. |
| Branch or worktree cleanup | Each branch to delete or worktree to remove. |

## Worktree and review sequence

1. Use [task preparation](docs/TASK_PREPARATION.md) to inspect the current branch, reviewed baseline, changes, worktrees, and configured remotes. Use `git remote -v` when needed. Record unverified remote freshness. Fetch only with authorization.
2. With authorization for the applicable branch and worktree creation, isolate work on the appropriate task branch from the reviewed local `main`. Use a separate worktree when unrelated changes occupy the current checkout. Obtain file modification authorization before editing. Report divergence before any action that would update the baseline. Agents MUST NOT discard, overwrite, or automatically stash unrelated work.
3. Follow the [development workflow](docs/DEVELOPMENT_WORKFLOW.md). Review the full intended diff, including new files, and validate acceptance criteria, scope, whitespace, and sensitive-data hygiene.
4. Present the unstaged changes and evidence at the Human Review Gate. The owner reviews the diff and acceptance criteria before agent staging or committing. Record the reviewed scope, actual results, limitations, and owner acceptance. Re-review affected work if it changes.
5. With explicit staging authorization, stage only the reviewed paths and changes covered by that approval. Inspect the staged diff for exact agreement with the reviewed changes, including scope, unrelated changes, and sensitive data.
6. Commit only with explicit commit authorization and an exact reviewed staged diff. Commit-only authorization grants no staging or index-edit authority. If the index is empty, contains unrelated changes, or differs from the approved diff, stop and report the missing prerequisite. Agents MUST NOT use `git commit -a` or a path-based commit to bypass staging authorization.
7. Push and create a PR only with authorization for each applicable operation.
8. Merge only after the owner separately approves integrating the reviewed revision. An agent also needs explicit authorization to execute the merge. Branch deletion, worktree removal, and history rewriting require separate authorization.

## Commits

Use Conventional Commits with an imperative description. Examples include `feat: add asset registration`, `fix: correct savings calculation`, `docs: update requirements traceability`, `test: add validation cases`, `refactor: simplify portfolio service`, and `chore: configure project tooling`. Include actual task and requirement references in the commit body or review record where applicable. Keep unrelated changes out of the commit.

## Pull requests and merges

PRs MAY be used for routine changes and SHOULD be considered for significant features, financial calculations, schema changes, security-sensitive work, and external integrations. Use the [PR template](.github/PULL_REQUEST_TEMPLATE.md). An agent MUST obtain an explicit owner request before creating a PR. If there is no PR, the owner MUST review the local diff and verify acceptance criteria.

Before merging, verify the current reviewed revision, its applicable [Definition of Done](docs/DEFINITION_OF_DONE.md) evidence and the owner's explicit merge authorization. Unresolved mandatory financial-correctness, privacy, integrity or recovery failures block a merge.

Prefer squash merges through GitHub. An explicitly approved local merge MAY use the owner-approved method. Check applicable remote rules and follow them. Before a remote merge, verify whether it would automatically delete the head branch and obtain separate cleanup authorization if it would. If the behavior cannot be verified, pause and surface the uncertainty before merging. Permission to commit, push, or approve a PR does not authorize an agent merge.

Local rules apply in every checkout. Remote branch protections and settings apply on GitHub. Surface conflicts or enforcement gaps to the owner. Agents MUST obtain explicit authorization before changing repository settings, deleting branches or worktrees, rewriting history, or performing other destructive Git operations.

## Versions and tags

Finance Tracker uses Semantic Versioning under [DEC-033](docs/DECISION_LOG.md#dec-033-task-release-versioning). Each accepted task integrated into `main` releases the next minor version `v0.N.0`. An integrated fix to a released task releases a patch version. Documentation, governance and housekeeping integrations release no version. TASK-021 at M-007 releases `v1.0.0`; later Gemini work continues in 1.x.

The task's acceptance commit sets `version` in [pyproject.toml](pyproject.toml) to the release number. After the merge and a passing `main` CI run, tag the resulting `main` commit with an annotated `vX.Y.Z` tag naming the task, push the tag, and record the version in the GitHub Project `Version` field. The field holds the planned version until the card is Done. The owner's merge and push authorization for the task covers its tag. Tags are never moved or deleted without separate owner authorization.

## GitHub main history protection

GitHub ruleset `main-history-protection` (ID `28574772`) actively targets only `refs/heads/main`. It blocks non-fast-forward updates (`non_fast_forward`) and deletion (`deletion`). Its bypass list is empty.

The ruleset permits ordinary fast-forward pushes, including an authorized two-parent local integration when the current remote `main` is an ancestor of the commit being pushed. Pull requests remain optional under the existing workflow. The ruleset enforces history constraints. The [operation authorization](#operation-authorization) process establishes owner approval for each individual push, and administrators with the required GitHub permissions can modify the ruleset.

Live configuration verification passed on 2026-12-02. On 2026-12-06 the authorized integration push of the two-parent merge `f288b56` fast-forwarded `main` from `606096a`. It is the first recorded post-enablement integration evidence. An artificial test commit is unnecessary. See [GOV-AUD-001](docs/testing/AUDIT.md#gov-aud-001--main-history-protection) and [DEC-028](docs/DECISION_LOG.md#dec-028-shared-github-identity).

## Historical administration

[The original GitHub bootstrap script](scripts/setup-github.sh) is a historical administrative artifact outside routine development and agent onboarding. It can initialize Git, stage and commit files on an unborn branch, configure the remote, change repository and security settings, push `main`, and set the default branch. Obtain individual authorization for current administrative operations.
