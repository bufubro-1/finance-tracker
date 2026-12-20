# Delegation

Use delegation when independent work or fresh review justifies the coordination cost. Examples include read-only discovery, parallel analysis, implementation in separate components, focused code or security review, and regression tests with distinct file ownership. Follow [Governance](../GOVERNANCE.md) for the explicit owner decision on scope and authority.

Before dispatch, verify the active client has a usable subagent tool and that the tool, context transfer and operation are authorized. Prefer read-only access for investigation and review. Specify the objective, revision, relevant requirements and constraints, allowed tools and data, assigned paths or read-only scope, expected deliverables and required checks.

Coordinate dependencies and assign disjoint write paths. Use approved isolation for parallel edits under [Branch Workflow](../../BRANCH.md). Resolve overlapping work before edits continue. A delegate cannot inherit approval for additional operations.

The primary agent checks delegated evidence against source and the assigned scope, inspects each delegated diff, verifies the integrated result and reports which reviews or tasks actually ran. If delegation is unavailable or unauthorized, use sequential work and identify any review performed by the author. The owner retains the Human Review Gate.

## Gemini agents via agy

[Agent instructions](../../AGENTS.md#gemini-development-agents-agy) and [DEC-046](../DECISION_LOG.md#dec-046-gemini-development-agents-via-agy) define the pipeline. The orchestrator writes each brief to a file outside the repository and starts each run from the task worktree:

```bash
# Implementer: edits only the assigned paths
agy -p "Follow the brief in <brief-file>." --model gemini-4-neon-high --mode accept-edits --settings docs/agents/agy/implementer.json --output-format json --add-dir <brief-dir> > <out-file>

# Reviewer: fresh, read-only run; never --continue or --conversation
agy -p "Review per docs/agents/REVIEW.md and the brief in <brief-file>." --model gemini-4-hydrogen-high --mode plan --settings docs/agents/agy/reviewer.json --output-format json --add-dir <brief-dir> > <out-file>
```

A brief states the objective, baseline revision, worktree, assigned paths, applicable requirements and decisions, required checks, expected deliverables and the forbidden actions in AGENTS.md. A review brief adds the exact diff or revision range and the acceptance criteria. Gemini never receives database or other credentials, so the orchestrator runs the PostgreSQL tests and any check a reviewer cannot. Briefs never carry credentials or private data.

The settings files apply only to the run that names them. [implementer.json](agy/implementer.json) runs shell commands in the terminal sandbox without prompts, but denies Git writes, `git -C`, package installs, network tools, `gh`, `agy` and access to `.env`, `.env.*` and `.streamlit/secrets.toml` through file tools. [reviewer.json](agy/reviewer.json) denies all file writes and allows only listed read commands (`graphify`, read-only `git` subcommands, `grep`, `rg`, `ls`, `wc`, `cat`, `head`, `tail`) and must run with `--mode plan`. A headless run cannot ask for approval, so any other reviewer command stops the run with no output; rerun with a narrower brief. Deny rules match command prefixes and do not catch every indirect form, so the orchestrator still checks `git status` and the diff after each run. Shell reads such as `cat` or `grep` can still reach a secret file, so a checkout given to agy MUST NOT contain `.env`, `.env.*` or `.streamlit/secrets.toml`.

Long runs go in the background. The orchestrator reads the output file and the worktree diff before it claims any result, and reruns the required checks itself. A reviewer's verdict is evidence for the orchestrator, who records accepted and rejected findings in the task review record.
