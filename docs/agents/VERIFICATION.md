# Verification evidence

Use [Testing](../testing/TESTING.md) for executable commands and [Definition of Done](../DEFINITION_OF_DONE.md) for completion criteria. Choose checks against the acceptance criteria, changed interfaces and regression risk.

- For behavior changes, check the normal entry points, relevant negative paths and affected regression tests. For financial and security-sensitive work, verify applicable exactness, ownership and Admin separation, atomicity, retries, recovery, redaction and data handling. Use synthetic fixtures.
- For packaging, configuration or dependency changes, check applicable build integrity, installed dependencies and startup in an authorized isolated environment.
- Apply available project formatting, lint and type checks where relevant. Record manual conventions separately from automated results. Follow the existing testing guide when a shared check is unavailable.
- For documentation, check paths, anchors, command applicability and accuracy, policy consistency and current versus historical claims. For every task, review the full diff including new files for scope, whitespace and sensitive data.

| Status | Meaning |
|---|---|
| PASSED | The performed check met its stated criterion. |
| FAILED | The performed check completed with an adverse result. |
| NOT RUN | The applicable check was omitted or not attempted. Give the reason. |
| BLOCKED | A named prerequisite or permission prevented execution or completion. |
| NOT APPLICABLE | The check does not apply to this scope. |

At review, report the task or owner request, baseline, branch and checkout, changed files, criteria, known risks and remaining approvals. For each check give the command or method, scope and environment, status, observed result or limitation, and evidence location or concise output. Identify historical evidence by revision. Keep mandatory acceptance failures or gaps open and stop at the Human Review Gate.
