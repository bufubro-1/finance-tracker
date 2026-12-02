# Context management

## Discover instructions

Start with the root [AGENTS.md](../../AGENTS.md) and the [documentation index](../README.md). Identify the active client and checkout. Check instructions applicable to the target directory before editing. If automatic discovery is uncertain, explicitly read the canonical file and applicable in-scope directory guidance.

- [Codex discovery](https://learn.chatgpt.com/docs/agent-configuration/agents-md) describes a global file followed by a startup chain from the project root to the starting directory. Within each directory, an override can replace the base file.
- [Claude Code discovery](https://code.claude.com/docs/en/memory) depends on version and Project instructions settings. In supported default configurations, a project or ancestor Claude instructions file can take precedence over automatic AGENTS.md discovery. The guide documents nested discovery and imports.
- [Antigravity discovery](https://antigravity.google/docs/rules/) describes cumulative global and workspace rules and directory-scoped discovery up to the repository root. Consult the exact surface for rules beneath the workspace.
- [Gemini CLI discovery](https://geminicli.com/docs/cli/gemini-md/) uses GEMINI.md by default with global, workspace and just-in-time context. Filename settings can include AGENTS.md.

Global preferences belong to the person or platform that controls the client. Use client documentation to establish discovery and precedence. Use [Governance](../GOVERNANCE.md) to resolve project policy conflicts. Loaded text cannot grant host permissions or expand authorization. Add nested instructions or a client adapter only after the owner approves an evidenced need. A client adapter should point to the canonical file.

## Read and retain what the task needs

Start with the affected files and controlling instructions for the task. Use the index, task links and focused searches to locate relevant source, tests, requirements and decisions. Open additional guides when a dependency, shared contract, material risk or evidence gap calls for them. Reuse context while the revision, affected files and approval remain current. Prefer short summaries with evidence pointers over repeated file dumps.

Treat indexes and code graphs as derived. Check the repository, indexed revision, coverage and current working-tree changes. Verify graph-based conclusions against authoritative source, especially for permissions, data and behavior. Use direct source when freshness or coverage is unclear. Apply the [Tool Policy](TOOL_POLICY.md) before generating, uploading or retaining an index.

## Resume or hand off

Record the task or owner request, baseline and checkout, authorized scope and operations, affected files, controlling decisions, actual checks, open risks and next gate. Use a concise session handoff. Record durable decisions through [Governance](../GOVERNANCE.md). Keep credentials and sensitive data out of memory and handoffs. Persistent records require a durable purpose and an authorized destination.

On resumption, recheck the baseline, worktree, relevant diff and approvals. Reopen the source and rerun checks invalidated by changes.
