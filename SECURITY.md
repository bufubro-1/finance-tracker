# Security policy

## Report a vulnerability

Public instructions for private vulnerability reporting are pending verification of reporter and maintainer access. If you already have a private channel to the maintainer, use it.

Reports SHOULD include the affected commit, environment, observed impact, and the smallest synthetic example needed to reproduce the issue. Redact credentials, personal data, and identifying infrastructure details. Reporters MUST NOT post vulnerabilities, sensitive records, or unsanitized reproduction details in public issues, PRs, or discussions.

Keep details private while the maintainer assesses the report and coordinates remediation and any disclosure. Use an environment you control or are explicitly authorized to test.

## Supported versions

Finance Tracker is in prototype development. There is no supported production release or supported-version matrix. Identify the revision you tested. See the [M-009 closure](docs/testing/M-009_CLOSURE.md) for accepted local scope.

## Secrets and sensitive data

- Credentials, signing keys, tokens, personal financial records, databases, exports, backups, and sensitive logs MUST stay out of Git, issues, PRs, and review artifacts. Follow the [ignore rules](.gitignore) and check the diff before staging.
- Supply runtime inputs privately through the environment or supported owner-only secret files. Keep secret values out of command arguments, shell history, logs, and screenshots. Follow the [setup guide](docs/SETUP.md).
- Both local runtimes MUST remain loopback-only and synthetic. Tests use private temporary data and fake integrations. Live checks require explicit owner consent, synthetic payloads, and owner-supplied credentials.

## Development and release boundaries

- Preserve the application Admin/User separation. Application Admin has no financial-record access. Host and database operators are a separate trust boundary.
- Real users or sensitive data require release acceptance for authentication, authorization, Admin MFA, privacy, PostgreSQL integrity, recovery, and system and deployment verification.
- Private-origin ingress and the reviewed HTTPS Tunnel are release design requirements. The application MUST NOT expose the database, CasaOS management UI, or Docker socket.
- Keep reminder messages generic and addressed only to the intended verified User under an approved schedule. Exclude financial details, attachments, and bearer report access.
- The only outbound application request is the optional price fetch of [DEC-052](docs/DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp): HTTPS to one fixed host, off by default, carrying only currency codes and dates. It MUST NOT carry amounts, holdings, account names or identifiers.
- Later Gemini use requires one-call consent for the exact minimized payload and question. Keep provider requests outside authoritative financial writes.

Read the [Charter](docs/CHARTER.md), [Decision Log](docs/DECISION_LOG.md), [requirements](docs/requirements/SRS.md), and [approved architecture](docs/design/ARCHITECTURE.md) for the full controls and release gates.
